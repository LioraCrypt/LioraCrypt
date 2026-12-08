from datetime import date

from pydantic import BaseModel


class Correlation(BaseModel):
    quote_asset: str
    symbol_a: str
    symbol_b: str
    window_days: int
    start_date: date
    end_date: date
    correlation: float | None
    nb_jours: int