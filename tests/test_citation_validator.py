import pytest

from services.citation_validator import CitationValidator


@pytest.mark.parametrize(
    "text,pages,expected",
    [
        ("According to page 2.", [1, 2, 3], True),
        ("According to page 99.", [1, 2, 3], False),
        ("As stated on Page 3.", [3], True),
        ("See pages 2-4.", [2, 3, 4], True),
        ("See pages 2-4.", [2, 4], False),
        ("The document explains this.", [], True),
        ("According to page 0.", [1], False),
        ("According to page 5.", [], False),
        ("See pages 4-2.", [2, 3, 4], False),
        ("Refer to p. 2.", [2], True),
    ]
)
def test_citation_validation(text, pages, expected):

    validator = CitationValidator()

    result = validator.validate(
        dialogue=[
            {
                "speaker": "Alex",
                "text": text
            }
        ],
        allowed_pages=pages
    )

    assert result["approved"] is expected
