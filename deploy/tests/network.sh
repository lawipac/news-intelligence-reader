#!/bin/sh
# Standalone offline Compose merge regression. Only synthetic settings are rendered.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
dir=$(mktemp -d)
cd "$dir"
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES READER_PUBLIC_URL READER_PORT MINIFLUX_URL READER_NETWORK READER_IMAGE
mkdir reader upstream
cp "$root/compose.yaml" reader/
cp "$root/.env.example" reader/.env
cp "$root/examples/lan.override.yaml" reader/compose.override.yaml
cat > upstream/compose.yaml <<'EOF'
name: news-intel
services:
  db:
    image: postgres:17
    volumes: ["pgdata:/var/lib/postgresql/data"]
  miniflux:
    image: miniflux/miniflux:2.3.5
    depends_on: [db]
    environment:
      BASE_URL: http://localhost:8086
    ports:
      - "127.0.0.1:8086:8080"
      - "100.127.254.35:8086:8080"
      - "192.168.1.56:8086:8080"
volumes:
  pgdata:
EOF
printf 'services:\n  ai-worker:\n    image: synthetic-worker\n    depends_on: [db]\n' > upstream/compose.ai.yaml
docker compose version
cd reader
docker compose config > review
grep -q 'host_ip: 192.168.1.56' review
grep -q 'host_ip: 127.0.0.1' review
grep -q 'READER_PUBLIC_URL: https://reader-review.lawipac.com' review
grep -q 'MINIFLUX_URL: http://miniflux:8080' review
grep -q 'name: reader-miniflux' review
for port in 8880 8881 8882; do grep -q "http://192.168.1.78:$port" review; done
READER_PUBLIC_URL=https://news.lawipac.com docker compose config -q
cd ../upstream
for mode in override private ssh; do
  cp "$root/examples/miniflux.$mode.yaml" compose.override.yaml
  docker compose config -q
  docker compose -f compose.yaml -f compose.ai.yaml -f compose.override.yaml config > merged
  grep -q 'name: reader-miniflux' merged
  grep -q 'name: news-intel_pgdata' merged
  grep -q 'BASE_URL: http://localhost:8086' merged
  grep -q 'host_ip: 127.0.0.1' merged
  # Only Miniflux belongs to both networks.
  awk '/^  [a-z-]+:$/ {svc=$1} /^      reader:/ {if(svc!="miniflux:") exit 1; n++} /^      default:/ {d++} END {if(n!=1 || d!=3) exit 1}' merged
  case "$mode" in
    override) count=3; grep -q 'host_ip: 192.168.1.56' merged ;;
    private) count=2; grep -q 'host_ip: 100.127.254.35' merged ;;
    ssh) count=1 ;;
  esac
  test "$(grep -c 'host_ip:' merged)" = "$count"
  echo "$mode passed"
done
echo 'Offline Compose checks passed'
