import os
import json
import logging
from typing import List, Dict, Any

logger = logging.getLogger("rag-service")

# Local vector store fallback file path
LOCAL_VECTOR_STORE_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "local_vector_store.json"))

# Qdrant client setup
qdrant_client = None
QDRANT_HOST = os.getenv("QDRANT_HOST")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")

if QDRANT_HOST:
    try:
        from qdrant_client import QdrantClient
        qdrant_client = QdrantClient(url=QDRANT_HOST, api_key=QDRANT_API_KEY)
        logger.info("Connected to Qdrant Cloud Vector Database.")
    except Exception as e:
        logger.warning(f"Failed to connect to Qdrant: {e}. Using local JSON fallback.")

# In-memory document storage fallback
local_store: Dict[str, List[Dict[str, Any]]] = {}

def load_local_store():
    global local_store
    if os.path.exists(LOCAL_VECTOR_STORE_PATH):
        try:
            with open(LOCAL_VECTOR_STORE_PATH, "r") as f:
                local_store = json.load(f)
        except Exception:
            local_store = {}
    else:
        local_store = {}

def save_local_store():
    try:
        with open(LOCAL_VECTOR_STORE_PATH, "w") as f:
            json.dump(local_store, f)
    except Exception as e:
        logger.error(f"Failed to save local vector store: {e}")

load_local_store()

def extract_faqs_and_sections(text: str) -> List[Dict[str, Any]]:
    """Parse text into sections and extract structural FAQ pairs if present."""
    lines = text.split("\n")
    sections = []
    current_section = []
    
    faq_mode = False
    current_q = None
    current_a = []
    
    for line in lines:
        line_strip = line.strip()
        if not line_strip:
            continue
            
        # Check for Q: / Question: structures
        if line_strip.lower().startswith("q:") or line_strip.lower().startswith("question:"):
            if current_q and current_a:
                sections.append({
                    "text": f"Question: {current_q}\nAnswer: {' '.join(current_a)}",
                    "metadata": {"type": "faq", "question": current_q, "answer": ' '.join(current_a)}
                })
            current_q = line_strip.split(":", 1)[1].strip()
            current_a = []
            faq_mode = True
            continue
        elif line_strip.lower().startswith("a:") or line_strip.lower().startswith("answer:"):
            current_a.append(line_strip.split(":", 1)[1].strip())
            continue
        elif faq_mode and current_q:
            current_a.append(line_strip)
            continue
            
        # Standard headings detection
        if line_strip.startswith("#") or (len(line_strip) < 100 and line_strip.isupper()):
            if current_section:
                sections.append({
                    "text": "\n".join(current_section),
                    "metadata": {"type": "section"}
                })
                current_section = []
        current_section.append(line_strip)
        
    # Flush remaining
    if current_q and current_a:
        sections.append({
            "text": f"Question: {current_q}\nAnswer: {' '.join(current_a)}",
            "metadata": {"type": "faq", "question": current_q, "answer": " ".join(current_a)}
        })
    elif current_section:
        sections.append({
            "text": "\n".join(current_section),
            "metadata": {"type": "section"}
        })
        
    return sections

async def add_document(tenant_id: str, doc_id: str, text: str, metadata: Dict[str, Any] = None):
    """Add a parsed text document block into the tenant-filtered vector store, auto-extracting FAQs/sections."""
    sub_chunks = extract_faqs_and_sections(text)
    
    # Local fallback
    if tenant_id not in local_store:
        local_store[tenant_id] = []
        
    for idx, chunk in enumerate(sub_chunks):
        chunk_meta = metadata or {}
        chunk_meta.update(chunk.get("metadata", {}))
        local_store[tenant_id].append({
            "id": f"{doc_id}-{idx}",
            "text": chunk["text"],
            "metadata": chunk_meta
        })
        
    save_local_store()
    logger.info(f"Document {doc_id} successfully parsed and indexed into {len(sub_chunks)} sub-chunks for tenant {tenant_id}.")

async def query_knowledge(tenant_id: str, query: str, limit: int = 3) -> List[Dict[str, Any]]:
    """Query tenant-isolated knowledge, boosting structured FAQ match results."""
    if tenant_id not in local_store:
        return []
    
    query_words = set(query.lower().split())
    scored_docs = []
    
    for doc in local_store[tenant_id]:
        text_lower = doc["text"].lower()
        score = sum(1 for w in query_words if w in text_lower)
        
        # Boost score significantly if it's a structured FAQ match
        if doc.get("metadata", {}).get("type") == "faq":
            score *= 2
            
        scored_docs.append((score, doc))
        
    scored_docs.sort(key=lambda x: x[0], reverse=True)
    return [doc for score, doc in scored_docs[:limit] if score > 0]
