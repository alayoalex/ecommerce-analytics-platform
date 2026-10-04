from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+asyncpg://ecommerce:ecommerce@localhost:5433/ecommerce"

    # JWT
    jwt_secret: str = "super-secret-key-change-in-prod"
    jwt_algorithm: str = "HS256"
    jwt_expiration_minutes: int = 1440  # 24 hours

    # Kafka
    kafka_bootstrap_servers: str = "localhost:9092"

    # CORS
    cors_origins: str = "http://localhost:3000"

    # App
    app_name: str = "E-Commerce Analytics Platform"
    debug: bool = True

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
