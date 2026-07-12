"""Placeholder test proving the backend toolchain (uv + pytest) is wired.

Replaced by real ingestion/API tests in Phase 1 onward.
"""

import app


def test_app_package_importable() -> None:
    assert app.__doc__ is not None
