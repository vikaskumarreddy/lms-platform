from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_token
from app.models.user import Account, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        payload = decode_token(credentials.credentials)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    if payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")

    user = db.query(User).filter(User.id == int(user_id), User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    return user


def ensure_user_default_account(db: Session, user: User) -> Account:
    acct = (
        db.query(Account)
        .filter(Account.user_id == user.id, Account.is_active.is_(True))
        .order_by(Account.is_default.desc(), Account.id.asc())
        .first()
    )
    if acct:
        return acct
    import re
    base_slug = re.sub(r"[^a-z0-9]+", "-", (user.full_name or user.email.split("@")[0]).lower()).strip("-")[:40] or f"user-{user.id}"
    acct = Account(
        user_id=user.id,
        slug=base_slug,
        name=f"{user.full_name or user.email.split('@')[0]} Channel",
        handle=f"@{base_slug.replace('-', '')}",
        tagline="Learn. Build. Laugh. Grow.",
        accent_color="#FF6B2B",
        is_default=True,
        is_active=True,
    )
    db.add(acct)
    db.commit()
    db.refresh(acct)
    return acct


def get_active_account(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Account:
    """Resolve the active Account (channel workspace) strictly scoped to the logged-in User.
    Reads `X-Account-Id` header or `?account_id=` query param. Rejects cross-user access with 403!
    """
    raw_id = request.headers.get("X-Account-Id") or request.query_params.get("account_id")
    if raw_id:
        try:
            aid = int(raw_id)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid X-Account-Id header")
        acct = db.query(Account).filter(Account.id == aid, Account.is_active.is_(True)).first()
        if not acct:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
        if acct.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this account")
        return acct
    return ensure_user_default_account(db, user)


def require_roles(*allowed_roles: str):
    def _checker(user: User = Depends(get_current_user)) -> User:
        role_name = user.role.name if user.role else ""
        if role_name not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Requires role: {', '.join(allowed_roles)}")
        return user

    return _checker
