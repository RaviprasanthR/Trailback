"""Settings from the environment, or from backend/.env (git-ignored; no secrets in the repo)."""
import os
from pathlib import Path


def load_env(path: Path) -> None:
    """KEY=VALUE lines; a variable already set in the shell wins."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.strip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip('"\''))


load_env(Path(__file__).resolve().parents[1] / ".env")

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://trailback:trailback@localhost:55432/trailback")
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://trailback:trailback@localhost:55432/trailback_test")
USER = os.environ.get("TRAILBACK_USER", "Support agent")  # the one user: actor on every event

# policy extraction (feature 003): only policy text goes to the LLM
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")  # optional: without it, drafts open empty for manual rows
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")  # pin the cheapest model that passes eval.run_eval
LLM_TIMEOUT_S = 60
# shortcut: hand-entered prices (USD per million input, output tokens); update when the pinned model or its price changes
PRICES_USD_PER_M = {"gpt-4.1-mini": (0.40, 1.60), "gpt-4.1": (2.00, 8.00), "gpt-4o-mini": (0.15, 0.60)}
STORAGE_DIR = os.environ.get("STORAGE_DIR", os.path.join(os.path.dirname(os.path.dirname(__file__)), "storage"))
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
