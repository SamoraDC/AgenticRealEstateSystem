#!/bin/bash
# Starts the API, which also serves the interface at http://localhost:8000
cd "$(dirname "$0")/.." || exit 1
exec uv run python api_server.py
