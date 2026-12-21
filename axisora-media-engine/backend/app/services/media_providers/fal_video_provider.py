"""Optional Paid Photorealistic AI Video Provider Adapter (fal.ai).

DISABLED BY DEFAULT — requires explicit FAL_API_KEY in Settings -> Account & API Credentials
AND enforces hard budget checks against the ₹1,000/month cap BEFORE any API call.
Zero fake generation: returns clear status when unconfigured or over budget.
"""
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.budget import check_budget_allowed
from app.services.credentials import get_credential

FAL_MODELS = {
    "wan_flash": {"label": "Wan Flash I2V (480p–720p, Budget Hero Clip)", "usd_per_sec": 0.03, "max_sec": 5},
    "veo_3_1_lite": {"label": "Google Veo 3.1 Lite (High Realism)", "usd_per_sec": 0.065, "max_sec": 8},
    "kling_1080p": {"label": "Kling 1080p (High Human Physics)", "usd_per_sec": 0.168, "max_sec": 10},
}


def get_provider_status(db: Optional[Session]) -> dict:
    configured = bool(get_credential(db, "FAL_API_KEY"))
    rate = float(settings.USD_TO_INR_RATE or 85.0)
    models = [
        {
            "id": mid,
            "label": m["label"],
            "usd_per_sec": m["usd_per_sec"],
            "inr_per_sec": round(m["usd_per_sec"] * rate, 2),
            "sample_5s_inr": round(m["usd_per_sec"] * rate * 5, 2),
            "max_sec": m["max_sec"],
        }
        for mid, m in FAL_MODELS.items()
    ]
    return {
        "provider": "fal_ai",
        "configured": configured,
        "enabled_by_default": False,
        "models": models,
        "note": (
            "Optional paid hero-clip generator. Disabled unless FAL_API_KEY is explicitly added in "
            "Settings → Account & API Credentials. Hard-stopped by your ₹1,000/month budget cap."
        ),
    }


def estimate_cost_inr(model_id: str, duration_sec: float) -> float:
    m = FAL_MODELS.get(model_id, FAL_MODELS["wan_flash"])
    return round(float(m["usd_per_sec"]) * max(1.0, float(duration_sec)) * float(settings.USD_TO_INR_RATE or 85.0), 2)


def assert_can_generate(db: Session, model_id: str, duration_sec: float) -> dict:
    if not get_credential(db, "FAL_API_KEY"):
        raise RuntimeError(
            "fal.ai is not configured (FAL_API_KEY missing). Use Free Pexels/Pixabay Stock, "
            "User Uploads, or Free Kaggle/Colab GPU Bundles — or add FAL_API_KEY in Settings → Credentials."
        )
    est_inr = estimate_cost_inr(model_id, duration_sec)
    check_budget_allowed(db, "fal_ai", est_inr)
    return {"allowed": True, "estimated_cost_inr": est_inr, "model_id": model_id}
