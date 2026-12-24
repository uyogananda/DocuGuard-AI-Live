"""Authentication endpoints: Login and Token generation."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status
from backend.app.core.security import create_access_token, verify_password
from backend.app.db.session import get_db
from backend.app.db.store import as_store
from backend.app.schemas.schemas import LoginRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(login_data: LoginRequest, db: Any = Depends(get_db)):
    """Authenticates user with username/name and password, issuing a signed JWT access token."""
    identifier = login_data.username or login_data.name
    if not identifier:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Username or name must be provided.",
        )
    store = as_store(db)
    user = store.get_user_by_name(identifier)
    if not user or not verify_password(login_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(subject=user.user_id, role=user.role)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user_id=user.user_id,
        name=user.name,
        role=user.role,
    )
