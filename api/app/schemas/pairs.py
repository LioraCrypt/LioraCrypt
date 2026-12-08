from pydantic import BaseModel


class Pair(BaseModel):
    symbol: str
    base_asset: str
    quote_asset: str
    base_name: str