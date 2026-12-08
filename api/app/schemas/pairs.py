from pydantic import BaseModel
from datetime import date, datetime
from decimal import Decimal

class Pair(BaseModel):
    symbol: str
    base_asset: str
    quote_asset: str
    base_name: str

class PairHistory(BaseModel):
    symbol: str
    trade_date: date
    open_time: datetime
    close_time: datetime

    open_price: Decimal | None
    high_price: Decimal | None
    low_price: Decimal | None
    close_price: Decimal

    base_volume: Decimal | None
    quote_volume: Decimal | None
    number_of_trades: int | None

    daily_return: Decimal | None
    log_return: float | None

    ma_7d: Decimal | None
    ma_30d: Decimal | None
    nb_jours_ma_7d: int
    nb_jours_ma_30d: int

    volatility_30d_annualized: float | None
    nb_rendements_30d: int