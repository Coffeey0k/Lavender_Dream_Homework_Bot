from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: str = Field(alias="BOT_TOKEN")
    # OWNER_IDS accepts a comma-separated list. OWNER_ID remains supported
    # for backwards compatibility with existing Render environments.
    owner_ids_raw: str = Field(default="", alias="OWNER_IDS")
    owner_id: int | None = Field(default=None, alias="OWNER_ID")
    life_channel_id: int = Field(alias="LIFE_CHANNEL_ID")
    database_url: str = Field(alias="DATABASE_URL")
    webhook_base_url: str = Field(default="", alias="WEBHOOK_BASE_URL")
    webhook_secret: str = Field(default="", alias="WEBHOOK_SECRET")
    port: int = Field(default=10000, alias="PORT")

    @property
    def owner_ids(self) -> set[int]:
        ids: set[int] = set()
        if self.owner_id is not None:
            ids.add(self.owner_id)

        for raw_id in self.owner_ids_raw.split(","):
            raw_id = raw_id.strip()
            if raw_id:
                try:
                    ids.add(int(raw_id))
                except ValueError as exc:
                    raise ValueError(
                        f"Invalid Telegram ID in OWNER_IDS: {raw_id!r}"
                    ) from exc

        if not ids:
            raise ValueError("Set at least one owner using OWNER_IDS or OWNER_ID")
        return ids

    def is_owner(self, user_id: int) -> bool:
        return user_id in self.owner_ids

    @field_validator("database_url")
    @classmethod
    def use_async_driver(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+asyncpg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return value


settings = Settings()
