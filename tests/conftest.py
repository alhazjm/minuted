"""Offline test setup: a dummy API key, and the example clients in tests/fixtures/clients.

The shipped clients/ dir is a skeleton for the user's own clients; the fictional worked
example (acme: dictionaries, aliases, roster) lives in fixtures so tests never depend on
anything a cloner is expected to replace.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("ASSEMBLYAI_API_KEY", "test-key")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pytest  # noqa: E402
import common  # noqa: E402


@pytest.fixture(autouse=True)
def _example_clients(monkeypatch):
    monkeypatch.setattr(common, "CLIENTS", ROOT / "tests" / "fixtures" / "clients")
