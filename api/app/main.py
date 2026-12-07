from fastapi import FastAPI
from app.config import settings


app = FastAPI(
    title=settings.api_name,
    version=settings.api_version
)


@app.get("/health")
def health_check():
    return {"status": "ok"}