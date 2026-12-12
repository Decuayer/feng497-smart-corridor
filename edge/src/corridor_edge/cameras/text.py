"""Turkish text to ASCII. str.lower() is wrong for Turkish: it maps I to i, not to ı."""

import re
import unicodedata

_MAP = str.maketrans("ıİşŞğĞüÜöÖçÇ", "iIsSgGuUoOcC")


def to_ascii(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.translate(_MAP))
    return decomposed.encode("ascii", "ignore").decode()


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", to_ascii(text).lower()).strip("-")
