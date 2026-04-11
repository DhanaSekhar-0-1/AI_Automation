#!/usr/bin/env bash
# scripts/pull_models.sh
# Downloads required Ollama models. Run once after installing Ollama.

set -e
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'

echo -e "${GREEN}=== Pulling Ollama Models ===${NC}"

if ! command -v ollama &>/dev/null; then
  echo "ERROR: ollama not installed. Visit https://ollama.ai"
  exit 1
fi

# Start Ollama server if not running
if ! curl -s http://localhost:11434/api/tags > /dev/null 2>&1; then
  echo "Starting Ollama server..."
  ollama serve &
  sleep 3
fi

# Primary model
echo -e "${YELLOW}Pulling mistral:7b-instruct (~4.1GB)...${NC}"
ollama pull mistral:7b-instruct
echo -e "${GREEN}✓ mistral:7b-instruct ready${NC}"

# Lightweight fallback
echo -e "${YELLOW}Pulling phi3:mini (~2.3GB) as fallback...${NC}"
ollama pull phi3:mini
echo -e "${GREEN}✓ phi3:mini ready${NC}"

echo ""
echo "Available models:"
ollama list
