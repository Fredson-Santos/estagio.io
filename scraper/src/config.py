from pydantic_settings import BaseSettings, SettingsConfigDict


class ScraperSettings(BaseSettings):
    SCRAPER_DB_PATH: str = "./scraper.db"
    BACKEND_URL: str = "http://backend:8000"
    BACKEND_API_KEY: str = ""
    ETL_INTERVAL_HOURS: int = 6
    # Janela sem ser vista na origem antes de fechar a vaga (plataformas reconciliadas)
    STALE_AFTER_HOURS: int = 72

    @property
    def DATABASE_URL(self) -> str:
        return f"sqlite+aiosqlite:///{self.SCRAPER_DB_PATH}"

    model_config = SettingsConfigDict(env_file=(".env", "../.env"), env_ignore_empty=True, extra="ignore")


settings = ScraperSettings()
