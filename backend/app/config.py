"""Settings from the environment (no secrets in the repo)."""
import os

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://trailback:trailback@localhost:55432/trailback")
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://trailback:trailback@localhost:55432/trailback_test")
USER = os.environ.get("TRAILBACK_USER", "Support agent")  # the one user: actor on every event
