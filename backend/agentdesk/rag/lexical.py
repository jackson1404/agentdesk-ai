"""Small, dependency-free Okapi BM25 over a bounded active policy corpus."""
from collections import Counter
import math
import re
import unicodedata

from agentdesk.rag.schemas import PolicyChunk

# Basic English stop words; Unicode tokenization preserves other languages.
STOP = frozenset("a an and are as at be been but by can could did do does for from had has have how i if in is it its may my of on or our should so than that the their them then there these they this those to too was we were what when where which who why will with would you your".split())


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
    return [word for word in words if word not in STOP]


def bm25(query: str, chunks: list[PolicyChunk], *, limit: int = 5,
         k1: float = 1.5, b: float = 0.75) -> list[tuple[str, float]]:
    """BM25 scores are query-local rankings, not confidence probabilities."""
    if not chunks or not (terms := sorted(set(tokenize(query)))):
        return []
    counts = [Counter(tokenize(chunk.embedding_text())) for chunk in chunks]
    lengths = [sum(counter.values()) for counter in counts]
    avg = sum(lengths) / len(chunks) or 1
    n = len(chunks)
    idf = {term: math.log(1 + (n - df + 0.5) / (df + 0.5))
           for term in terms
           for df in [sum(term in counter for counter in counts)]}
    scores = []
    for chunk, counter, length in zip(chunks, counts, lengths):
        score = sum(idf[t] * counter[t] * (k1 + 1) /
                    (counter[t] + k1 * (1 - b + b * length / avg))
                    for t in terms if counter[t])
        if score > 0:
            scores.append((chunk.id, score))
    return sorted(scores, key=lambda x: (-x[1], x[0]))[:limit]
