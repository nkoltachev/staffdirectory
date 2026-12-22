from .settings import *  # noqa: F403

# The production settings always use PostgreSQL. This supports offline tests only.
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
