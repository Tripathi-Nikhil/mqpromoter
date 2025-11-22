#!/bin/bash

# Production startup script for MQ Promoter
set -e

# Create necessary directories
mkdir -p logs
mkdir -p static/users
mkdir -p static/groups

# Set proper permissions
chmod 755 static/users
chmod 755 static/groups
chmod 755 logs

# Check if .env file exists
if [ ! -f .env ]; then
    echo "WARNING: .env file not found. Using default configuration."
    echo "Please copy env.example to .env and update the values."
fi

# Check if Gunicorn config exists
if [ -f gunicorn.conf.py ]; then
    echo "Using Gunicorn configuration from gunicorn.conf.py"
    exec gunicorn -c gunicorn.conf.py app:app
else
    echo "Using default Gunicorn configuration"
    # Start the application with Gunicorn for production
    echo "Starting MQ Promoter in production mode..."
    exec gunicorn \
        --bind ${HOST:-0.0.0.0}:${PORT:-4567} \
        --workers ${WORKERS:-4} \
        --worker-class sync \
        --worker-connections 1000 \
        --max-requests 1000 \
        --max-requests-jitter 100 \
        --timeout 120 \
        --keep-alive 2 \
        --preload \
        --access-logfile - \
        --error-logfile - \
        --log-level info \
        app:app
fi
