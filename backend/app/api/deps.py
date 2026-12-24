"""API dependencies: database session, authentication, and role guards."""

from typing import Any, List, Optional
from fastapi import Depends, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from backend.app.core.security import decode_access_token
from backend.app.db.session import get_db
from backend.app.db.store import as_store

security_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_scheme),
    db: Any = Depends(get_db),
) -> Any:
    """Extracts and verifies JWT token, returning the authenticated User."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token missing or invalid.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Expired or malformed access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    store = as_store(db)
    user = store.get_user_by_id(user_id) if (store and user_id) else None
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Authenticated user account no longer exists.",
        )
    return user


def require_roles(allowed_roles: List[str]):
    """Role-based authorization guard factory."""

    def role_checker(current_user: Any = Depends(get_current_user)) -> Any:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation requires one of roles: {allowed_roles}. Current role: '{current_user.role}'.",
            )
        return current_user

    return role_checker
