import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.routers import auth, cart, events, orders, products
from app.services.event_service import close_kafka_producer, init_kafka_producer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting E-Commerce Analytics Platform...")
    await init_kafka_producer()
    logger.info("Backend ready.")
    yield
    # Shutdown
    await close_kafka_producer()
    logger.info("Shutdown complete.")


app = FastAPI(
    title=settings.app_name,
    description="Full-stack e-commerce platform with real-time analytics pipeline",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix="/api")
app.include_router(products.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(cart.router, prefix="/api")
app.include_router(events.router, prefix="/api")


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": settings.app_name}
