from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from environment variables (or a .env file).

    Inside Docker Compose the hostnames are the service names
    (postgres, mongo, rabbitmq), not localhost.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "PrintFarm Orchestrator"
    postgres_dsn: str = "postgresql+asyncpg://printfarm:printfarm@localhost:5432/printfarm"
    mongo_url: str = "mongodb://printfarm:printfarm@localhost:27017"
    rabbitmq_url: str = "amqp://printfarm:printfarm@localhost:5672/"
    queue_prefix: str = ""  # the tests set it, so that they never use the real queues
    simulator_seconds_per_minute: float = 1  # a 90-minute job "prints" for 90 seconds


settings = Settings()
