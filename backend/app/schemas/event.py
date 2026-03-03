from datetime import datetime

from pydantic import BaseModel


class EventCreate(BaseModel):
    event_type: str  # 'view', 'click', 'add_to_cart', 'purchase', 'search'
    session_id: str | None = None
    event_data: dict = {}
    page_url: str | None = None
    product_id: int | None = None


class EventResponse(BaseModel):
    id: int
    user_id: int | None
    session_id: str | None
    event_type: str
    event_data: dict
    page_url: str | None
    product_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}
