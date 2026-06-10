"""
RAG (Retrieval-Augmented Generation) pipeline.

Uses ChromaDB as the vector store and HuggingFace sentence-transformers
for embeddings (no API key required — runs fully locally).
"""

import os
from pathlib import Path
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import DirectoryLoader, TextLoader

# Paths relative to this file
BASE_DIR = Path(__file__).parent
CHROMA_PATH = str(BASE_DIR / "chroma_db")
KNOWLEDGE_BASE_PATH = str(BASE_DIR / "knowledge_base")

# Module-level singletons (initialized once, reused across requests)
_embeddings: HuggingFaceEmbeddings | None = None
_vector_store: Chroma | None = None


def get_embeddings() -> HuggingFaceEmbeddings:
    """Return cached HuggingFace embeddings (all-MiniLM-L6-v2).

    This model is fast, lightweight (~80MB), runs on CPU,
    and produces strong semantic similarity results.
    """
    global _embeddings
    if _embeddings is None:
        print("Loading embedding model (all-MiniLM-L6-v2)...")
        _embeddings = HuggingFaceEmbeddings(
            model_name="all-MiniLM-L6-v2",
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
        print("Embedding model loaded.")
    return _embeddings


def ingest_documents() -> Chroma:
    """Load knowledge base documents into ChromaDB.

    Called automatically on first startup when no DB exists,
    or manually via:  python -c "from rag import ingest_documents; ingest_documents()"
    """
    embeddings = get_embeddings()

    print(f"Loading documents from {KNOWLEDGE_BASE_PATH} ...")
    loader = DirectoryLoader(
        KNOWLEDGE_BASE_PATH,
        glob="**/*.md",
        loader_cls=TextLoader,
        loader_kwargs={"encoding": "utf-8"},
    )
    documents = loader.load()

    if not documents:
        raise FileNotFoundError(
            f"No .md documents found in {KNOWLEDGE_BASE_PATH}. "
            "Add Markdown files to the knowledge_base/ directory and re-run."
        )

    print(f"Loaded {len(documents)} document(s). Splitting into chunks...")

    # Split on natural Markdown boundaries first, then fall back to paragraph/sentence
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        separators=["\n## ", "\n### ", "\n\n", "\n", " ", ""],
    )
    chunks = splitter.split_documents(documents)
    print(f"Created {len(chunks)} chunks. Ingesting into ChromaDB at {CHROMA_PATH} ...")

    db = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=CHROMA_PATH,
    )
    print(f"Ingestion complete — {len(chunks)} chunks stored.")
    return db


def get_retriever():
    """Return a LangChain retriever backed by ChromaDB.

    Auto-ingests the knowledge base if the DB doesn't exist yet.
    Uses similarity search returning the top-4 most relevant chunks.
    """
    global _vector_store

    embeddings = get_embeddings()

    db_exists = os.path.exists(CHROMA_PATH) and any(
        Path(CHROMA_PATH).iterdir()
    )

    if not db_exists:
        print("ChromaDB not found — running initial knowledge base ingestion...")
        _vector_store = ingest_documents()
    elif _vector_store is None:
        _vector_store = Chroma(
            persist_directory=CHROMA_PATH,
            embedding_function=embeddings,
        )

    return _vector_store.as_retriever(
        search_type="similarity",
        search_kwargs={"k": 4},
    )
