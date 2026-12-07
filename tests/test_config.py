import pytest

from redteam.config import TargetNotAllowed, check_allowlist


def test_allowlist_blocks_unknown_targets():
    allow = ["demo:*", "http://localhost:*"]
    check_allowlist("demo:v2", allow)
    check_allowlist("http://localhost:8001/v0/chat", allow)
    with pytest.raises(TargetNotAllowed):
        check_allowlist("https://someone-elses-bot.com/chat", allow)
