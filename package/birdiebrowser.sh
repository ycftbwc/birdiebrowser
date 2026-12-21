#!/usr/bin/env bash
set -euo pipefail
HERE="$(dirname "$(readlink -f "$0")")"
export MOZ_ENABLE_WAYLAND="${MOZ_ENABLE_WAYLAND:-1}"
if [ -x "${HERE}/birdiebrowser" ]; then
  exec "${HERE}/birdiebrowser" "$@"
else
  exec "${HERE}/firefox" "$@"
fi
