#!/bin/bash

# Create necessary directories if they don't exist
mkdir -p /app/logs
mkdir -p /app/static/users
mkdir -p /app/static/groups

# Set proper permissions
chmod 755 /app/static/users
chmod 755 /app/static/groups

# Start the application
exec python app.py --host 0.0.0.0 --port 4567
