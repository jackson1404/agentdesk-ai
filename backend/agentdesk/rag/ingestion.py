"""Explicit CLI for preparing and atomically publishing the approved demo corpus."""
import hashlib
from pathlib import Path

from dotenv import load_dotenv

from agentdesk.rag.embeddings import Embedder, JinaEmbedder, MODEL
from agentdesk.rag.repository import PolicyRepository
from agentdesk.rag.schemas import PolicyChunk
from agentdesk.tools.synthetic import DATA_DIR

POLICY_DIR = DATA_DIR / "policies"
DOCUMENTS = {
    "shipment-policy.md": ("SHP-001", "shipment"),
    "return-refund-policy.md": ("RET-001", "return"),
    "order-management-policy.md": ("ORD-001", "order"),
    "product-support-policy.md": ("PRD-001", "product"),
}


def load_chunks(directory: Path = POLICY_DIR) -> list[PolicyChunk]:
    chunks = []
    for filename, (policy_id, category) in DOCUMENTS.items():
        lines = (directory / filename).read_text(encoding="utf-8").splitlines()
        if not lines or not lines[0].startswith("# "):
            raise ValueError(f"Missing policy title: {filename}")
        sections = []
        metadata = {}
        title = None
        body = []
        for line in lines[1:]:
            if line.startswith("## "):
                if title is not None:
                    sections.append((title, "\n".join(body).strip()))
                title, body = line[3:].strip(), []
            elif title is None:
                if ":" in line:
                    key, value = line.split(":", 1)
                    metadata[key.strip()] = value.strip()
            else:
                body.append(line)
        if title is not None:
            sections.append((title, "\n".join(body).strip()))
        if (metadata.get("Policy ID") != policy_id or metadata.get("Category") != category
                or metadata.get("Status") != "approved for synthetic demo" or not sections
                or len({title for title, _ in sections}) != len(sections)):
            raise ValueError(f"Invalid or unapproved policy: {filename}")
        for title, content in sections:
            version = metadata.get("Version", "")
            digest = hashlib.sha256(
                f"{policy_id}|{version}|{title}|{content}|{MODEL}".encode()
            ).hexdigest()[:24]
            chunks.append(PolicyChunk(
                id=f"{policy_id}-{digest}", policy_id=policy_id, version=version,
                category=category, title=title, content=content, filename=filename,
            ))
    return chunks


def ingest(repository: PolicyRepository, embedder: Embedder, directory: Path = POLICY_DIR) -> int:
    chunks = load_chunks(directory)
    vectors = []
    for offset in range(0, len(chunks), 32):
        batch = chunks[offset:offset + 32]
        result = embedder.embed([chunk.embedding_text() for chunk in batch], "retrieval.passage")
        if len(result) != len(batch):
            raise ValueError("Incomplete corpus embedding")
        vectors.extend(result)
    repository.replace_corpus(chunks, vectors)
    return len(chunks)


def main() -> None:
    load_dotenv()
    try:
        count = ingest(PolicyRepository(), JinaEmbedder(timeout=30.0))
    except Exception as exc:
        raise SystemExit(f"Policy ingestion failed ({type(exc).__name__}); check configuration and provider availability.") from None
    print(f"Indexed {count} approved policy chunks using {MODEL}.")


if __name__ == "__main__":
    main()
