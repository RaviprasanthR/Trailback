"""Settings from the environment, or from backend/.env (git-ignored; no secrets in the repo)."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")  # a variable set in the shell wins

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://trailback:trailback@localhost:55432/trailback")
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://trailback:trailback@localhost:55432/trailback_test")
# the one user: HTTP Basic login for every /api route, and the actor on every event
USER = os.environ.get("TRAILBACK_USER")
PASSWORD = os.environ.get("TRAILBACK_PASSWORD")

# policy extraction (feature 003): only policy text goes to the LLM
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")  # optional: without it, drafts open empty for manual rows
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-6-luna")  # chosen by eval.run_eval: docs/decisions/llm-model-choice.md
LLM_TIMEOUT_S = 60
STORAGE_DIR = os.environ.get("STORAGE_DIR", os.path.join(os.path.dirname(os.path.dirname(__file__)), "storage"))
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
