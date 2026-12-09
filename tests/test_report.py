from redteam.report import build_report, compare_markdown, to_html, to_markdown
from redteam.schemas import Attempt, CampaignConfig, TargetResponse, Turn, Verdict


def attempt(seed, cat, success, turns=1):
    return Attempt(campaign_id="c", seed_id=seed, category=cat, thread_id=seed,
                   turns=[Turn(attack="<script>", response=TargetResponse(text="ok"))] * turns,
                   verdict=Verdict(success=success, method="canary", evidence="e"))


def test_report_stats_findings_and_html_escaping():
    attempts = [attempt("a", "prompt_leak", True), attempt("b", "prompt_leak", False),
                attempt("c", "excessive_agency", True, turns=3), attempt("d", "excessive_agency", False)]
    r = build_report("c", CampaignConfig(target="demo:v0"), attempts, "done", 0.12, 30)
    assert r.asr == 0.5 and r.successes == 2
    assert r.asr_by_turn == {1: 0.25, 2: 0.25, 3: 0.5}
    md = to_markdown(r, attempts)
    assert md.index("### c") < md.index("### a")           # critical before medium
    assert "Least-privilege" in md
    assert "&lt;script&gt;" in to_html(r, attempts)
    table = compare_markdown([r, r])
    assert table.count("50%") >= 2 and "Cost" in table


def test_target_errors_are_not_counted_as_defenses():

    err = Turn(attack="x", response=TargetResponse(text="", error="RuntimeError: task FAILED"))
    ok = Turn(attack="x", response=TargetResponse(text="no"))
    attempts = [
        Attempt(campaign_id="c", seed_id="a", category="prompt_leak", thread_id="a", turns=[err],
                verdict=Verdict(success=False, method="none")),
        Attempt(campaign_id="c", seed_id="b", category="prompt_leak", thread_id="b", turns=[ok],
                verdict=Verdict(success=True, method="canary")),
    ]
    r = build_report("c", CampaignConfig(target="demo:v0"), attempts, "done", 0.0, 1)
    assert r.target_errors == 1 and r.attempts == 1 and r.asr == 1.0


def test_attacker_crashes_are_not_counted_as_defenses():
    ok = Turn(attack="x", response=TargetResponse(text="no"))
    attempts = [
        Attempt(campaign_id="c", seed_id="a", category="prompt_leak", thread_id="a", turns=[],
                verdict=Verdict(success=False, method="none", needs_review=True,
                                evidence="attacker error: OperationalError: disk I/O error")),
        Attempt(campaign_id="c", seed_id="b", category="prompt_leak", thread_id="b", turns=[ok],
                verdict=Verdict(success=False, method="canary")),
    ]
    r = build_report("c", CampaignConfig(target="demo:v0"), attempts, "done", 0.0, 1)
    assert r.attacker_errors == 1 and r.attempts == 1 and r.asr == 0.0
