import json
import logging

from aiokafka import AIOKafkaProducer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.event import UserEvent
from app.schemas.event import EventCreate

logger = logging.getLogger(__name__)

# Module-level producer — initialized in app lifespan
_kafka_producer: AIOKafkaProducer | None = None


async def init_kafka_producer() -> None:
    global _kafka_producer
    try:
        _kafka_producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        )
        await _kafka_producer.start()
        logger.info("Kafka producer started")
    except Exception as e:
        logger.warning(f"Kafka producer failed to start (non-fatal): {e}")
        _kafka_producer = None


async def close_kafka_producer() -> None:
    global _kafka_producer
    if _kafka_producer:
        await _kafka_producer.stop()
        _kafka_producer = None


async def track_event(db: AsyncSession, user_id: int | None, event_data: EventCreate) -> UserEvent:
    # Persist to PostgreSQL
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

    # TODO: Batching and retry logic for Kafka to handle high throughput and transient failures
    # Also publish to Kafka for real-time processing
    if _kafka_producer:
        try:
            kafka_payload = {
                "event_id": event.id,
                "user_id": user_id,
                "session_id": event_data.session_id,
                "event_type": event_data.event_type,
                "event_data": event_data.event_data,
                "page_url": event_data.page_url,
                "product_id": event_data.product_id,
            }
            await _kafka_producer.send("user_events", value=kafka_payload)
        except Exception as e:
            logger.warning(f"Failed to send event to Kafka: {e}")

    return event
