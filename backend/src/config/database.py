from src.config.settings import AppSettings
from src.infra.database.alchemist.session import Database


def make_database(settings: AppSettings) -> Database:
    return Database(
        settings.database_url,
        echo=settings.DB_ECHO,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
    )
