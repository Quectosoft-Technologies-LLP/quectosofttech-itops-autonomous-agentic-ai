#!/bin/bash
# ITOps AI Agent - Database Migration Script

set -e

echo "ITOps AI Agent - Database Migration"
echo "===================================="

# Check if DATABASE_URL is set
if [ -z "$DATABASE_URL" ]; then
    echo "Error: DATABASE_URL environment variable not set"
    echo "Please set it or source your .env file"
    exit 1
fi

# Check if alembic is installed
if ! command -v alembic &> /dev/null; then
    echo "Installing alembic..."
    pip install alembic
fi

# Initialize alembic if not already done
if [ ! -d "alembic" ]; then
    echo "Initializing alembic..."
    alembic init alembic
    
    # Update alembic.ini with database URL
    sed -i "s|sqlalchemy.url = driver://user:pass@localhost/dbname|sqlalchemy.url = ${DATABASE_URL}|g" alembic.ini
fi

echo ""
echo "Available commands:"
echo "  ./scripts/migrate.sh upgrade     - Run pending migrations"
echo "  ./scripts/migrate.sh downgrade   - Rollback last migration"
echo "  ./scripts/migrate.sh create      - Create new migration"
echo "  ./scripts/migrate.sh history     - Show migration history"
echo "  ./scripts/migrate.sh current     - Show current revision"
echo ""

case "${1:-upgrade}" in
    upgrade)
        echo "Running upgrade..."
        alembic upgrade head
        ;;
    downgrade)
        echo "Running downgrade..."
        alembic downgrade -1
        ;;
    create)
        if [ -z "$2" ]; then
            echo "Error: Migration message required"
            echo "Usage: ./scripts/migrate.sh create 'add users table'"
            exit 1
        fi
        echo "Creating migration: $2"
        alembic revision --autogenerate -m "$2"
        ;;
    history)
        alembic history --verbose
        ;;
    current)
        alembic current
        ;;
    *)
        echo "Unknown command: $1"
        echo "Usage: ./scripts/migrate.sh [upgrade|downgrade|create|history|current]"
        exit 1
        ;;
esac

echo "Done!"
