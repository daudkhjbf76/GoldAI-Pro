import asyncio

from sqlalchemy.exc import SQLAlchemyError

from config.settings import settings
from models.base import Base
from database.connection import engine
from utils.logger import get_logger

logger = get_logger(__name__)


async def init_db() -> None:
    """Initialize the database schema using SQLAlchemy metadata."""
    try:
        logger.info("Initializing database schema at %s", settings.database_path)
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        logger.info("Database initialization complete")
    except SQLAlchemyError as error:
        logger.exception("Failed to initialize the database: %s", error)
        raise


if __name__ == "__main__":
    asyncio.run(init_db())
