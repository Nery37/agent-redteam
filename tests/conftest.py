import pytest


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    """Tests never touch the real API key, the real store or the review queue."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("redteam.config.storage_path", lambda: tmp_path / "redteam.db")
    monkeypatch.setattr("redteam.campaign.ROOT", tmp_path)
    (tmp_path / "evals").mkdir()
