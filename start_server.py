"""Development server: starts the API again whenever a Python file changes."""

import uvicorn

from config import PROJECT_ROOT, get_settings

if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(
        "api_server:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True,
        reload_dirs=[str(PROJECT_ROOT / "app"), str(PROJECT_ROOT / "config")],
    )
