"""Rebuilds the RAG knowledge base index from the git-tracked docs in
`knowledge_base/*.md`. Run this after adding/editing a doc, or after a fresh
checkout, before the agent's `search_knowledge` tool has anything to retrieve.

Usage: python scripts/ingest_knowledge.py
"""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to a codepage that can't print Vietnamese

from langchain_chroma import Chroma  # noqa: E402
from langchain_core.documents import Document  # noqa: E402

from src.config import get_settings  # noqa: E402
from src.services.knowledge_base import COLLECTION_NAME, _embeddings, embedding_api_key_configured  # noqa: E402


def _load_docs(knowledge_dir: Path) -> list[Document]:
    docs = []
    for path in sorted(knowledge_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        first_line = text.splitlines()[0] if text else path.stem
        title = first_line.lstrip("#").strip() or path.stem
        docs.append(Document(page_content=text, metadata={"title": title, "source": path.name}))
    return docs


def main() -> None:
    settings = get_settings()
    knowledge_dir = Path(settings.knowledge_base_dir)
    persist_dir = Path(settings.chroma_persist_dir)

    if not embedding_api_key_configured():
        print("GOOGLE_API_KEY chưa được cấu hình trong .env — không thể tạo embeddings. Dừng.")
        raise SystemExit(1)

    docs = _load_docs(knowledge_dir)
    if not docs:
        print(f"Không tìm thấy tài liệu .md nào trong {knowledge_dir}. Dừng.")
        raise SystemExit(1)

    if persist_dir.exists():
        shutil.rmtree(persist_dir)
    persist_dir.mkdir(parents=True, exist_ok=True)

    Chroma.from_documents(
        docs,
        embedding=_embeddings(),
        collection_name=COLLECTION_NAME,
        persist_directory=str(persist_dir),
    )

    print(f"Đã nạp {len(docs)} tài liệu vào knowledge base tại {persist_dir}:")
    for d in docs:
        print(f"  - {d.metadata['title']} ({d.metadata['source']})")


if __name__ == "__main__":
    main()
