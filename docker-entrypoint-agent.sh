#!/bin/bash
set -e

echo "=================================================="
echo "  🚀 TaskFlow Agent — Recursive Mode"
echo "=================================================="
echo "  Provider: ollama"
echo "  Model:    phi4"
echo "  Mode:     agent"
echo "=================================================="
echo ""

# Ensure directories exist
mkdir -p /data/workspace /data/outputs

# Start the recursive agent loop
exec python -u -m taskflow.agent_loop


