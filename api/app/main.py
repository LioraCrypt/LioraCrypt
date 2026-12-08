from fastapi import FastAPI
from app.config import settings

#import routes
from app.routers import pairs, overview, correlations


app = FastAPI(
    title=settings.api_name,
    version=settings.api_version
)

#ajout des routes
app.include_router(pairs.router)
app.include_router(overview.router)
app.include_router(correlations.router)


@app.get("/health")
def health_check():
    return {"status": "ok"}