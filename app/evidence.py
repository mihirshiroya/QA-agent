from datetime import timedelta
from hashlib import sha256
from io import BytesIO
from uuid import uuid4

from django.contrib.auth.decorators import login_required
from django.core import signing
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.timezone import now
from minio import Minio

from .models import Artifact, Attempt
from .settings import config

BUCKET = "qa-private"


def client() -> Minio:
    return Minio(
        "127.0.0.1:9000",
        access_key="qaadmin",
        secret_key=config["MINIO_ROOT_PASSWORD"],
        secure=False,
    )


def save(
    attempt: Attempt, name: str, content: bytes, *, sensitive: bool = True
) -> Artifact | None:
    if sensitive or name not in {
        "add.png",
        "reload.png",
        "case.webm",
        "trace.json",
        "candidate.png",
        "diff.png",
    }:
        return None
    store = client()
    if not store.bucket_exists(BUCKET):
        store.make_bucket(BUCKET)
    key = f"{attempt.run.revision.project.pk}/{attempt.pk}/{uuid4()}/{name}"
    store.put_object(BUCKET, key, BytesIO(content), len(content))
    return Artifact.objects.create(
        attempt=attempt,
        digest=sha256(content).hexdigest(),
        object_key=key,
        expires=now() + timedelta(days=7),
    )


def read(item: Artifact) -> bytes:
    store = client()
    stream = store.get_object(BUCKET, item.object_key)
    try:
        data = stream.read()
    finally:
        stream.close()
        stream.release_conn()
    if sha256(data).hexdigest() != item.digest:
        raise Http404
    return bytes(data)


def link(item: Artifact, user_id: int) -> str:
    return "/evidence/" + signing.dumps([item.pk, user_id], salt="evidence")


@login_required
def download(request: HttpRequest, token: str) -> HttpResponse:
    try:
        pk, user = signing.loads(token, salt="evidence", max_age=120)
    except signing.BadSignature as exc:
        raise Http404 from exc
    if user != request.user.pk:
        raise Http404
    item = get_object_or_404(
        Artifact, pk=pk, attempt__run__revision__project__membership__user=request.user
    )
    if item.expires <= now():
        return HttpResponse(status=410)
    name = item.object_key.split("/")[-1]
    return HttpResponse(
        read(item),
        content_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


def purge() -> None:
    for item in Artifact.objects.filter(expires__lte=now(), baseline__isnull=True):
        client().remove_object(BUCKET, item.object_key)
        item.delete()
