#!/bin/bash

# Setup script for IBM MQ Cluster Project
# This script helps initialize the project with proper security

set -e

echo "=========================================="
echo "IBM MQ Cluster Project Setup"
echo "=========================================="
echo ""

# Check if .env already exists
if [ -f ".env" ]; then
    echo "⚠️  Warning: .env file already exists!"
    read -p "Do you want to overwrite it? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "Setup cancelled."
        exit 0
    fi
fi

# Copy .env.example to .env
echo "📝 Creating .env file from template..."
cp .env.example .env

echo ""
echo "✅ .env file created successfully!"
echo ""
echo "⚠️  IMPORTANT: You must now edit the .env file and replace all placeholder values:"
echo "   - <your-qm1-password>"
echo "   - <your-qm2-password>"
echo "   - <your-qm3-password>"
echo "   - <your-qm4-password>"
echo "   - <your-mqweb-password>"
echo "   - <your-mqpromoter-password>"
echo "   - <your-secret-key>"
echo "   - <your-grafana-password>"
echo "   - <your-mq-password>"
echo ""
echo "💡 Tip: Generate strong passwords using:"
echo "   openssl rand -base64 32"
echo ""
echo "📖 For more information, see SECURITY.md"
echo ""

# Check if SSL directories exist
echo "🔍 Checking SSL certificate directories..."
SSL_DIRS=("docker/qm1/ssl" "docker/qm2/ssl" "docker/qm3/ssl" "docker/qm4/ssl" "docker/mqweb/ssl")
MISSING_SSL=0

for dir in "${SSL_DIRS[@]}"; do
    if [ ! -d "$dir" ]; then
        echo "   ⚠️  Missing: $dir"
        MISSING_SSL=1
    else
        echo "   ✅ Found: $dir"
    fi
done

if [ $MISSING_SSL -eq 1 ]; then
    echo ""
    echo "⚠️  Warning: Some SSL directories are missing."
    echo "   You need to create them and add your SSL certificates before starting the services."
fi

echo ""
echo "=========================================="
echo "Setup Complete!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "1. Edit .env and replace all placeholder values"
echo "2. Add SSL certificates to the ssl/ directories"
echo "3. Run: docker-compose up -d"
echo ""
