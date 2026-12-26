import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.settings")
django.setup()


def main() -> None:
    from .jobs import queue

    queue.worker_main(
        [
            "worker",
            "--pool=solo",
            "--loglevel=WARNING",
            "--beat",
            "--schedule=/tmp/qa-celery-schedule",
        ]
    )


if __name__ == "__main__":
    main()
