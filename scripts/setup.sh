#!/bin/bash
# ITOps AI Agent - Setup Script

set -e

echo "==================================="
echo "ITOps AI Agent - Setup"
echo "==================================="
echo ""

# Check Python version
PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
REQUIRED_VERSION="3.11"

if [ "$(printf '%s\n' "$REQUIRED_VERSION" "$PYTHON_VERSION" | sort -V | head -n1)" != "$REQUIRED_VERSION" ]; then
    echo "Error: Python $REQUIRED_VERSION or higher is required (found $PYTHON_VERSION)"
    exit 1
fi

echo "Python version: $PYTHON_VERSION"

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
echo "Upgrading pip..."
pip install --upgrade pip

# Install dependencies
echo "Installing dependencies..."
pip install -e ".[dev]"

# Create .env if it doesn't exist
if [ ! -f ".env" ]; then
    echo "Creating .env file..."
    cp .env.example .env
    echo ""
    echo "================================================"
    echo "IMPORTANT: Please edit .env with your API keys"
    echo "================================================"
    echo ""
fi

# Create necessary directories
echo "Creating directories..."
mkdir -p logs data secrets

# Run tests
echo ""
echo "Running tests..."
pytest tests/unit -v --tb=short || true

echo ""
echo "==================================="
echo "Setup complete!"
echo "==================================="
echo ""
echo "Next steps:"
echo "1. Edit .env with your API keys"
echo "2. Run: make run"
echo "3. Open: http://localhost:8000/docs"
echo ""
