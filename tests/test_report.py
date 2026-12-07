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
