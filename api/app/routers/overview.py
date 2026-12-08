from fastapi import APIRouter

from app.schemas.overview import PairOverview
from app.services.overview import fetch_overview


router = APIRouter(
    prefix="/overview",
    tags=["Overview"]
)


@router.get("", response_model=list[PairOverview])
def get_overview():
    return fetch_overview()