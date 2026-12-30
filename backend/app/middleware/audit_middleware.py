import logging

from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from .. import models
from ..core.security import decode_access_token
from ..db.session import get_session

logger = logging.getLogger("aegis.audit")


def _record(user_id, action, status_code):
    with get_session() as db:
        db.add(models.AuditLog(user_id=user_id, action=action[:200], meta_data=f"status={status_code}"))
        db.commit()


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        if request.method == "OPTIONS":
            return response

        user_id = None
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() == "bearer":
            try:
                user_id = int(decode_access_token(token)["user_id"])
            except Exception:
                pass  # an invalid token is recorded as an anonymous request

        try:
            await run_in_threadpool(_record, user_id, f"{request.method} {request.url.path}", response.status_code)
        except Exception:
            logger.exception("Could not write audit entry for %s %s", request.method, request.url.path)
        return response
