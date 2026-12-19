#!/usr/bin/env bash
set -euo pipefail
cd /opt/FitCoach-AI
git fetch origin gms-ai-v1-bootstrap
git checkout gms-ai-v1-bootstrap
git reset --hard origin/gms-ai-v1-bootstrap
cd GMS_AI
docker compose up --build -d
docker compose ps
