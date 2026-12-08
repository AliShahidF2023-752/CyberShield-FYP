#!/usr/bin/env bash
# CyberShield setup for Windows (WSL2 required)
# This is a placeholder — actual implementation in M16 when production scripts are finalized
set -euo pipefail

echo "=== CyberShield Windows Setup (WSL2) ==="
echo ""
echo "This script assumes you are running inside WSL2 with Ubuntu 22.04+."
echo ""
echo "Prerequisites:"
echo "  1. WSL2 installed: wsl --install"
echo "  2. Ubuntu 22.04+ installed from Microsoft Store"
echo "  3. Inside WSL: sudo apt update && sudo apt install -y build-essential git curl"
echo ""
echo "Next steps:"
echo "  1. Clone this repository into WSL: git clone <your-repo> ~/cybershield"
echo "  2. cd ~/cybershield"
echo "  3. Run: ./scripts/setup.sh"
echo ""
echo "For native Windows (non-WSL), see docs/WINDOWS_NATIVE.md (created in M16)."
echo ""
exit 0