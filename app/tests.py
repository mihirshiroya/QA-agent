from django.contrib.auth.models import User
from django.test import TestCase

from .models import Membership, Project


class Access(TestCase):
    def setUp(self) -> None:
        self.owner = User.objects.create(username="owner")
        self.client.force_login(self.owner)
        data = {
            "origin": "http://127.0.0.1:18761",
            "fixture_ref": "fixture",
            "secret_ref": "alias",
        }
        self.client.post("/", data)
        self.project = Project.objects.get()
        self.url = f"/projects/{self.project.pk}/"
        self.client.post("/", dict(data, origin="https://example.org"))
        self.assertEqual(Project.objects.count(), 1)

    def test_roles(self) -> None:
        for role in ["editor", "viewer", "outsider"]:
            user = User.objects.create(username=role)
            self.client.force_login(self.owner)
            if role != "outsider":
                self.assertEqual(
                    self.client.post(
                        self.url, {"user": role, "role": role}
                    ).status_code,
                    200,
                )
            self.client.force_login(user)
            self.assertEqual(
                self.client.get(self.url).status_code,
                404 if role == "outsider" else 200,
            )
            self.assertEqual(
                self.client.post(
                    self.url, {"user": "owner", "role": "viewer"}
                ).status_code,
                404 if role == "outsider" else 403,
            )
        self.assertEqual(Membership.objects.get(user=self.owner).role, "owner")
