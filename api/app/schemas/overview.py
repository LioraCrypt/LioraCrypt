from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class PairOverview(BaseModel):
    symbol: str
    base_asset: str
    quote_asset: str
    base_name: str

    last_trade_date: date | None
    last_close_time: datetime | None
    last_close_price: Decimal | None

    return_1d: Decimal | None
    return_7d: Decimal | None
    return_30d: Decimal | None

    ma_7d: Decimal | None
    ma_30d: Decimal | None
    volatility_30d_annualized: float | None
    nb_rendements_30d: int | None

    last_requested_at: datetime | None
    last_loaded_at: datetime | None
    hours_since_last_close: int | None
    is_fresh: bool
    computed_at: datetime