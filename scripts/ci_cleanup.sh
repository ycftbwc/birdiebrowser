#!/usr/bin/env bash
set -euo pipefail

# Free disk space on GitHub-hosted Ubuntu runners and optionally provision swap.
SWAP_GB="${1:-0}"

echo "=== Disk usage before cleanup ==="
df -h

sudo rm -rf \
  /usr/local/lib/android \
  /usr/local/.ghcup \
  /usr/lib/jvm \
  /usr/lib/google-cloud-sdk \
  /usr/lib/dotnet \
  /usr/share/swift \
  /usr/share/dotnet \
  /opt/ghc \
  /opt/hostedtoolcache/CodeQL || true

# Note: skipping docker system prune -af (saves ~2 min; rm -rf above frees plenty of disk for Firefox)

if [ "$SWAP_GB" -gt 0 ] 2>/dev/null; then
  SWAP_TARGET="/swapfile"
  if [ -d /mnt ] && [ "$(df -BG --output=avail /mnt | tail -1 | tr -dc '0-9')" -gt "$((SWAP_GB + 5))" ]; then
    SWAP_TARGET="/mnt/swapfile"
  fi
  echo "Provisioning ${SWAP_GB}G swap at ${SWAP_TARGET}"
  sudo swapoff -a || true
  sudo rm -f /swapfile /mnt/swapfile
  sudo fallocate -l "${SWAP_GB}G" "${SWAP_TARGET}"
  sudo chmod 600 "${SWAP_TARGET}"
  sudo mkswap "${SWAP_TARGET}"
  sudo swapon "${SWAP_TARGET}"
  free -h
fi

echo "=== Disk usage after cleanup ==="
df -h
