FROM python:3.9-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY mq_promoter/requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the mq_promoter application
COPY mq_promoter/ .

# Copy startup script
COPY docker/mqpromoter/start.sh /app/start.sh

# Create logs directory
RUN mkdir -p logs

# Create static directories if they don't exist
#RUN mkdir -p static/users static/groups

# Make startup script executable
RUN chmod +x /app/start.sh

# Set environment variables
ENV FLASK_APP=app.py
ENV FLASK_ENV=production
ENV PYTHONUNBUFFERED=1

# Expose port 4567
EXPOSE 4567

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:4567/ || exit 1

# Run the application
CMD ["/app/start.sh"]
