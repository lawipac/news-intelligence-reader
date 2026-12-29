#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ -z $(git status --porcelain) ]] || { echo 'Commit reviewed changes before release'; exit 1; }
version=$(tr -d '\r\n' < deploy/VERSION)
tag="news-intelligence-reader:$version"
if docker image inspect "$tag" >/dev/null 2>&1; then echo 'Select a new immutable release version'; exit 1; fi
(cd backend && uv run --frozen ruff check app tests && READER_SKIP_DOTENV=1 uv run --frozen pytest -q tests ../deploy/tests)
docker buildx build --platform linux/amd64 --load --build-arg REVISION="$(git rev-parse HEAD)" \
  --build-arg VERSION="$version" -f deploy/Dockerfile -t "$tag" .
