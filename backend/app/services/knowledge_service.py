import os
import io
import re
import json
import uuid
import logging
import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger("knowledge-engine")

# Define Supported File Extensions & Types
SUPPORTED_EXTENSIONS = {
    ".pdf": "file_pdf",
    ".docx": "file_docx",
    ".txt": "file_txt",
    ".md": "file_md",
    ".csv": "file_csv"
}

# Base Connector Architecture Interface
class BaseKnowledgeConnector:
    async def extract_text(self, source_input: Any) -> Dict[str, Any]:
        raise NotImplementedError

class TextFileConnector(BaseKnowledgeConnector):
    async def extract_text(self, content_bytes: bytes, filename: str) -> Dict[str, Any]:
        ext = os.path.splitext(filename.lower())[1]
        text = ""
        pages = 1

        if ext == ".txt" or ext == ".md" or ext == ".csv":
            try:
                text = content_bytes.decode("utf-[#text]").strip()
            except UnicodeDecodeError:
                text = content_bytes.decode("latin-1", errors="ignore").strip()

        elif ext == ".pdf":
            try:
                import pypdf
                reader = pypdf.PdfReader(io.BytesIO(content_bytes))
                pages = len(reader.pages)
                text_list = []
                for idx, page in enumerate(reader.pages):
                    p_text = page.extract_text() or ""
                    text_list.append(f"--- Page {idx + 1} ---\n{p_text}")
                text = "\n".join(text_list)
            except Exception as e:
                logger.warning(f"pypdf extraction failed for {filename}: {e}. Falling back to raw text decode.")
                text = content_bytes.decode("utf-8", errors="ignore")

        elif ext == ".docx":
            try:
                import docx
                doc = docx.Document(io.BytesIO(content_bytes))
                paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
                text = "\n".join(paragraphs)
                pages = max(1, len(paragraphs) // 15)
            except Exception as e:
                logger.warning(f"python-docx extraction failed for {filename}: {e}. Falling back to xml extraction.")
                text = content_bytes.decode("utf-8", errors="ignore")
                # Strip XML tags if present
                text = re.sub(r'<[^>]+>', ' ', text)

        return {"text": text, "pages": pages}

class WebsiteCrawlConnector(BaseKnowledgeConnector):
    async def extract_text(self, url: str) -> Dict[str, Any]:
        import httpx
        clean_text = ""
        page_title = url
        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=15.0) as client:
                resp = await client.get(url, headers={"User-Agent": "QetaBot/1.0 (+https://qeta.in)"})
                html = resp.text

            # Clean HTML tags, scripts, styles, navs, footers
            html = re.sub(r'<script[^>]*>[\s\S]*?</script>', ' ', html, flags=re.IGNORECASE)
            html = re.sub(r'<style[^>]*>[\s\S]*?</style>', ' ', html, flags=re.IGNORECASE)
            html = re.sub(r'<nav[^>]*>[\s\S]*?</nav>', ' ', html, flags=re.IGNORECASE)
            html = re.sub(r'<footer[^>]*>[\s\S]*?</footer>', ' ', html, flags=re.IGNORECASE)
            html = re.sub(r'<header[^>]*>[\s\S]*?</header>', ' ', html, flags=re.IGNORECASE)

            title_match = re.search(r'<title[^>]*>(.*?)</title>', html, re.IGNORECASE)
            if title_match:
                page_title = title_match.group(1).strip()

            clean_text = re.sub(r'<[^>]+>', ' ', html)
            clean_text = re.sub(r'\s+', ' ', clean_text).strip()

        except Exception as e:
            logger.error(f"Website crawl error for {url}: {e}")
            clean_text = f"Crawl failed for {url}: {str(e)}"

        return {"text": clean_text, "title": page_title, "pages": 1}

# Text Pipeline Cleaning & Cleaning Engine
def clean_and_normalize_text(raw_text: str) -> str:
    """Remove headers/footers, normalize whitespace, and deduplicate repetitive lines."""
    lines = raw_text.split("\n")
    cleaned_lines = []
    seen_lines = set()

    for line in lines:
        stripped = line.strip()
        # Remove repetitive header/footer line patterns
        if not stripped or len(stripped) < 2:
            continue
        # Deduplicate identical short header/footer lines
        if len(stripped) < 40 and stripped.lower() in seen_lines:
            continue
        seen_lines.add(stripped.lower())
        cleaned_lines.append(stripped)

    return "\n".join(cleaned_lines)

