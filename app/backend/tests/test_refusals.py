import re
from pathlib import Path

import cepi_api
import cepi_api.main  # noqa: F401, so that every kind of refusal is there
from cepi_api.refusals import Refusal

_SOURCE = Path(cepi_api.__file__).parent
_TEXTS = _SOURCE.parents[2] / "frontend/src/texts/en.tsx"


def _names(kind: type) -> set[str]:
    return {kind.__name__}.union(*(_names(each) for each in kind.__subclasses__()))


def test_every_refusal_has_a_text_in_the_app():
    """The API sends codes and the app writes the texts. The Croatian ones have the same keys."""
    raised = re.compile(rf'raise (?:{"|".join(_names(Refusal))})\(\s*"([a-z_]+)"')
    codes = {code for file in _SOURCE.glob("*.py") for code in raised.findall(file.read_text())}
    texts = _TEXTS.read_text()
    refusals = texts[texts.index("  refusals: {") : texts.index("  photoProblems: {")]
    assert len(codes) >= 10
    assert codes <= set(re.findall(r"^    (\w+):", refusals, re.MULTILINE))
