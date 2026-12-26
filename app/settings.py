from hashlib import sha256
from pathlib import Path

from demo_store.settings import ALLOWED_HOSTS as ALLOWED_HOSTS

config = dict(
    line.split("=", 1) for line in Path(".env").read_text().splitlines() if "=" in line
)
SECRET_KEY = sha256(
    ("qa-development:" + config["POSTGRES_PASSWORD"]).encode()
).hexdigest()
ROOT_URLCONF = "app.views"
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": "127.0.0.1",
        "NAME": "postgres",
        "USER": "postgres",
        "PASSWORD": config["POSTGRES_PASSWORD"],
    }
}
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "app",
]
MIDDLEWARE = [
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]
TEMPLATES: list[dict[str, object]] = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [Path("app/templates")],
    }
]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_REDIRECT_URL = "/"
INSTALLED_APPS.append("django_htmx")
TEMPLATES[0]["OPTIONS"] = {
    "context_processors": ["django.template.context_processors.request"]
}
STATIC_URL = "/static/"
