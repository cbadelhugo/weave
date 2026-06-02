"""Smoke test del módulo doctor."""

from weave import doctor


def test_run_all_returns_checks():
    checks = doctor.run_all()
    assert len(checks) > 0
    for c in checks:
        assert c.name
        assert isinstance(c.ok, bool)
