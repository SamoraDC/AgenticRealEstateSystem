"""Entry point of the API: ``uv run python api_server.py`` or ``uvicorn api_server:app``."""

import uvicorn

from app.api import create_app
from config import get_settings

app = create_app()

if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(app, host=settings.api_host, port=settings.api_port)
