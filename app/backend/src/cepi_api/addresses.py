"""Recipe addresses: `/recipes/<readable title>-<code>`, e.g. `spaghetti-carbonara-k3v9x2`.

Only the code finds the recipe. The readable part follows the title and may be outdated or wrong.
"""

import re
import secrets
import unicodedata

CODE_LENGTH = 6
# No vowels, so a code never looks like the last word of a title; nothing that reads like another
# character either.
CODE_CHARACTERS = "bcdfghjkmnpqrstvwxz23456789"

MAX_SLUG = 100
# Letters that don't come apart into a plain letter and an accent.
PLAIN_LETTERS = str.maketrans({"đ": "d", "ß": "ss", "ł": "l", "ø": "o", "æ": "ae", "œ": "oe"})


def new_code() -> str:
    return "".join(secrets.choice(CODE_CHARACTERS) for _ in range(CODE_LENGTH))


def slugify(title: str) -> str:
    """'Čobanac & Đuveč' → 'cobanac-duvec'."""
    plain = unicodedata.normalize("NFKD", title.lower().translate(PLAIN_LETTERS))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    plain = re.sub(r"['’]", "", plain)
    slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")
    if len(slug) > MAX_SLUG:
        slug = slug[: MAX_SLUG + 1].rpartition("-")[0] or slug[:MAX_SLUG]
    return slug or "recipe"


def address(title: str, code: str) -> str:
    """The last part of the recipe's address."""
    return f"{slugify(title)}-{code}"


def code_in(recipe_address: str) -> str:
    """The code in an address; for an address without one, something no recipe has."""
    code = recipe_address.rpartition("-")[2].lower()
    return code if code.isascii() and code.isalnum() else ""
