from pathlib import Path
import chromadb
from sentence_transformers import SentenceTransformer

BASE_DIR = Path(__file__).resolve().parent

DOCS_DIR = BASE_DIR / "knowledge_base" / "docs"

DB_DIR = BASE_DIR / "knowledge_base" / "chroma_db"

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
BATCH_SIZE = 32


def split_text(text):
    text = text.strip()

    if not text:
        return []

    chunks = []
    start = 0

    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))

        if end < len(text):
            boundary = text.rfind("\n", start, end)

            if boundary > start + CHUNK_SIZE // 2:
                end = boundary

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        start = max(end - CHUNK_OVERLAP, start + 1)

    return chunks


def load_documents():
    documents = []
    metadatas = []

    for file_path in DOCS_DIR.glob("*.txt"):
        print(f"Reading: {file_path.name}")

        content = file_path.read_text(
            encoding="utf-8",
            errors="ignore"
        )

        chunks = split_text(content)

        for index, chunk in enumerate(chunks):
            documents.append(chunk)

            metadatas.append({
                "source": file_path.name,
                "chunk": index
            })

    return documents, metadatas


def main():
    if not DOCS_DIR.exists():
        print("Knowledge documents folder not found.")
        return

    documents, metadatas = load_documents()

    if not documents:
        print("No university information found.")
        return

    print(f"\nTotal knowledge chunks: {len(documents)}")

    print("\nLoading AI embedding model...")
    model = SentenceTransformer(MODEL_NAME)

    print("Opening ChromaDB...")
    DB_DIR.mkdir(parents=True, exist_ok=True)

    client = chromadb.PersistentClient(path=str(DB_DIR))

    collection_name = "simats_university"

    existing = client.get_collection(collection_name) \
        if collection_name in [
            item.name for item in client.list_collections()
        ] else None

    if existing:
        client.delete_collection(collection_name)

    collection = client.create_collection(
        name=collection_name,
        metadata={"description": "SIMATS University knowledge"}
    )

    print("\nCreating searchable university knowledge...")

    for start in range(0, len(documents), BATCH_SIZE):
        end = start + BATCH_SIZE

        batch_documents = documents[start:end]
        batch_metadata = metadatas[start:end]

        embeddings = model.encode(
            batch_documents,
            normalize_embeddings=True
        ).tolist()

        ids = [
            f"simats_chunk_{i}"
            for i in range(start, min(end, len(documents)))
        ]

        collection.add(
            ids=ids,
            documents=batch_documents,
            metadatas=batch_metadata,
            embeddings=embeddings
        )

        print(f"Processed {min(end, len(documents))}/{len(documents)}")

    print("\nUniversity knowledge database created successfully!")
    print(f"Total searchable chunks: {collection.count()}")
    print(f"Database location: {DB_DIR}")


if __name__ == "__main__":
    main()