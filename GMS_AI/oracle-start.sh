#!/usr/bin/env bash
set -euo pipefail
cd /opt/FitCoach-AI/GMS_AI
if [[ ! -f .env ]]; then
  echo "Missing /opt/FitCoach-AI/GMS_AI/.env"
  echo "Copy .env.example to .env and set GROQ_API_KEY and GMS_API_KEY first."
  exit 1
fi
docker compose up --build -d
docker compose ps
docker compose logs --tail=80
