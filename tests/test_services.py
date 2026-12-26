import subprocess
from uuid import uuid4


def execute(service: str, *args: str, data: str = "") -> str:
    return subprocess.run(
        ["docker", "compose", "exec", "-T", service, *args],
        input=data,
        stdout=subprocess.PIPE,
        text=True,
        check=True,
    ).stdout.strip()


def test_postgres() -> None:
    sql = "CREATE TEMP TABLE t(i int); INSERT INTO t VALUES (42); SELECT * FROM t;"
    assert execute("postgres", "psql", "-U", "postgres", "-qAt", "-c", sql) == "42"


def test_redis() -> None:
    key = uuid4().hex
    assert execute("redis", "redis-cli", "SET", key, "ok", "EX", "60") == "OK"
    assert execute("redis", "redis-cli", "GETDEL", key) == "ok"


def test_minio() -> None:
    bucket = f"local/probe-{uuid4().hex}"
    obj = bucket + "/test"
    execute("minio", "mc", "mb", bucket)
    try:
        execute("minio", "mc", "pipe", obj, data="hello")
        assert execute("minio", "mc", "cat", obj) == "hello"
    finally:
        execute("minio", "mc", "rb", "--force", bucket)
