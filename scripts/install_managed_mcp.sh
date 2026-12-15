#!/usr/bin/env bash
# Build from the fixed agent image and locked registry dependencies inside Lima.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[[ "$(uname -s)" == Linux ]] || { echo 'Run inside the Linux VM.' >&2; exit 2; }
BASE=sha256:1c699e85c4765335983513403bc9edb812ffcc88dab0f9132274406079fdee5a
docker image inspect "$BASE" >/dev/null
docker tag "$BASE" poc-approved-agent-base:local
image=$(docker build --quiet "$ROOT/deploy/mcp")
[[ "$image" =~ ^sha256:[a-f0-9]{64}$ ]] || { echo 'Expected a built image digest.' >&2; exit 1; }
state="$HOME/.local/state/gvisor-poc-worker"
mkdir -p "$state"
chmod 700 "$state"
printf '%s\n' "$image" > "$state/mcp-agent-image.new"
chmod 600 "$state/mcp-agent-image.new"
mv "$state/mcp-agent-image.new" "$state/mcp-agent-image"
echo 'Approved Filesystem MCP image installed. Issue a grant to enable it.'
