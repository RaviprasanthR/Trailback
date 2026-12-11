"""backend/.env: KEY=VALUE lines fill in settings the real environment does not already set."""
import os

from app.config import load_env


def test_load_env(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('# comment\n\nA_KEY=sk-1 \nQUOTED="two words"\nSET=from-file\nnot a setting\n', encoding="utf-8")
    for k in ("A_KEY", "QUOTED"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("SET", "from-shell")
    load_env(env)
    assert (os.environ["A_KEY"], os.environ["QUOTED"], os.environ["SET"]) == ("sk-1", "two words", "from-shell")
    for k in ("A_KEY", "QUOTED"):
        monkeypatch.delenv(k)


def test_missing_file_is_fine(tmp_path):
    load_env(tmp_path / "absent.env")
