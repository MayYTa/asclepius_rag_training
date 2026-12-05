"""Text normalisation shared by the lexical retrievers."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

import snowballstemmer

# Spanish stopwords from the MVP plus common function words (es + en, accents stripped).
STOPWORDS = frozenset([
    "para", "como", "esta", "este", "esto", "estos", "estas", "sobre", "pero", "porque",
    "cuando", "donde", "quien", "cual", "unos", "unas", "tiene", "tengo", "puedo", "quiero",
    "hacer", "tomar", "comer", "algo", "despues", "antes", "entre", "hacia", "desde",
    "hasta", "muy", "mas", "que", "qué", "los", "las", "del", "con", "por", "una", "uno",
    "sus", "mis", "tus", "les", "nos", "ese", "esa", "eso", "esos", "esas", "cada", "debo",
    "debe", "deben", "puede", "pueden", "hay", "ser", "son", "era", "fue", "han", "sin",
    "solo", "tambien", "cuanto", "cuanta", "cuantos", "cuantas", "the", "and", "for",
    "with", "from", "that", "this", "what", "how", "which", "are", "was", "were", "can",
    "should", "after", "before", "about",
])

_TOKEN = re.compile(r"[a-z0-9]+")
_stemmer = snowballstemmer.stemmer("spanish")


def strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn"
    )


def normalize(text: str) -> str:
    return strip_accents(text.lower())


@lru_cache(maxsize=65536)
def _stem(token: str) -> str:
    return _stemmer.stemWord(token)


def tokenize(text: str, stem: bool = True, min_len: int = 3) -> list[str]:
    """Lowercase, strip accents, drop stopwords/short tokens, optionally stem (Spanish)."""
    tokens = [
        t for t in _TOKEN.findall(normalize(text)) if len(t) >= min_len and t not in STOPWORDS
    ]
    return [_stem(t) for t in tokens] if stem else tokens
