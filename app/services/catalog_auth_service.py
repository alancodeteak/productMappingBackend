from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import ACCESS_TOKEN_EXPIRE_MINUTES, PUBLISH_ROLES, SECRET_KEY

ALGORITHM = "HS256"


def _verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(*, user_id: str, shop_id: str, role: str, staff_login_code: int | None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "userId": user_id,
        "shopId": shop_id,
        "role": role,
        "actorType": "staff",
        "staffLoginCode": staff_login_code,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    return payload


def login_staff(catalog: Session, *, shop_id: str, identifier: str, password: str) -> dict[str, Any]:
    code = identifier.strip()
    if not code.isdigit() or len(code) != 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Staff code must be a 6-digit number",
        )

    candidates = catalog.execute(
        text(
            """
            SELECT
              u.id::text AS user_id,
              u.email,
              u.phone,
              u.password_hash,
              u.is_active,
              u.staff_login_code,
              ss.role,
              ss.status AS staff_status,
              ss.display_name,
              s.id::text AS shop_id,
              s.slug AS shop_slug,
              s.name AS shop_name,
              s.status AS shop_status
            FROM public.users u
            JOIN public.shop_staff ss
              ON ss.user_id = u.id
             AND ss.deleted_at IS NULL
            JOIN public.shops s
              ON s.id = ss.shop_id
            WHERE u.staff_login_code = CAST(:code AS integer)
            """
        ),
        {"code": int(code)},
    ).mappings().all()

    if not candidates:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    # Verify password against the shared user row (same hash for all memberships).
    if not _verify_password(password, candidates[0]["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    row = next((item for item in candidates if str(item["shop_id"]) == str(shop_id)), None)
    if row is None:
        names = ", ".join(sorted({str(item["shop_name"]) for item in candidates}))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Staff code belongs to a different shop. Select: {names}",
        )

    if not row["is_active"] or row["staff_status"] != "active" or row["shop_status"] != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account or shop unavailable")

    role = str(row["role"])
    if role not in PUBLISH_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owner, admin, or manager can use this panel",
        )

    token = create_access_token(
        user_id=str(row["user_id"]),
        shop_id=str(row["shop_id"]),
        role=role,
        staff_login_code=row["staff_login_code"],
    )
    return {
        "token": token,
        "user": {
            "user_id": str(row["user_id"]),
            "shop_id": str(row["shop_id"]),
            "role": role,
            "email": row["email"],
            "phone": row["phone"],
            "display_name": row["display_name"],
            "staff_login_code": row["staff_login_code"],
        },
        "shop": {
            "id": str(row["shop_id"]),
            "slug": str(row["shop_slug"] or ""),
            "name": str(row["shop_name"] or ""),
            "status": str(row["shop_status"] or "active"),
        },
    }
