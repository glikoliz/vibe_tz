#!/bin/bash

set -e

if [ ! -f .env ]; then
  echo "⚠️ .env file not found. Copying from .env.example..."
  cp .env.example .env
fi

mkdir -p data

echo "Building and starting Docker containers..."
docker compose up --build -d

echo "Done! The application is running at http://localhost:8000"