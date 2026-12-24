"""The languages CEPI speaks, and comparing words however they are typed. The app writes its texts
itself (`app/frontend/src/texts/`). See docs/plans/languages.md."""

import unicodedata
from typing import Literal, get_args

from sqlalchemy import ColumnElement, String, func

# The app's for a person (`User.language`), and the one a recipe is written in (`Recipe.language`).
Language = Literal["en", "hr"]
LANGUAGES: tuple[Language, ...] = get_args(Language)
DEFAULT_LANGUAGE: Language = "en"

# Letters that don't come apart into a plain letter and an accent.
_WHOLE_LETTERS = str.maketrans({"đ": "d", "ß": "ss", "ł": "l", "ø": "o", "æ": "ae", "œ": "oe"})


def plain(text: str) -> str:
    """In lower case and without accents, to find "češnjak" for "cesnjak"."""
    apart = unicodedata.normalize("NFKD", text.lower().translate(_WHOLE_LETTERS))
    return "".join(c for c in apart if not unicodedata.combining(c))


# What the database can do of that: the Croatian letters.
_CROATIAN, _PLAIN = "čćđšž", "ccdsz"
_CROATIAN_LETTERS = str.maketrans(_CROATIAN, _PLAIN)


def has_word(column: ColumnElement[str], word: str) -> ColumnElement[bool]:
    """Whether the text has the word, also as a part of another, with or without č, ć, đ, š, ž."""
    written = func.translate(func.lower(column), _CROATIAN, _PLAIN, type_=String)
    return written.contains(word.lower().translate(_CROATIAN_LETTERS), autoescape=True)
