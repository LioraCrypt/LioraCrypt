from datetime import date

from fastapi import APIRouter, HTTPException, Path, Query

from app.schemas.pairs import Pair, PairHistory
from app.services.pairs import fetch_pairs, fetch_pair_history


router = APIRouter(
    prefix="/pairs",
    tags=["Pairs"]
)


@router.get("", response_model=list[Pair])
def get_pairs():
    return fetch_pairs()


@router.get("/{symbol}/history", response_model=list[PairHistory])
def get_pair_history(
    symbol: str = Path(pattern=r"^[A-Z0-9]{3,20}$"),
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(default=365, ge=1, le=1000)
):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=422,
            detail="start_date must be before or equal to end_date"
        )

    return fetch_pair_history(
        symbol,
        start_date,
        end_date,
        limit
    )