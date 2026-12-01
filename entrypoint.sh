#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e

echo "🚀 Starting FormForge API..."

echo "⏳ Waiting for database to be ready..."
while ! pg_isready -h db -U ${DB_USER:-postgres} > /dev/null 2>&1; do
    sleep 1
done
echo "✅ Database is ready!"

# Run Alembic migrations
echo "🔄 Running database migrations..."
uv run alembic upgrade head
echo "✅ Migrations completed!"

# Check whether to run the seed
if [ "$RUN_SEED" = "true" ]; then
    echo "🌱 Running database seed..."
    
    if [ "$CLEAR_DATA" = "true" ]; then
        echo "⚠️  Clearing existing data..."
        uv run python -m app.database.seed --clear
    else
        uv run python -m app.database.seed
    fi
    
    echo "✅ Seed completed!"
fi

echo "🎯 Starting application..."
exec "$@"
