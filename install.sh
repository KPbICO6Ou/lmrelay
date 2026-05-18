#!/usr/bin/env sh
# freellama installer
# Usage: curl -sSL https://raw.githubusercontent.com/freellama/freellama/main/install.sh | sh
set -eu

if command -v uv >/dev/null 2>&1; then
  uv tool install freellama
elif command -v pipx >/dev/null 2>&1; then
  pipx install freellama
elif command -v pip3 >/dev/null 2>&1; then
  pip3 install --user freellama
elif command -v pip >/dev/null 2>&1; then
  pip install --user freellama
else
  echo "Error: no uv / pipx / pip / pip3 found. Install Python 3.11+ first."
  exit 1
fi

echo
echo "Installed. Next:"
echo "  freellama init       # interactive setup wizard"
echo "  freellama serve      # start the gateway on :11434"
