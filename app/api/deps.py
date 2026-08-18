from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.services.catalog_auth_service import decode_access_token

security = HTTPBearer(auto_error=False)


def get_bearer_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    return credentials.credentials


def get_catalog_auth_context(
    token: Annotated[str, Depends(get_bearer_token)],
) -> dict:
    payload = decode_access_token(token)
    role = payload.get("role")
    shop_id = payload.get("shopId") or payload.get("shop_id")
    user_id = payload.get("userId") or payload.get("sub")
    if not role or not shop_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: missing shop or role",
        )
    return {
        "token": token,
        "role": str(role),
        "shop_id": str(shop_id),
        "user_id": str(user_id) if user_id else None,
    }
