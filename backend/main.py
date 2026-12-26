"""Standard ASGI entrypoint for FastAPI deployment hosts (Railway, Render, Vercel, uvicorn main:app)."""
from app.wallet.api import app

__all__ = ["app"]
