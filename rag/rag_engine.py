import json
from pathlib import Path
import numpy as np
from google import genai

BASE_DIR = Path(__file__).resolve().parent.parent
DOC_PATH = BASE_DIR / "data" / "panduan_pemilahan_sampah.md"
CACHE_PATH = BASE_DIR / "rag" / "embeddings_cache.json"
EMBEDDING_MODEL = "models/gemini-embedding-001"


def load_and_chunk_markdown(doc_path: Path = DOC_PATH) -> list[dict]:
    """Membaca file markdown dan memecahnya per bagian (heading ##)."""
    text = doc_path.read_text(encoding="utf-8")
    sections = text.split("\n## ")
    chunks = []

    for i, section in enumerate(sections):
        cleaned = section.strip()
        if not cleaned:
            continue

        # Ambil baris pertama sebagai judul bagian untuk rujukan sumber
        lines = cleaned.splitlines()
        title = lines[0].lstrip("# ").strip()
        content = cleaned if i == 0 else f"## {cleaned}"

        chunks.append({
            "id": f"chunk_{i}",
            "source": f"{doc_path.name} — {title}",
            "content": content,
        })

    return chunks


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Menghitung kemiripan kosinus antara dua vektor."""
    a = np.array(vec_a, dtype=np.float32)
    b = np.array(vec_b, dtype=np.float32)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


class WasteRAG:
    """Mesin RAG sederhana menggunakan Gemini Embedding dan Cosine Similarity."""

    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)
        self.chunks = self._load_or_build_index()

    def _embed_text(self, text: str) -> list[float]:
        response = self.client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=text,
        )
        return response.embeddings[0].values

    def _load_or_build_index(self) -> list[dict]:
        """Memuat cache embedding jika sudah ada, atau membuat baru dari dokumen."""
        doc_mtime = DOC_PATH.stat().st_mtime

        if CACHE_PATH.exists():
            cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            if cached.get("doc_mtime") == doc_mtime:
                return cached["chunks"]

        chunks = load_and_chunk_markdown(DOC_PATH)
        for chunk in chunks:
            chunk["embedding"] = self._embed_text(chunk["content"])

        CACHE_PATH.write_text(
            json.dumps({"doc_mtime": doc_mtime, "chunks": chunks}, ensure_ascii=False),
            encoding="utf-8",
        )
        return chunks

    def search(self, query: str, top_k: int = 3, min_score: float = 0.45) -> list[dict]:
        """Mencari potongan dokumen paling relevan dengan pertanyaan user."""
        query_vec = self._embed_text(query)
        scored = []

        for chunk in self.chunks:
            score = _cosine_similarity(query_vec, chunk["embedding"])
            if score >= min_score:
                scored.append({
                    "source": chunk["source"],
                    "content": chunk["content"],
                    "score": round(score, 4),
                })

        scored.sort(key=lambda item: item["score"], reverse=True)
        return scored[:top_k]
