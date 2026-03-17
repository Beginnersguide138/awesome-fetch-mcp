import time
import logging
import jwt
from fastmcp.server.auth import AuthProvider, AccessToken
from .config import AUTH_SECRET, TOKEN_EXPIRY_MINUTES

logger = logging.getLogger(__name__)


class JWTAuthProvider(AuthProvider):
    """JWT-based authentication provider for multi-tenant access control."""

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            payload = jwt.decode(token, AUTH_SECRET, algorithms=["HS256"])
            return AccessToken(
                token=token,
                client_id=payload.get("tenant_id"),
                scopes=payload.get("scopes", []),
                expires_at=payload.get("exp"),
                claims=payload,
            )
        except jwt.ExpiredSignatureError:
            logger.warning("Token expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid token: {e}")
            return None


def create_token(tenant_id: str) -> dict:
    """Create a JWT token for a tenant."""
    now = int(time.time())
    payload = {
        "tenant_id": tenant_id,
        "iat": now,
        "exp": now + TOKEN_EXPIRY_MINUTES * 60,
        "scopes": ["fetch"],
    }
    token = jwt.encode(payload, AUTH_SECRET, algorithm="HS256")
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": TOKEN_EXPIRY_MINUTES * 60,
    }
