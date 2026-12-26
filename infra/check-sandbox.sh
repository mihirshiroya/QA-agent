#!/bin/sh
# Offline container primitives only. No browser or staging connection.
set -eu
cd "$(dirname "$0")/.."
image=$(docker compose images -q redis)
test -n "$image"
id=$(docker create --network none --cap-drop ALL --read-only \
    --security-opt no-new-privileges --user 65534:65534 \
    --entrypoint sh "$image" -ec '
        test "$(id -u)" = 65534
        test "$(ls /sys/class/net)" = lo
        test "$(wc -l < /proc/net/route)" = 1
        test ! -S /var/run/docker.sock
        grep -Eq "^NoNewPrivs:[[:space:]]+1$" /proc/self/status
        grep -Eq "^CapEff:[[:space:]]+0+$" /proc/self/status
        echo isolated
        exec sleep 60
    ')
trap 'docker rm -f "$id" >/dev/null' EXIT
docker start "$id" >/dev/null
code=0
timeout 3 docker wait "$id" >/dev/null || code=$?
test "$code" = 124
test "$(docker logs "$id")" = isolated
docker kill "$id" >/dev/null
test "$(docker wait "$id")" = 137
echo "Offline isolation and forced termination verified"
