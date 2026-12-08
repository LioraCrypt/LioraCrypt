from fastapi import APIRouter

from app.schemas.pairs import Pair
from app.services.pairs import fetch_pairs


router = APIRouter(
    prefix="/pairs",
    tags=["Pairs"]
)


@router.get("", response_model=list[Pair])
def get_pairs():
    return fetch_pairs()