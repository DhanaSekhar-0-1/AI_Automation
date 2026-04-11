#!/usr/bin/env bash
# scripts/setup.sh
# One-shot Phase 1 setup script for Python 3.12
# Run from project root: bash scripts/setup.sh

set -e
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'

echo -e "${GREEN}=== BookLeaf AI Automation — Setup ===${NC}"

# 1. Python version check
PY_VER=$(python3 --version 2>&1)
echo "Python: $PY_VER"

# 2. Virtual environment
if [ ! -d ".venv" ]; then
  echo -e "${YELLOW}Creating virtual environment...${NC}"
  python3 -m venv .venv
fi
source .venv/bin/activate
echo "Venv: $(which python)"

# 3. Install dependencies
echo -e "${YELLOW}Installing Python packages...${NC}"
pip install --upgrade pip -q
pip install -r requirements.txt -q
echo -e "${GREEN}✓ Packages installed${NC}"

# 4. .env file
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo -e "${YELLOW}⚠  .env created from .env.example — fill in your API keys!${NC}"
else
  echo "✓ .env already exists"
fi

# 5. Docker check
if command -v docker &>/dev/null; then
  echo "✓ Docker found: $(docker --version)"
else
  echo -e "${YELLOW}⚠  Docker not found — install from docker.com to run N8N${NC}"
fi

# 6. Ollama check
if command -v ollama &>/dev/null; then
  echo "✓ Ollama found: $(ollama --version)"
else
  echo -e "${YELLOW}⚠  Ollama not found — install from ollama.ai${NC}"
  echo "   Then run: bash scripts/pull_models.sh"
fi

echo ""
echo -e "${GREEN}=== Setup complete ===${NC}"
echo "Next steps:"
echo "  1. Fill in .env with your Airtable API key + Base ID"
echo "  2. bash scripts/pull_models.sh   (downloads Mistral)"
echo "  3. docker-compose up -d n8n      (starts N8N)"
echo "  4. uvicorn workflows.intake_pipeline:app --reload"
