from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import router as api_router
from .core.config import settings
from .middleware.audit_middleware import AuditMiddleware

# Tables come from Alembic: run `python manage.py migrate` (start.sh does).
app = FastAPI(title="AEGIS - Adaptive Enterprise Governance & Intelligence System")

app.add_middleware(AuditMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})
    return response


app.include_router(api_router, prefix="/api")


@app.get("/healthz")
def health():
    return {"status": "ok"}
