import uvicorn

from backend.app import create_app
from config.settings import settings


def main() -> None:
    """Run the FastAPI application using Uvicorn."""
    uvicorn.run(
        "backend.app:app",
        host="127.0.0.1",
        port=8000,
        log_level=settings.LOG_LEVEL.lower(),
        reload=settings.DEBUG,
    )


if __name__ == "__main__":
    main()
