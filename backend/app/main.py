from fastapi import FastAPI

from app.api.routes import router
from app.config import settings

app = FastAPI(title="Armora Mini — AI Agent JDIH")
app.include_router(router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "app": settings.app_name}