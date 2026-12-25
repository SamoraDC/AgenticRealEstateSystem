#!/bin/bash
# Starts the interface for development at http://localhost:3000. The API must be running too.
cd "$(dirname "$0")/../frontend" || exit 1
[ -d node_modules ] || npm install
exec npm run dev
