#!/bin/bash
set -e

echo "=================================================="
echo "  Taskflow - Executor"
echo "=================================================="
echo "  Workspace: /data/workspace"
echo "  Outputs:   /data/outputs"
echo "=================================================="
echo ""

# Ensure directories exist
mkdir -p /data/workspace /data/outputs

# Start the executor daemon

exec python -u -m taskflow.executor_daemon


