#!/bin/sh
# Run only disposable containers. No published ports or Docker networks.
set -eu
cd "$(dirname "$0")"
image=${1:?Pass image tag}
name=reader-check-$(cat /proc/sys/kernel/random/uuid)
scratch="$name-state"
docker volume create "$scratch" >/dev/null
cleanup() {
  docker rm -f "$name" >/dev/null 2>&1 || true
  echo "Synthetic Docker volume retained: $scratch"
}
trap cleanup EXIT
# Scope ownership changes to a new Docker volume inside the daemon's UID namespace.
helper() {
  docker run --rm --network none --read-only --security-opt no-new-privileges \
    --cap-drop ALL -v "$scratch:/check" "$image" python -c "$1"
}
docker run --rm --network none --read-only --user 0:0 --cap-drop ALL --cap-add CHOWN \
  --security-opt no-new-privileges -v "$scratch:/check" "$image" python -c \
  'import os; assert not os.listdir("/check"); os.chown("/check",10001,10001)'
helper 'import os; os.mkdir("/check/data"); os.mkdir("/check/keys")'
key_digest() {
  helper 'import hashlib; print(hashlib.sha256(open("/check/keys/secrets/master.v1","rb").read()).hexdigest())'
}
launch() {
  docker run -d --name "$name" --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp --env-file synthetic.env --mount "type=volume,src=$scratch,dst=/data,volume-subpath=data" \
    --mount "type=volume,src=$scratch,dst=/keys,volume-subpath=keys" \
    -v "$PWD:/checks:ro" "$1"
  for i in $(seq 1 90); do
    if docker exec "$name" python /app/probe.py --ready 2>/dev/null; then return; fi
    sleep 2
  done
  docker logs "$name"
  exit 1
}
launch "${PREVIOUS_IMAGE:-$image}"
docker exec "$name" python /checks/simulation.py
docker exec "$name" python /checks/state.py seed
docker stop -t 60 "$name"
docker rm "$name"
key=$(key_digest)
docker run --rm --network none --env-file synthetic.env -v "$scratch:/check" "$image" python /app/migration/snapshot.py export /check/export --data /check/data
docker run --rm --network none --env-file synthetic.env -v "$scratch:/check" "$image" python /app/migration/snapshot.py restore /check/export --data /check/restored
helper 'import os; os.rename("/check/data","/check/prior")'
helper 'import os; os.rename("/check/restored","/check/data")'
launch "$image"
test "$key" = "$(key_digest)"
docker exec "$name" python /checks/state.py verify
docker exec -e DURATION="${DURATION:-0}" "$name" python /checks/endurance.py
docker stop -t 60 "$name"
docker rm "$name"
helper 'import os; os.rename("/check/data","/check/upgraded")'
helper 'import os; os.rename("/check/prior","/check/data")'
launch "${PREVIOUS_IMAGE:-$image}"
docker exec "$name" python /checks/state.py verify
echo 'Reader isolation, snapshot, replacement and rollback passed'
