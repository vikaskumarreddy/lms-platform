from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.media import Video
from app.models.operations import ApiUsage, BudgetLimit
from app.services.notifications import create_notification

# Conservative indicative pricing (USD per 1M tokens or per unit) as of documentation reference.
# Always verify current provider pricing pages before enabling paid billing!
PROVIDER_RATES_USD = {
    "gemini": {"input_per_1m": 0.0, "output_per_1m": 0.0},        # Free tier quota; check Google AI pricing if billed
    "groq": {"input_per_1m": 0.0, "output_per_1m": 0.0},          # Free tier quota; verify Groq pricing if billed
    "ollama": {"input_per_1m": 0.0, "output_per_1m": 0.0},        # Local self-hosted
    "template": {"input_per_1m": 0.0, "output_per_1m": 0.0},      # Local deterministic composer
    "openai": {"input_per_1m": 0.15, "output_per_1m": 0.60},      # gpt-4o-mini indicative USD/1M tokens
    "edge_tts": {"per_1k_chars": 0.0},                            # Public Edge neural endpoint (no SLA)
    "espeak_ng": {"per_1k_chars": 0.0},                           # Offline open-source
    "azure": {"per_1k_chars": 0.016},                             # Neural TTS indicative USD/1K chars beyond free 500k
    "elevenlabs": {"per_1k_chars": 0.22},                         # Indicative Starter/Creator rate
    "ffmpeg_local": {"per_video": 0.0},                           # Local rendering
    "rss_free": {"per_call": 0.0},                                # Free public RSS/Atom/JSON feeds
    "brave_search": {"per_call": 0.003},                          # Indicative beyond free tier
    "serper": {"per_call": 0.001},                                # Indicative paid tier
    "tavily": {"per_call": 0.005},                                # Indicative paid tier
}


class BudgetExceededError(RuntimeError):
    """Raised when an operation would breach the configured INR budget limit."""


def _month_start_utc() -> datetime:
    now = datetime.now(timezone.utc)
    return datetime(now.year, now.month, 1, tzinfo=timezone.utc)


def _day_start_utc() -> datetime:
    now = datetime.now(timezone.utc)
    return datetime(now.year, now.month, now.day, tzinfo=timezone.utc)


def estimate_cost_usd(
    provider: str,
    tokens_in: int = 0,
    tokens_out: int = 0,
    units: float = 0.0,
) -> float:
    rates = PROVIDER_RATES_USD.get(provider.lower(), {})
    if "input_per_1m" in rates:
        return (tokens_in / 1_000_000) * rates["input_per_1m"] + (tokens_out / 1_000_000) * rates["output_per_1m"]
    if "per_1k_chars" in rates:
        return (units / 1000.0) * rates["per_1k_chars"]
    if "per_call" in rates:
        return units * rates["per_call"]
    return 0.0


def get_global_limit(db: Session) -> BudgetLimit:
    limit = db.query(BudgetLimit).filter(BudgetLimit.scope == "global").first()
    if not limit:
        limit = BudgetLimit(
            scope="global",
            monthly_limit_inr=settings.MONTHLY_BUDGET_INR,
            daily_limit_inr=settings.DAILY_BUDGET_INR,
            alert_threshold_pct=settings.BUDGET_ALERT_THRESHOLD_PERCENT,
            hard_stop=True,
        )
        db.add(limit)
        db.commit()
        db.refresh(limit)
    return limit


def get_budget_summary(db: Session) -> dict:
    month_start = _month_start_utc()
    day_start = _day_start_utc()
    g_limit = get_global_limit(db)

    monthly_spend = float(
        db.query(func.coalesce(func.sum(ApiUsage.cost_inr), 0.0))
        .filter(ApiUsage.created_at >= month_start)
        .scalar()
        or 0.0
    )
    daily_spend = float(
        db.query(func.coalesce(func.sum(ApiUsage.cost_inr), 0.0))
        .filter(ApiUsage.created_at >= day_start)
        .scalar()
        or 0.0
    )
    videos_this_month = int(
        db.query(func.count(Video.id)).filter(Video.created_at >= month_start).scalar() or 0
    )
    by_provider_rows = (
        db.query(
            ApiUsage.provider,
            func.count(ApiUsage.id),
            func.coalesce(func.sum(ApiUsage.tokens_in), 0),
            func.coalesce(func.sum(ApiUsage.tokens_out), 0),
            func.coalesce(func.sum(ApiUsage.units), 0.0),
            func.coalesce(func.sum(ApiUsage.cost_inr), 0.0),
        )
        .filter(ApiUsage.created_at >= month_start)
        .group_by(ApiUsage.provider)
        .all()
    )
    provider_breakdown = [
        {
            "provider": r[0],
            "calls": int(r[1]),
            "tokens_in": int(r[2]),
            "tokens_out": int(r[3]),
            "units": round(float(r[4]), 2),
            "cost_inr": round(float(r[5]), 4),
        }
        for r in by_provider_rows
    ]
    limits = [
        {
            "id": bl.id,
            "scope": bl.scope,
            "monthly_limit_inr": bl.monthly_limit_inr,
            "daily_limit_inr": bl.daily_limit_inr,
            "alert_threshold_pct": bl.alert_threshold_pct,
            "hard_stop": bl.hard_stop,
        }
        for bl in db.query(BudgetLimit).order_by(BudgetLimit.scope).all()
    ]

    remaining = max(0.0, g_limit.monthly_limit_inr - monthly_spend)
    pct_used = (monthly_spend / g_limit.monthly_limit_inr * 100.0) if g_limit.monthly_limit_inr > 0 else 0.0
    cost_per_video = (monthly_spend / videos_this_month) if videos_this_month > 0 else 0.0

    return {
        "currency": "INR",
        "monthly_limit_inr": round(g_limit.monthly_limit_inr, 2),
        "daily_limit_inr": round(g_limit.daily_limit_inr, 2),
        "monthly_spend_inr": round(monthly_spend, 4),
        "daily_spend_inr": round(daily_spend, 4),
        "remaining_monthly_inr": round(remaining, 4),
        "percent_used": round(pct_used, 2),
        "alert_threshold_pct": g_limit.alert_threshold_pct,
        "hard_stop": g_limit.hard_stop,
        "is_paused": g_limit.hard_stop and monthly_spend >= g_limit.monthly_limit_inr,
        "videos_this_month": videos_this_month,
        "cost_per_video_inr": round(cost_per_video, 4),
        "provider_breakdown": provider_breakdown,
        "limits": limits,
        "usd_to_inr_rate": settings.USD_TO_INR_RATE,
    }


