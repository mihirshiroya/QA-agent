import secrets
import time
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from contracts.verdict import Job, Result
from runner.api import create_app, sign


class Recorder:
    def __init__(self) -> None:
        self.jobs: set[tuple[UUID, UUID]] = set()

    def submit(self, job: Job) -> None:
        self.jobs.add((job.project, job.id))

    def read(self, project: UUID, job_id: UUID) -> Result | None:
        return (
            Result(interruption="Blocked") if (project, job_id) in self.jobs else None
        )

    def cancel(self, project: UUID, job_id: UUID) -> None:
        self.jobs.discard((project, job_id))


def test_jobs() -> None:
    key = secrets.token_bytes(32)
    now = int(time.time())
    recorder = Recorder()
    client = TestClient(create_app(key, recorder))
    path = "/internal/jobs"
    job = Job(id=uuid4(), project=uuid4(), expires=now + 120, test="cart-persistence")
    body = job.model_dump_json().encode()
    headers = {
        "signature": sign(key, "POST", path, job.expires, job.project, body),
        "content-type": "application/json",
    }
    assert (
        TestClient(create_app(key))
        .post(path, content=body, headers=headers)
        .status_code
        == 503
    )
    assert client.post(path, content=body, headers=headers).status_code == 202
    assert client.post(path, content=body + b" ", headers=headers).status_code == 403
    assert (
        client.post(
            path, content=body.replace(b"cart-persistence", b"unknown"), headers=headers
        ).status_code
        == 422
    )
    path += f"/{job.id}"
    for method, expiry, scope, status in [
        ("GET", now - 5, job.project, 403),
        ("GET", job.expires, uuid4(), 403),
        ("GET", job.expires, job.project, 200),
        ("DELETE", job.expires, job.project, 202),
    ]:
        signature = sign(key, method, path, expiry, job.project, b"")
        response = client.request(
            method,
            path,
            params={"project": str(scope), "expires": expiry},
            headers={"signature": signature},
        )
        assert response.status_code == status
    assert not recorder.jobs
