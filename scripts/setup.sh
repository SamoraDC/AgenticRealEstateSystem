#!/bin/bash
# Prepares the project: installs uv if needed, the dependencies and a first .env file.
set -e
cd "$(dirname "$0")/.."

if ! command -v uv &> /dev/null; then
    case "$OSTYPE" in
        linux*|darwin*)
            echo "Installing uv..."
            curl -LsSf https://astral.sh/uv/install.sh | sh
            export PATH="$HOME/.local/bin:$PATH"
            ;;
        *)
            echo "Install uv first. In PowerShell: irm https://astral.sh/uv/install.ps1 | iex"
            exit 1
            ;;
    esac
fi

echo "Installing the dependencies..."
uv sync

if [ ! -f .env ]; then
    cp .env.example .env
    echo "Created .env. Fill in the keys you have, or none to try the application first."
fi

echo "Checking the installation..."
uv run python -c "import api_server, main"

echo
echo "Ready. Next steps:"
echo "  uv run python api_server.py        application at http://localhost:8000"
echo "  uv run python main.py --trace      conversation in the terminal"
echo "  uv run pytest                      tests"
