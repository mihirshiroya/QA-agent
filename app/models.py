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
