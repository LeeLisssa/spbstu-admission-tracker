import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    bot_token: str
    database_url: str
    poll_interval_seconds: int

    @staticmethod
    def from_env() -> "Config":
        return Config(
            bot_token=os.environ["BOT_TOKEN"],
            database_url=os.environ.get(
                "DATABASE_URL",
                "postgresql://app:app@localhost:5432/admission",
            ),
            poll_interval_seconds=int(os.environ.get("POLL_INTERVAL_SECONDS", "1800")),
        )
