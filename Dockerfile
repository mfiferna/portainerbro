FROM python:3.11-slim

# Create working directory
WORKDIR /app

# Install system dependencies including curl for health checks
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app.py ./

# Expose port used by the Flask app
EXPOSE 5000

# Default command uses gunicorn for production
# PORT environment variable can override the default 5000
CMD gunicorn --bind 0.0.0.0:${PORT:-5000} app:app