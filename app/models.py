from django.contrib.auth.models import User
from django.db import models


class Project(models.Model):
    origin = models.URLField()
    fixture_ref = models.SlugField()
    secret_ref = models.SlugField()


class Membership(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    role = models.CharField(
        max_length=10, choices=[(v, v) for v in ("owner", "editor", "viewer")]
    )

    class Meta:
        unique_together = [("project", "user")]


class RequirementRevision(models.Model):
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    text = models.TextField()
    created = models.DateTimeField(auto_now_add=True)


class Criterion(models.Model):
    revision = models.ForeignKey(RequirementRevision, on_delete=models.PROTECT)
    key = models.SlugField()
    expected = models.TextField()
    priority = models.PositiveIntegerField(default=1)

    class Meta:
        unique_together = [("revision", "key")]


class CaseRevision(models.Model):
    criterion = models.ForeignKey(Criterion, on_delete=models.PROTECT)
    assertion_id = models.SlugField()
    plan = models.JSONField()
    script_hash = models.CharField(max_length=64)
    compiler_version = models.CharField(max_length=32)


class Run(models.Model):
    revision = models.ForeignKey(RequirementRevision, on_delete=models.PROTECT)
    snapshot = models.JSONField()
    status = models.CharField(max_length=24)
    created = models.DateTimeField(auto_now_add=True)


class Attempt(models.Model):
    run = models.ForeignKey(Run, on_delete=models.PROTECT)
    case = models.ForeignKey(CaseRevision, on_delete=models.PROTECT)
    status = models.CharField(max_length=24)


class StepResult(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.PROTECT)
    data = models.JSONField()


class Artifact(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE)
    digest = models.CharField(max_length=64)
    object_key = models.TextField()
    expires = models.DateTimeField()


class Baseline(models.Model):
    case = models.ForeignKey(CaseRevision, on_delete=models.PROTECT)
    artifact = models.ForeignKey(Artifact, on_delete=models.PROTECT)


class Issue(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.PROTECT)
    status = models.CharField(max_length=32, default="Open")


class RunEvent(models.Model):
    run = models.ForeignKey(Run, on_delete=models.CASCADE)
    data = models.JSONField()
    created = models.DateTimeField(auto_now_add=True)


class AuditEvent(models.Model):
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    action = models.TextField()
    created = models.DateTimeField(auto_now_add=True)


class Outbox(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE)
    key = models.CharField(max_length=128)
    run = models.OneToOneField(Run, on_delete=models.CASCADE)
    sent = models.BooleanField(default=False)
    lease = models.DateTimeField(null=True)

    class Meta:
        unique_together = [("project", "key")]


class Finding(models.Model):
    issue = models.OneToOneField(Issue, on_delete=models.CASCADE)
    fingerprint = models.CharField(max_length=64, db_index=True)
    owner = models.ForeignKey(User, on_delete=models.PROTECT)
    severity = models.CharField(max_length=16)
    category = models.CharField(max_length=24)
    failures = models.ManyToManyField(Attempt)


class Selection(models.Model):
    project = models.OneToOneField(Project, on_delete=models.CASCADE)
    repository = models.CharField(max_length=256)
    branch = models.CharField(max_length=256)
    sha = models.CharField(max_length=40)
