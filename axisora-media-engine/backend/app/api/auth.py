from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_access_token, create_refresh_token, decode_token, hash_password, verify_password
from app.models.user import Role, User
from app.services.audit import record_audit
from app.api.deps import ensure_user_default_account, get_current_user, require_roles
from app.models.user import Account, Role, User

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class RegisterUserRequest(BaseModel):
    email: EmailStr
    full_name: str
    password: str
    role: str = "editor"


class SelfRegisterRequest(BaseModel):
    email: EmailStr
    full_name: str
    password: str
    channel_name: str = ""


def _serialize_user(user: User, db: Session | None = None) -> dict:
    out = {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.name if user.role else "viewer",
        "permissions": user.role.permissions if user.role else [],
        "is_active": user.is_active,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }
    if db is not None:
        ensure_user_default_account(db, user)
        accts = (
            db.query(Account)
            .filter(Account.user_id == user.id, Account.is_active.is_(True))
            .order_by(Account.is_default.desc(), Account.id.asc())
            .all()
        )
        out["accounts"] = [
            {
                "id": a.id, "slug": a.slug, "name": a.name, "handle": a.handle,
                "tagline": a.tagline, "accent_color": a.accent_color, "is_default": a.is_default,
            }
            for a in accts
        ]
        out["default_account_id"] = accts[0].id if accts else None
    return out


@router.post("/register", status_code=status.HTTP_201_CREATED)
def self_register(body: SelfRegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = body.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="An account with this email already exists.")
    if len(body.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    role = db.query(Role).filter(Role.name == "editor").first() or db.query(Role).first()
    u = User(
        email=email,
        full_name=body.full_name.strip() or email.split("@")[0],
        password_hash=hash_password(body.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    from app.api.accounts import AccountCreate, create_account
    create_account(
        AccountCreate(name=body.channel_name.strip() or f"{u.full_name} Studio", seed_defaults=True, make_default=True),
        user=u,
        db=db,
    )
    access = create_access_token(str(u.id), role.name, {"email": u.email})
    refresh = create_refresh_token(str(u.id))
    record_audit(db, "auth.register", "user", str(u.id), user_id=u.id, ip_address=request.client.host if request.client else "")
    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer", "user": _serialize_user(u, db)}


@router.post("/login")
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower().strip()).first()
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    role_name = user.role.name if user.role else "viewer"
    access = create_access_token(str(user.id), role_name, {"email": user.email})
    refresh = create_refresh_token(str(user.id))
    record_audit(db, "auth.login", "user", str(user.id), user_id=user.id, ip_address=request.client.host if request.client else "")
    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer", "user": _serialize_user(user, db)}


@router.post("/refresh")
def refresh_tokens(body: RefreshRequest, db: Session = Depends(get_db)):
    try:
        payload = decode_token(body.refresh_token)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
    user = db.query(User).filter(User.id == int(payload["sub"]), User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive")
    role_name = user.role.name if user.role else "viewer"
    return {
        "access_token": create_access_token(str(user.id), role_name, {"email": user.email}),
        "refresh_token": create_refresh_token(str(user.id)),
        "token_type": "bearer",
    }


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _serialize_user(user, db)


@router.get("/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    return [_serialize_user(u) for u in db.query(User).order_by(User.created_at.desc()).all()]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    body: RegisterUserRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    if db.query(User).filter(User.email == body.email.lower()).first():
        raise HTTPException(status_code=400, detail="Email already exists")
    if len(body.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    role = db.query(Role).filter(Role.name == body.role).first()
    if not role:
        raise HTTPException(status_code=400, detail="Invalid role")
    u = User(
        email=body.email.lower().strip(),
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    ensure_user_default_account(db, u)
    record_audit(db, "user.create", "user", str(u.id), user_id=admin.id, details={"email": u.email, "role": body.role}, ip_address=request.client.host if request.client else "")
    return _serialize_user(u, db)
