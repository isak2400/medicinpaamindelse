from unittest.mock import MagicMock, Mock

import pytest

import app as program


@pytest.fixture
def klient(monkeypatch):
    """Flasks testklient sender forespoergsler uden at starte app.py."""
    monkeypatch.setitem(program.app.config, "TESTING", True)

    # En test maa ikke utilsigtet kontakte den rigtige database.
    monkeypatch.setattr(
        program.psycopg,
        "connect",
        Mock(side_effect=AssertionError("Rigtig database er blokeret i testen")),
    )
    return program.app.test_client()


@pytest.fixture
def falsk_db(klient, monkeypatch):
    """Et kontrolleret databasesvar, som hver test selv udfylder."""
    forbindelse = MagicMock()
    forbindelse.__enter__.return_value = forbindelse
    forbindelse.__exit__.return_value = False
    monkeypatch.setattr(program.psycopg, "connect", Mock(return_value=forbindelse))
    return forbindelse
