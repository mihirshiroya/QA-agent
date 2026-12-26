"""Private runner control plane. A supervisor must attest isolation before use."""

import hmac
import time
from typing import Protocol
from uuid import UUID

from fastapi import FastAPI, Header, HTTPException, Request

from contracts.verdict import Job, Result


class Supervisor(Protocol):
    def submit(self, job: Job) -> None: ...
    def read(self, project: UUID, job_id: UUID) -> Result | None: ...
    def cancel(self, project: UUID, job_id: UUID) -> None: ...


def sign(
    key: bytes, method: str, path: str, expires: int, project: UUID, body: bytes
) -> str:
    prefix = f"v1\n{method}\n{path}\n{expires}\n{project}\n".encode()
    return hmac.digest(key, prefix + body, "sha256").hex()


def create_app(key: bytes, supervisor: Supervisor | None = None) -> FastAPI:
    if len(key) < 32:
        raise ValueError("A dedicated runner signing key is required")
    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    async def authorize(
        request: Request, project: UUID, expires: int, signature: str
    ) -> Supervisor:
        expected = sign(
            key,
            request.method,
            request.url.path,
            expires,
            project,
            await request.body(),
        )
        if not time.time() < expires <= time.time() + 300 or not hmac.compare_digest(
            expected.encode(), signature.encode()
        ):
            raise HTTPException(403)
        if supervisor is None:
            raise HTTPException(503, "Isolated supervisor unavailable")
        return supervisor

    @api.post("/internal/jobs", status_code=202)
    async def submit(request: Request, job: Job, signature: str = Header()) -> UUID:
        service = await authorize(request, job.project, job.expires, signature)
        service.submit(job)
        return job.id

    @api.get("/internal/jobs/{job_id}")
    async def read(
        request: Request,
        job_id: UUID,
        project: UUID,
        expires: int,
        signature: str = Header(),
    ) -> Result | None:
        service = await authorize(request, project, expires, signature)
        return service.read(project, job_id)

    @api.delete("/internal/jobs/{job_id}", status_code=202)
    async def cancel(
        request: Request,
        job_id: UUID,
        project: UUID,
        expires: int,
        signature: str = Header(),
    ) -> None:
        service = await authorize(request, project, expires, signature)
        service.cancel(project, job_id)

    return api
