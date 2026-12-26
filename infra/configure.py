"""Generate local development credentials once, preserving existing settings."""

import secrets
from pathlib import Path

if __name__ == "__main__":
    path = Path(".env")
    if not path.exists():
        with path.open("x") as config:
            path.chmod(0o600)
            for name in ("POSTGRES_PASSWORD", "MINIO_ROOT_PASSWORD"):
                config.write(f"{name}={secrets.token_hex(24)}\n")
