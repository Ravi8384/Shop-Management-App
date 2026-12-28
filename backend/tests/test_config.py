import pytest

from app.core.config import Settings


@pytest.mark.parametrize("raw, expected", [
    ("postgresql://u:p@host.example.com/db", "postgresql+psycopg://u:p@host.example.com/db"),
    ("postgres://u:p@host.example.com/db", "postgresql+psycopg://u:p@host.example.com/db"),
    ("postgresql+psycopg://u:p@localhost:5432/db", "postgresql+psycopg://u:p@localhost:5432/db"),
])
def test_database_url_uses_psycopg3_driver(raw, expected):
    assert Settings(database_url=raw).database_url == expected
