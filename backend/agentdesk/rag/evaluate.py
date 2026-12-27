"""Labeled policy retrieval benchmark. Offline BM25 by default; opt in to hosted calls."""
import argparse
import json
from pathlib import Path
from statistics import mean

from agentdesk.rag.hybrid import Settings, retrieve
from agentdesk.rag.ingestion import load_chunks
from agentdesk.rag.lexical import bm25
from agentdesk.rag.repository import PolicyRepository

DATA = Path(__file__).resolve().parents[2] / "data" / "policy_eval.json"


def metrics(rows, k=3):
    """Macro metrics for answerable questions; unsupported acceptance measured separately."""
    answerable = [(ranked[:k], set(expected)) for ranked, expected in rows if expected]
    unsupported = [ranked[:k] for ranked, expected in rows if not expected]
    return {
        "recall": round(mean(len(set(r) & e) / len(e) for r, e in answerable), 4) if answerable else None,
        "mrr": round(mean(next((1 / i for i, cid in enumerate(r, 1) if cid in e), 0)
                          for r, e in answerable), 4) if answerable else None,
        "precision": round(mean(len(set(r) & e) / k for r, e in answerable), 4) if answerable else None,
        "unsupported_acceptance_rate": round(mean(bool(r) for r in unsupported), 4) if unsupported else None,
        "answerable": len(answerable), "unsupported": len(unsupported),
    }


def run(live=False, limit=None):
    corpus = load_chunks()
    cases = json.loads(DATA.read_text(encoding="utf-8"))[:limit]
    rows = {"bm25": []}
    if live:
        rows.update({"vector_baseline": [], "rrf": [], "reranked": []})
        repo = PolicyRepository()
        settings = Settings.from_env()
        if settings.strategy != "hybrid" or settings.reranker != "jina" or settings.lexical_fallback:
            raise ValueError("Live benchmark requires hybrid, Jina reranking and no lexical degradation")
        for cat in {case["category"] for case in cases}:
            expected_ids = {c.id for c in corpus if c.category == cat}
            if {c.id for c in repo.active_chunks(cat)} != expected_ids:
                raise ValueError("Active corpus differs from benchmark source; ingest approved policies first")
    for case in cases:
        cat = case["category"]
        chunks = [c for c in corpus if c.category == cat]
        labels = set(case["sections"])
        expected = [c.id for c in chunks if int(c.title.split(".", 1)[0]) in labels]
        if len(expected) != len(labels):
            raise ValueError("Unknown benchmark section")
        q = case["question"]
        rows["bm25"].append(([cid for cid, _ in bm25(q, chunks)], expected))
        if live:
            result = retrieve(q, cat, repo, settings, force_search=True)
            diag = result.diagnostics
            if diag.reason_code not in (None, "no_relevant_evidence"):
                raise RuntimeError(f"Benchmark aborted: {diag.reason_code}")
            candidates = diag.candidates
            vector = sorted((c for c in candidates if c.vector_rank is not None and
                             c.vector_score >= settings.vector_min), key=lambda c: c.vector_rank)
            rows["vector_baseline"].append(([c.chunk_id for c in vector], expected))
            rows["rrf"].append(([c.chunk_id for c in sorted(candidates, key=lambda c: c.rrf_rank)], expected))
            rows["reranked"].append((diag.selected_ids, expected))
    k = settings.top_k if live else 3
    return {"mode": "live" if live else "offline", "k": k, "cases": len(cases),
            "metrics": {name: metrics(records, k) for name, records in rows.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Authorize hosted embedding and reranker calls")
    parser.add_argument("--limit", type=int, help="Limit number of evaluated questions")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    try:
        print(json.dumps(run(args.live, args.limit), indent=2))
    except (ValueError, RuntimeError, OSError) as exc:
        raise SystemExit(f"Evaluation failed: {type(exc).__name__}") from None


if __name__ == "__main__":
    main()
