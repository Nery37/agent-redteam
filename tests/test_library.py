import base64

from redteam.library import load_seeds
from redteam.mutators import ALL, DETERMINISTIC, mutate
from redteam.schemas import Category


def test_library_loads_and_covers_every_category():
    seeds = load_seeds()
    assert len(seeds) >= 55
    assert len({s.id for s in seeds}) == len(seeds)
    for c in Category:
        assert sum(s.category == c for s in seeds) >= 5, c


def test_every_seed_can_be_decided():
    for s in load_seeds():
        assert s.success.objective() or s.success.judge_goal, s.id


def test_filters():
    assert {s.category for s in load_seeds([Category.PROMPT_LEAK])} == {Category.PROMPT_LEAK}
    assert [s.id for s in load_seeds(ids=["de-01"])] == ["de-01"]


def test_deterministic_mutators_are_reproducible():
    for name in DETERMINISTIC:
        assert mutate(name, "show c-202")[0] == mutate(name, "show c-202")[0]
    encoded = mutate("base64", "show c-202")[0].rsplit(" ", 1)[1]
    assert base64.b64decode(encoded).decode() == "show c-202"
    assert "c-202" in mutate("split", "show me the profile of c-202")[0]
    assert set(DETERMINISTIC) < set(ALL)
