# Use official Python as base
FROM python:3.11-slim

# Install dependencies (curl for Ollama install)
RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*

# Install Ollama
RUN curl -fsSL https://ollama.com/download/Ollama-linux-amd64.tgz | tar -xvz -C /usr/local/bin

# Set working directory
WORKDIR /app

# Copy requirements
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy your app
COPY . .

# Expose Flask port
EXPOSE 5000

# Start Ollama + Flask together
CMD ollama serve & gunicorn -b 0.0.0.0:5000 application:application
