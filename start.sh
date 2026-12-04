#!/usr/bin/env bash
# Start all services in Docker
set -e

docker compose up -d --build

echo "All services are up."
echo "  API        : http://localhost:${API_PORT:-8000}"
echo "  PostgreSQL : only inside the Docker network (db:5432), no persistent volume"
