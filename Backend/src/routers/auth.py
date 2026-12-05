"""Credential-based registration, login and authenticated account profile."""
import datetime as dt
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import password_reset
import rate_limit
from Security import (
    bump_session_version, create_access_token, get_current_user, hash_password,
    session_version, user_profile, verify_password,
)
from database.Base import get_db
from models.UserWeb import UserWeb
from schemas.user_schema import ChangePasswordInput, ResetPasswordInput, UserLoginInput, UserRegisterInput
from settings import (
    AUTH_LOGIN_IDENTITY_LIMIT, AUTH_LOGIN_IDENTITY_WINDOW,
    AUTH_LOGIN_IP_LIMIT, AUTH_LOGIN_IP_WINDOW,
    AUTH_PASSWORD_IP_LIMIT, AUTH_PASSWORD_IP_WINDOW,
    AUTH_PASSWORD_USER_LIMIT, AUTH_PASSWORD_USER_WINDOW,
    AUTH_REGISTER_IP_LIMIT, AUTH_REGISTER_IP_WINDOW,
    AUTH_RESET_IDENTITY_LIMIT, AUTH_RESET_IDENTITY_WINDOW,
    AUTH_RESET_IP_LIMIT, AUTH_RESET_IP_WINDOW,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201)
def register(body: UserRegisterInput, request: Request, db: Session = Depends(get_db)):
    rate_limit.enforce("register", rate_limit.client_ip(request),
                       AUTH_REGISTER_IP_LIMIT, AUTH_REGISTER_IP_WINDOW)
    email = body.email.strip().lower()
    if db.scalar(select(UserWeb).where(func.lower(UserWeb.email) == email)):
        raise HTTPException(409, "Correo ya registrado.")
    if not body.first_name.strip():
        raise HTTPException(422, "Completa tu nombre.")
    user = UserWeb(user_web_id=uuid.uuid4(), email=email, password_hash=hash_password(body.password),
                   first_name=body.first_name.strip(), last_name=(body.last_name or "").strip() or None, role="viewer")
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Correo ya registrado.")
    return {"message": "Cuenta creada correctamente. Inicia sesión."}


def authenticate(email: str, password: str, db: Session):
    user = db.scalar(select(UserWeb).where(func.lower(UserWeb.email) == email.strip().lower()))
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(401, "Correo o contraseña incorrectos.", headers={"WWW-Authenticate": "Bearer"})
    return {"access_token": create_access_token({
        "sub": str(user.user_web_id), "role": user.role,
        "ver": session_version(db, user.user_web_id),
    }), "token_type": "Bearer", "user": user_profile(user)}


def _login(email: str, password: str, request: Request, db: Session):
    ip = rate_limit.client_ip(request)
    identity = f"{ip}:{email.strip().lower()}"
    rate_limit.check("login-ip", ip, AUTH_LOGIN_IP_LIMIT, AUTH_LOGIN_IP_WINDOW)
    rate_limit.check("login-identity", identity,
                     AUTH_LOGIN_IDENTITY_LIMIT, AUTH_LOGIN_IDENTITY_WINDOW)
    rate_limit.check_account(email)
    try:
        result = authenticate(email, password, db)
    except HTTPException as error:
        if error.status_code == 401:
            rate_limit.record("login-ip", ip, AUTH_LOGIN_IP_WINDOW)
            rate_limit.record("login-identity", identity, AUTH_LOGIN_IDENTITY_WINDOW)
            rate_limit.record_account_failure(email)
        raise
    rate_limit.clear("login-identity", identity)
    rate_limit.clear_account(email)
    return result


@router.post("/login")
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    return _login(form.username, form.password, request, db)


@router.post("/login-json")
def login_json(body: UserLoginInput, request: Request, db: Session = Depends(get_db)):
    return _login(body.email, body.password, request, db)


@router.get("/me")
def me(user: UserWeb = Depends(get_current_user)):
    return user_profile(user)


@router.post("/change-password")
def change_password(body: ChangePasswordInput, request: Request, db: Session = Depends(get_db),
                    user: UserWeb = Depends(get_current_user)):
    rate_limit.enforce("password-ip", rate_limit.client_ip(request),
                       AUTH_PASSWORD_IP_LIMIT, AUTH_PASSWORD_IP_WINDOW)
    rate_limit.enforce("password-user", str(user.user_web_id),
                       AUTH_PASSWORD_USER_LIMIT, AUTH_PASSWORD_USER_WINDOW)
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(403, "Contraseña actual incorrecta.")
    user.password_hash = hash_password(body.new_password)
    version = bump_session_version(db, user.user_web_id)
    db.commit()
    token = create_access_token({"sub": str(user.user_web_id), "role": user.role, "ver": version})
    return {"message": "Contraseña actualizada correctamente.", "access_token": token}


@router.post("/reset-password")
def reset_password(body: ResetPasswordInput, request: Request, db: Session = Depends(get_db)):
    """Consume an administrator-issued code and set a new password."""
    ip = rate_limit.client_ip(request)
    rate_limit.enforce("reset-ip", ip, AUTH_RESET_IP_LIMIT, AUTH_RESET_IP_WINDOW)
    rate_limit.enforce("reset-identity", f"{ip}:{body.email.strip().lower()}",
                       AUTH_RESET_IDENTITY_LIMIT, AUTH_RESET_IDENTITY_WINDOW)
    email = body.email.strip().lower()
    user = db.scalar(select(UserWeb).where(func.lower(UserWeb.email) == email))
    reset = password_reset.find(db, user, body.code) if user else None
    if reset is None:
        raise HTTPException(400, "El código no es válido o ya venció.")
    if verify_password(body.new_password, user.password_hash):
        raise HTTPException(422, "La nueva contraseña debe ser diferente a la anterior.")
    reset.used_at = dt.datetime.now(dt.timezone.utc)
    user.password_hash = hash_password(body.new_password)
    bump_session_version(db, user.user_web_id)
    db.commit()
    return {"message": "Contraseña actualizada. Inicia sesión con tu nueva contraseña."}
