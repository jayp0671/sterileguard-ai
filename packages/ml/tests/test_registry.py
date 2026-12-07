def test_current_limitations_replaces_superseded_text() -> None:
    from sg_ml.registry import LIMITATIONS, STALE_LIMITATIONS, current_limitations

    old = next(iter(STALE_LIMITATIONS))
    shown = current_limitations([old, "Other limit."])
    assert shown == [STALE_LIMITATIONS[old], "Other limit."]
    assert "late November" not in " ".join(current_limitations(LIMITATIONS))
