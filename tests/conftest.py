"""Test isolation for device values.

`harness build` prefers the process environment for `{{env:...}}` values (2026-11-04: a build run
inside a session that carries the device's real values must bake those, not a hand-copied file).
That makes every fixture-built tree depend on the ambient shell, so the names are cleared for all
tests here; the tests that exercise env precedence set them explicitly with `monkeypatch`.
"""

import pytest

DEVICE_ENV_NAMES = ("WORKSPACE", "WORK_AREA_DEFAULT", "WORK_AREA")


@pytest.fixture(autouse=True)
def _no_ambient_device_values(monkeypatch):
    for name in DEVICE_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