# Semantic Chunking & Structural FAQ Extractor
def chunk_text_semantically(cleaned_text: str, max_chunk_words: int = 250) -> List[Dict[str, Any]]:
    """Splits cleaned text into semantic chunks and structural FAQ pairs."""
    chunks = []
    lines = cleaned_text.split("\n")

    current_chunk = []
    current_word_count = 0
    current_q = None
    current_a = []
    faq_mode = False
    page_num = 1

    for line in lines:
        if line.startswith("--- Page "):
            p_match = re.search(r'Page (\d+)', line)
            if p_match:
                page_num = int(p_match.group(1))
            continue

        # Check for structural Q: / Question: patterns
        if line.lower().startswith("q:") or line.lower().startswith("question:"):
            if current_q and current_a:
                q_text = f"Question: {current_q}\nAnswer: {' '.join(current_a)}"
                chunks.append({
                    "content": q_text,
                    "page_number": page_num,
                    "type": "faq",
                    "metadata": {"question": current_q, "answer": " ".join(current_a)}
                })
            current_q = line.split(":", 1)[1].strip()
            current_a = []
            faq_mode = True
            continue
        elif line.lower().startswith("a:") or line.lower().startswith("answer:"):
            current_a.append(line.split(":", 1)[1].strip())
            continue
        elif faq_mode and current_q:
            current_a.append(line)
            continue

        # Standard paragraph chunking
        words = line.split()
        if current_word_count + len(words) > max_chunk_words:
            if current_chunk:
                chunks.append({
                    "content": " ".join(current_chunk),
                    "page_number": page_num,
                    "type": "paragraph",
                    "metadata": {}
                })
                current_chunk = []
                current_word_count = 0

        current_chunk.append(line)
        current_word_count += len(words)

    # Flush remaining FAQ or paragraph
    if current_q and current_a:
        q_text = f"Question: {current_q}\nAnswer: {' '.join(current_a)}"
        chunks.append({
            "content": q_text,
            "page_number": page_num,
            "type": "faq",
            "metadata": {"question": current_q, "answer": " ".join(current_a)}
        })
    elif current_chunk:
        chunks.append({
            "content": " ".join(current_chunk),
            "page_number": page_num,
            "type": "paragraph",
            "metadata": {}
        })

    return chunks

# Vector Store Abstraction Adapter
class VectorStoreAdapter:
    """Abstraction layer decoupling application logic from vector databases."""
    def __init__(self):
        self.store_file = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "enterprise_knowledge_store.json"))
        self.memory_store: Dict[str, List[Dict[str, Any]]] = {}
        self._load()

    def _load(self):
        if os.path.exists(self.store_file):
            try:
                with open(self.store_file, "r") as f:
                    self.memory_store = json.load(f)
            except Exception:
                self.memory_store = {}

    def _save(self):
        try:
            with open(self.store_file, "w") as f:
                json.dump(self.memory_store, f)
        except Exception as e:
            logger.error(f"Failed to persist vector store: {e}")

    def _make_key(self, org_id: str, agent_id: str) -> str:
        return f"{org_id}:{agent_id}"

    async def upsert_chunks(self, org_id: str, agent_id: str, doc_id: str, chunks: List[Dict[str, Any]]):
        key = self._make_key(org_id, agent_id)
        if key not in self.memory_store:
            self.memory_store[key] = []

        # Remove existing chunks for doc_id (auto reindex)
        self.memory_store[key] = [c for c in self.memory_store[key] if c.get("document_id") != doc_id]

        for idx, chunk in enumerate(chunks):
            self.memory_store[key].append({
                "chunk_id": f"{doc_id}-{idx}",
                "document_id": doc_id,
                "content": chunk["content"],
                "page_number": chunk.get("page_number", 1),
                "type": chunk.get("type", "paragraph"),
                "metadata": chunk.get("metadata", {}),
                "indexed_at": datetime.utcnow().isoformat()
            })
        self._save()

    async def delete_document_chunks(self, org_id: str, agent_id: str, doc_id: str):
        key = self._make_key(org_id, agent_id)
        if key in self.memory_store:
            self.memory_store[key] = [c for c in self.memory_store[key] if c.get("document_id") != doc_id]
            self._save()

    async def search(self, org_id: str, agent_id: str, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        key = self._make_key(org_id, agent_id)
        if key not in self.memory_store:
            return []

        query_tokens = set(re.findall(r'\w+', query.lower()))
        if not query_tokens:
            return []

        results = []
        for chunk in self.memory_store[key]:
            content_tokens = set(re.findall(r'\w+', chunk["content"].lower()))
            intersection = query_tokens.intersection(content_tokens)
            score = len(intersection) / max(1, len(query_tokens))

            # Boost FAQ matches
            if chunk.get("type") == "faq":
                score *= 1.5

            if score > 0.1:
                results.append((score, chunk))

        results.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "content": item[1]["content"],
                "score": round(item[0], 2),
                "document_id": item[1]["document_id"],
                "page_number": item[1]["page_number"],
                "type": item[1]["type"],
                "metadata": item[1].get("metadata", {})
            }
            for item in results[:top_k]
        ]

vector_store = VectorStoreAdapter()
