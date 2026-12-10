#!/usr/bin/env bash
set -euo pipefail
: "${SANDBOX_ENABLED:?SANDBOX_ENABLED must be set}"
: "${SANDBOX_IMAGE:?SANDBOX_IMAGE must be set}"
if [[ "$SANDBOX_ENABLED" != "true" ]]; then
  echo "Refusing worker startup: SANDBOX_ENABLED must be true on this dedicated worker host." >&2
  exit 1
fi
if [[ ! "$SANDBOX_IMAGE" =~ @sha256:[0-9a-f]{64}$ ]]; then
  echo "Refusing worker startup: SANDBOX_IMAGE must end with an immutable sha256 digest." >&2
  exit 1
fi
command -v docker >/dev/null
docker info >/dev/null
docker image inspect "$SANDBOX_IMAGE" >/dev/null 2>&1 || {
  echo "Required sandbox image is not preloaded locally; runtime pulls are disabled." >&2
  exit 1
}
echo "Worker host checks passed; configured image digest is present."
