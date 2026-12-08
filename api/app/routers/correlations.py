from typing import Literal

from fastapi import APIRouter

from app.schemas.correlations import Correlation
from app.services.correlations import fetch_correlations


router = APIRouter(
    prefix="/correlations",
    tags=["Correlations"]
)


@router.get("", response_model=list[Correlation])
def get_correlations(
    quote_asset: Literal["EUR", "USDT"] | None = None,
    window_days: Literal[30, 90, 365] | None = None
):
    return fetch_correlations(quote_asset, window_days)