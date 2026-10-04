from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import UserEvent
from app.schemas.event import EventCreate


async def track_event(db: AsyncSession, user_id: int | None, event_data: EventCreate) -> UserEvent:
    event = UserEvent(
        user_id=user_id,
        session_id=event_data.session_id,
        event_type=event_data.event_type,
        event_data=event_data.event_data,
        page_url=event_data.page_url,
        product_id=event_data.product_id,
    )
    db.add(event)
    await db.flush()
    return event
