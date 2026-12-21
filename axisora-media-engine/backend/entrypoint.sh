#!/bin/sh
set -e

echo "Running database migrations..."
alembic upgrade head

echo "Running idempotent database seed..."
python -m app.seed

echo "Starting command: $@"
exec "$@"
