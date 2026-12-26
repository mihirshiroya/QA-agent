#!/bin/sh
# Exercise restart and restore on disposable synthetic data only.
set -eu
cache=$(docker run --network none -d "$(docker compose images -q redis)" redis-server --appendonly yes --appendfsync always)
db=''
cleanup() {
    docker rm -fv "$cache" >/dev/null
    if [ -n "$db" ]; then docker rm -fv "$db" >/dev/null; fi
}
trap cleanup EXIT
db=$(docker run --network none -d -e POSTGRES_HOST_AUTH_METHOD=trust "$(docker compose images -q postgres)")
ready() {
    for i in $(seq 1 45); do
        if docker exec "$@" >/dev/null 2>&1; then return 0; fi
        sleep 1
    done
    return 1
}
ready "$cache" redis-cli ping
docker exec "$cache" redis-cli set fixture pending
docker restart "$cache" >/dev/null
ready "$cache" redis-cli ping
test "$(docker exec "$cache" redis-cli get fixture)" = pending
ready "$db" pg_isready -h localhost -U postgres
docker exec -u postgres "$db" sh -ec '
    createdb original
    psql -v ON_ERROR_STOP=1 original -c "CREATE TABLE results (id int); INSERT INTO results VALUES (42);"
    pg_dump -Fc original -f /tmp/fixture.dump
    createdb restored
    pg_restore --exit-on-error -d restored /tmp/fixture.dump
    test "$(psql -At restored -c "SELECT id FROM results")" = 42
'
echo 'Redis restart and PostgreSQL restore passed'
