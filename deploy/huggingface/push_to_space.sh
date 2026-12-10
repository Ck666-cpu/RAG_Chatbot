#!/usr/bin/env bash
# Publishes this repository to a Hugging Face Docker Space.
#
#   HF_TOKEN=hf_xxx ./deploy/huggingface/push_to_space.sh <hf-username>/<space-name>
#
# Publishes the last commit (commit your changes first). Works in Git Bash on Windows.
# The token needs "write" access. Create the Space first (SDK: Docker, hardware: CPU basic)
# and add the secrets MASTER_PASSWORD and ADMIN_PASSWORD in its Settings.
set -euo pipefail

SPACE="${1:?usage: push_to_space.sh <hf-username>/<space-name>}"
: "${HF_TOKEN:?set HF_TOKEN to a Hugging Face token with write access}"

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

echo "Staging Space files in $STAGE"
cp "$ROOT/deploy/huggingface/Dockerfile" "$STAGE/Dockerfile"
cp "$ROOT/deploy/huggingface/README.md" "$STAGE/README.md"
mkdir -p "$STAGE/deploy/huggingface"
cp "$ROOT/deploy/huggingface/start.sh" "$STAGE/deploy/huggingface/start.sh"

# Only committed files are published (git archive), so local .env files, databases,
# node_modules and build output can never leak into the Space.
git -C "$ROOT" archive --format=tar HEAD backend frontend-angular | tar -x -C "$STAGE"
rm -rf "$STAGE/backend/tests"

cd "$STAGE"
git init -q -b main
git add -A
git -c user.name="deploy" -c user.email="deploy@users.noreply.huggingface.co" commit -q -m "Deploy $(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo local)"
git push -f "https://user:${HF_TOKEN}@huggingface.co/spaces/${SPACE}" main
echo "Pushed. Build logs: https://huggingface.co/spaces/${SPACE}?logs=build"
