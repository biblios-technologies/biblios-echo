from core.database import supabase
from core.database import qdrant, embedding_model
from core.config import COLLECTION_NAME

def search_sermons(query: str):
    query_vector = embedding_model.encode(query).tolist()
    
    results = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=5
    )

    ids = [r.id for r in results.points]

    chunks = (
        supabase.table("sermon_chunks")
        .select("""
            qdrant_id,
            chunk_text,
            start_time_seconds,
            sermon_id,
            sermons (
                title,
                speaker,
                source_url
            )
        """)
        .in_("qdrant_id", ids)
        .execute()
    )

    chunk_map = {c["qdrant_id"]: c for c in chunks.data}

    formatted = []

    for r in results.points:
        chunk = chunk_map.get(r.id)

        if not chunk:
            continue

        formatted.append({
            "text": chunk["chunk_text"],
            "title": chunk["sermons"]["title"],
            "speaker": chunk["sermons"]["speaker"],
            "source_url": chunk["sermons"]["source_url"],
            "start_time_seconds": chunk["start_time_seconds"],
            "score": r.score
        })
    print("Qdrant results:", results.points)
    print("Supabase chunks:", chunks.data)

    return {"results": formatted}