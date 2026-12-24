"""Isolate automated backend tests from local .env credentials and live providers by default."""

import os

os.environ.setdefault("UPSTOX_ENV_FILE", ".nonexistent.env")
os.environ.setdefault("DATA_PROVIDER", "synthetic")
os.environ.setdefault("MODEL_PROVIDER", "fake")
os.environ.setdefault("APP_ACCESS_TOKEN", "")
