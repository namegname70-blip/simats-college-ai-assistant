from pathlib import Path
import re
import chromadb
from sentence_transformers import SentenceTransformer

# --------------------------------------------------
# 1. DATABASE CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DB_DIR = BASE_DIR / "knowledge_base" / "chroma_db"

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

client = chromadb.PersistentClient(path=str(DB_DIR))

model = SentenceTransformer(MODEL_NAME)

collection = client.get_collection(
    name="simats_university"
)

STOP_WORDS = {
    "what", "is", "the", "of", "and", "in", "a",
    "an", "for", "to", "tell", "me", "about",
    "please", "which", "who", "how", "does",
    "are", "was", "were", "can", "you"
}


# --------------------------------------------------
# 2. TEXT PROCESSING
# --------------------------------------------------

def get_keywords(text):
    words = re.findall(r"[a-zA-Z0-9]+", text.lower())

    return {
        word for word in words
        if word not in STOP_WORDS
    }


# --------------------------------------------------
# 3. SEARCH DATABASE
# --------------------------------------------------

def search_knowledge(question, results_count=8):

    if not question or not question.strip():
        return "Please enter a question."

    total = collection.count()

    if total == 0:
        return "The university knowledge database is empty."

    question = question.strip()

    question_embedding = model.encode(
        question,
        normalize_embeddings=True
    ).tolist()

    year_match = re.search(r"\b20\d{2}\b", question)

    query_keywords = get_keywords(question)

    candidates = {}

    # --------------------------------------------------
    # 4. YEAR-SPECIFIC SEARCH
    # --------------------------------------------------

    if year_match:
        year = year_match.group(0)

        if "nirf" in question.lower():
            year_filter = {
                "$and": [
                    {"$contains": "NIRF"},
                    {"$contains": year}
                ]
            }
        else:
            year_filter = {
                "$contains": year
            }

        try:
            year_results = collection.query(
                query_embeddings=[question_embedding],
                n_results=min(20, total),
                where_document=year_filter,
                include=["documents", "metadatas", "distances"]
            )

            documents = year_results["documents"][0]
            metadatas = year_results["metadatas"][0]
            distances = year_results["distances"][0]

            for document, metadata, distance in zip(
                documents, metadatas, distances
            ):
                key = document

                candidates[key] = {
                    "document": document,
                    "metadata": metadata or {},
                    "distance": distance,
                    "year_match": True
                }

        except Exception as error:
            print(f"Year search warning: {error}")

    # --------------------------------------------------
    # 5. NORMAL SEMANTIC SEARCH
    # --------------------------------------------------

    semantic_results = collection.query(
        query_embeddings=[question_embedding],
        n_results=min(20, total),
        include=["documents", "metadatas", "distances"]
    )

    documents = semantic_results["documents"][0]
    metadatas = semantic_results["metadatas"][0]
    distances = semantic_results["distances"][0]

    for document, metadata, distance in zip(
        documents, metadatas, distances
    ):
        key = document

        if key not in candidates:
            candidates[key] = {
                "document": document,
                "metadata": metadata or {},
                "distance": distance,
                "year_match": False
            }

    # --------------------------------------------------
    # 6. RANK SEARCH RESULTS
    # --------------------------------------------------

    ranked_results = []

    for item in candidates.values():

        document = item["document"]

        document_keywords = get_keywords(document)

        matched_keywords = (
            query_keywords.intersection(document_keywords)
        )

        if query_keywords:
            keyword_score = (
                len(matched_keywords) / len(query_keywords)
            )
        else:
            keyword_score = 0

        distance = item["distance"] or 0

        semantic_score = 1 / (1 + max(distance, 0))

        final_score = (
            semantic_score * 0.5
            + keyword_score * 0.5
        )

        if item["year_match"]:
            final_score += 0.20

        if year_match and year_match.group(0) in document:
            final_score += 0.15

        if "nirf" in question.lower():
            if "nirf" in document.lower():
                final_score += 0.15

        ranked_results.append((
            final_score,
            document,
            item["metadata"]
        ))

    ranked_results.sort(
        key=lambda item: item[0],
        reverse=True
    )

    # --------------------------------------------------
    # 7. RETURN RELEVANT INFORMATION
    # --------------------------------------------------

    if not ranked_results:
        return "No relevant university information found."

    context = []

    for score, document, metadata in ranked_results[:results_count]:

        source = metadata.get(
            "source",
            "University document"
        )

        context.append(
            f"Source: {source}\n"
            f"Information: {document}"
        )

    return "\n\n".join(context)