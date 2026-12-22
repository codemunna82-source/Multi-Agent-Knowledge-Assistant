"""The formula is pure, so it is tested with simulated traffic: organic interest against several kinds of manipulation."""

from datetime import UTC, datetime, timedelta

from app.modules.trending import formula as f

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def t(user, hours_ago, *, effort=False, age=60.0, area="a1"):
    return f.Touch(user_id=user, at=NOW - timedelta(hours=hours_ago), effort=effort, age_days=age, area=area)


def run(touches, **kw):
    return f.score(touches, now=NOW, window_hours=24, **kw)


def organic(n=8):
    areas = ["a1", "a2", "a3", "a4"]
    return [t(f"u{i}", 1 + i * 2, effort=i % 2 == 0, area=areas[i % 4]) for i in range(n)]


def test_organic_interest_qualifies_and_exposes_its_factors():
    r = run(organic())
    assert r.eligible and r.participants == 8 and r.score > 3
    assert set(r.factors) == {"effective_participants", "growth", "recency", "diversity", "evidence", "burst", "cluster"}
    assert r.factors["diversity"] == 1.0 and r.factors["burst"] == 1.0 and r.factors["cluster"] == 1.0


def test_a_hundred_brand_new_accounts_cannot_make_anything_trend():
    bots = [t(f"b{i}", 0.1, effort=True, age=0.0, area="x") for i in range(100)]
    r = run(bots)
    assert r.participants == 100 and r.eligible is False  # counted, but worth nothing
    assert r.factors["effective_participants"] == 0.0 and r.factors["cluster"] == 0.5
    mixed = bots + organic(4)  # four real people plus a crowd of new accounts is still below the bar
    assert run(mixed).eligible is False


def test_aged_accounts_acting_in_one_burst_score_far_below_organic():
    burst = [t(f"s{i}", 0.5, area="one") for i in range(30)]
    r = run(burst)
    assert r.factors["burst"] == f.BURST_FACTOR and r.factors["diversity"] == 0.5
    assert r.score < run(organic()).score
    same_size = run([t(f"s{i}", 0.5, area="one") for i in range(8)])
    assert same_size.score < run(organic(8)).score / 3  # eight clustered likes are worth a third of eight spread-out people


def test_one_person_counts_once_however_many_times_they_act():
    spam = [t("same", h * 0.25, effort=True) for h in range(40)] + organic(4)
    r = run(spam)
    assert r.participants == 5
    assert run(spam).score < run(spam + [t("extra", 2, effort=True, area="a9")]).score


def test_likes_alone_are_worth_half_of_a_comment():
    likes = [t(f"u{i}", 1 + i * 2, area=f"a{i % 3}") for i in range(8)]
    comments = [t(f"u{i}", 1 + i * 2, effort=True, area=f"a{i % 3}") for i in range(8)]
    assert run(likes).factors["effective_participants"] * 2 == run(comments).factors["effective_participants"]


def test_too_few_people_never_appears():
    assert run(organic(4)).eligible is False
    assert run(organic(5)).eligible is True


def test_recency_halves_every_twelve_hours_and_growth_is_capped():
    old = [t(f"u{i}", 12 + i, effort=True, area=f"a{i % 3}") for i in range(8)]
    fresh = [t(f"u{i}", i * 0.1, effort=True, area=f"a{i % 3}") for i in range(8)]
    assert run(fresh).factors["recency"] > 0.99
    assert abs(run(old).factors["recency"] - 0.5) < 0.06
    previous = [t(f"p{i}", 30 + i, effort=True, area="a1") for i in range(40)]
    assert run(organic() + previous).factors["growth"] == f.GROWTH_MIN  # busy last window, quieter now: shrinks, but only so far
    assert run(organic()).factors["growth"] == f.GROWTH_MAX


def test_diversity_ladder_and_evidence_bonus():
    one = [t(f"u{i}", 1 + i, effort=True, area="a") for i in range(8)]
    two = [t(f"u{i}", 1 + i, effort=True, area="ab"[i % 2]) for i in range(8)]
    assert run(one).factors["diversity"] == 0.5 and run(two).factors["diversity"] == 0.75
    assert run(organic(), evidence=True).score > run(organic()).score
    assert run(organic(), evidence=True).factors["evidence"] == f.EVIDENCE_BONUS


def test_events_outside_the_window_are_ignored_and_scores_are_deterministic():
    old = [t(f"u{i}", 100 + i) for i in range(10)]
    assert run(old).participants == 0
    assert run(organic()) == run(list(reversed(organic())))
