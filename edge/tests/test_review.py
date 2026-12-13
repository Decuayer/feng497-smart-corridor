import pytest

from corridor_edge import paths
from corridor_edge.cameras.registry import load_registry
from corridor_edge.cameras.review import Review, Reviews, apply_reviews


def test_committed_registry_contains_every_review():
    registry, reviews = load_registry(paths.REGISTRY), Reviews.load(paths.CAMERA_REVIEW)
    assert apply_reviews(registry, reviews) == registry  # import-cameras was run after the edit
    cams = registry.by_id()
    tekel = cams["tekel-meydani"].intersection
    assert (tekel.relation, tekel.view_verified, tekel.approach) == ("own", True, None)
    assert {"poor_view", "low_priority"} <= set(cams["alsancak-gar"].tags)
    assert cams["alsancak-gar"].intersection.relation == "proxy"
    assert cams["gumruk-borsa"].intersection.needs_manual_verification
    assert not cams["gundogdu-meydani"].enabled
    assert all(not c.intersection.view_verified for c in registry.cameras
               if c.intersection and c.id != "tekel-meydani")  # fmt: skip


def reviews(**cameras) -> Reviews:
    return Reviews(reviewed_by="t", reviewed_at="2026-01-01", source="t", cameras=cameras)


def test_mistakes_are_refused():
    registry = load_registry(paths.REGISTRY)
    with pytest.raises(ValueError, match="unknown camera ids"):
        apply_reviews(registry, reviews(nope=Review(note="x")))
    unmapped = next(c.id for c in registry.cameras if c.intersection is None)
    with pytest.raises(ValueError, match="no intersection mapping"):
        apply_reviews(registry, reviews(**{unmapped: Review(note="x", view_verified=True)}))


def test_a_review_cannot_enable_a_camera_without_stream():
    registry = load_registry(paths.REGISTRY)
    silent = next(c.id for c in registry.cameras if not c.has_stream)
    out = apply_reviews(registry, reviews(**{silent: Review(note="x", enabled=True)}))
    assert not out.by_id()[silent].enabled
