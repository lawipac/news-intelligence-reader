import pytest

from app.meaning import meaningless


@pytest.mark.parametrize(
    "title,excerpt,expected",
    [
        ("1010stubfile3", "", True),
        ("Untitled", "[…]", True),
        ("...", "...", True),
        ("1234samplefile9", "Real text here.", False),
        ("AI", "", False),
        ("1984", "", False),
        ("CVE-2026-3456", "", False),
        ("纽约", "", False),
        ("Title", "[...]", False),
        ("", "有新闻", False),
    ],
)
def test_classification(title, excerpt, expected):
    assert meaningless(title, excerpt) is expected
