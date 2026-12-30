import re
import unicodedata


def normalise(name: str) -> str:
    """Prepares a name for comparison: no accents, no capitals, no punctuation."""
    plain = unicodedata.normalize("NFKD", name)
    letters = "".join(character for character in plain if not unicodedata.combining(character))
    return " ".join(re.findall(r"\w+", letters.casefold()))
