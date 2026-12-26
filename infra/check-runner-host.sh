#!/bin/sh
# A necessary precondition only. This does not certify network isolation.
set -eu
cd "$(dirname "$0")/.."
image=$(docker compose images -q redis)
test -n "$image" || { echo "Start Redis with Compose first" >&2; exit 1; }
docker run --rm --network none --cap-drop ALL --read-only \
  --security-opt no-new-privileges --user 65534:65534 \
  --memory 128m --cpus 0.5 "$image" sh -ec '
    cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max
    test "$(cat /sys/fs/cgroup/memory.max)" = 134217728
    awk "\$1 != \"max\" && \$1 * 2 == \$2 {ok=1} END {exit !ok}" /sys/fs/cgroup/cpu.max
  ' || { echo "Runner unavailable. Verify delegated cgroup v2 limits." >&2; exit 1; }