def check_budget_allowed(db: Session, provider: str, estimated_cost_inr: float = 0.0) -> None:
    """Enforce global and provider-specific daily/monthly INR hard caps."""
    month_start = _month_start_utc()
    day_start = _day_start_utc()

    global_lim = get_global_limit(db)
    monthly_total = float(
        db.query(func.coalesce(func.sum(ApiUsage.cost_inr), 0.0))
        .filter(ApiUsage.created_at >= month_start)
        .scalar()
        or 0.0
    )
    daily_total = float(
        db.query(func.coalesce(func.sum(ApiUsage.cost_inr), 0.0))
        .filter(ApiUsage.created_at >= day_start)
        .scalar()
        or 0.0
    )

    if global_lim.hard_stop and estimated_cost_inr > 0:
        if monthly_total + estimated_cost_inr > global_lim.monthly_limit_inr:
            msg = (
                f"Monthly budget cap reached: ₹{monthly_total:.2f} / ₹{global_lim.monthly_limit_inr:.2f}. "
                f"Paid operation on '{provider}' (est. ₹{estimated_cost_inr:.2f}) blocked."
            )
            create_notification(db, "Monthly Budget Limit Reached", msg, level="error", category="budget")
            raise BudgetExceededError(msg)
        if daily_total + estimated_cost_inr > global_lim.daily_limit_inr:
            msg = (
                f"Daily budget cap reached: ₹{daily_total:.2f} / ₹{global_lim.daily_limit_inr:.2f}. "
                f"Paid operation on '{provider}' (est. ₹{estimated_cost_inr:.2f}) blocked."
            )
            create_notification(db, "Daily Budget Limit Reached", msg, level="warning", category="budget")
            raise BudgetExceededError(msg)

    provider_lim = db.query(BudgetLimit).filter(BudgetLimit.scope == provider.lower()).first()
    if provider_lim and provider_lim.hard_stop and estimated_cost_inr > 0:
        p_month = float(
            db.query(func.coalesce(func.sum(ApiUsage.cost_inr), 0.0))
            .filter(ApiUsage.provider == provider.lower(), ApiUsage.created_at >= month_start)
            .scalar()
            or 0.0
        )
        p_day = float(
            db.query(func.coalesce(func.sum(ApiUsage.cost_inr), 0.0))
            .filter(ApiUsage.provider == provider.lower(), ApiUsage.created_at >= day_start)
            .scalar()
            or 0.0
        )
        if p_month + estimated_cost_inr > provider_lim.monthly_limit_inr:
            raise BudgetExceededError(
                f"Provider '{provider}' monthly limit reached: ₹{p_month:.2f} / ₹{provider_lim.monthly_limit_inr:.2f}"
            )
        if p_day + estimated_cost_inr > provider_lim.daily_limit_inr:
            raise BudgetExceededError(
                f"Provider '{provider}' daily limit reached: ₹{p_day:.2f} / ₹{provider_lim.daily_limit_inr:.2f}"
            )


def record_usage(
    db: Session,
    provider: str,
    service_type: str,
    operation: str,
    model: str = "",
    tokens_in: int = 0,
    tokens_out: int = 0,
    units: float = 0.0,
    cost_usd: Optional[float] = None,
    video_id: Optional[int] = None,
    script_id: Optional[int] = None,
    meta: Optional[dict] = None,
) -> ApiUsage:
    usd = cost_usd if cost_usd is not None else estimate_cost_usd(provider, tokens_in, tokens_out, units)
    inr = usd * settings.USD_TO_INR_RATE

    entry = ApiUsage(
        provider=provider.lower(),
        service_type=service_type,
        operation=operation,
        model=model,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        units=units,
        cost_usd=round(usd, 6),
        cost_inr=round(inr, 6),
        video_id=video_id,
        script_id=script_id,
        meta=meta or {},
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)

    # Check threshold alert
    if inr > 0:
        summary = get_budget_summary(db)
        if summary["percent_used"] >= summary["alert_threshold_pct"]:
            create_notification(
                db,
                "Budget Alert",
                f"Monthly AI spend is at {summary['percent_used']:.1f}% (₹{summary['monthly_spend_inr']:.2f} / ₹{summary['monthly_limit_inr']:.2f}).",
                level="warning",
                category="budget",
            )
    return entry
