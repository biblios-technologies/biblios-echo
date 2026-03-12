import uuid
import os
from pathlib import Path

from qdrant_client.models import PointStruct, Distance, VectorParams

from core.database import qdrant, supabase, embedding_model
from core.config import COLLECTION_NAME

from services.youtube import download_youtube_audio
from services.transcription import convert_to_wav, transcribe_audio
from services.chunking import chunk_transcript_with_timestamps

TEMP_AUDIO_DIR = Path("temp_audio")
TEMP_AUDIO_DIR.mkdir(exist_ok=True)

def ensure_collection():
    collections = qdrant.get_collections().collections
    names = [c.name for c in collections]

    if COLLECTION_NAME not in names:
        print("Creating Qdrant collection...")

        qdrant.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=384,   # embedding dimension
                distance=Distance.COSINE
            ),
        )

async def process_youtube_video(sermon_id: str, youtube_url: str):

    audio_file = None

    try:

        print("Processing video:", youtube_url)

        # update status
        supabase.table("sermons")\
            .update({"status": "processing"})\
            .eq("id", sermon_id)\
            .execute()

        # download audio
        base_path = str(TEMP_AUDIO_DIR / str(uuid.uuid4()))
        audio_file = download_youtube_audio(youtube_url, base_path)

        wav_path = str(Path(audio_file).with_suffix(".wav"))

        # convert audio
        convert_to_wav(audio_file, wav_path)

        # transcribe
        transcript_data = transcribe_audio(wav_path)

        segments = transcript_data["transcription"]

        normalized_segments = [
            {
                "start": int(s["offsets"]["from"] / 1000),
                "end": int(s["offsets"]["to"] / 1000),
                "text": s["text"]
            }
            for s in segments
        ]

        full_text = " ".join(s["text"] for s in normalized_segments)

        # save transcript
        supabase.table("sermons")\
            .update({"transcript_text": full_text})\
            .eq("id", sermon_id)\
            .execute()

        # chunk transcript
        chunks = chunk_transcript_with_timestamps(normalized_segments)

        chunk_texts = [c["text"] for c in chunks]

        # embed chunks
        embeddings = embedding_model.encode(chunk_texts)

        qdrant_points = []
        supabase_chunks = []
        ensure_collection()

        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):

            qdrant_id = str(uuid.uuid4())

            qdrant_points.append(
                PointStruct(
                    id=qdrant_id,
                    vector=embedding.tolist(),
                    payload={
                        "sermon_id": sermon_id,
                        "chunk_index": i,
                        "start_time": chunk["start_time"],
                        "text": chunk["text"]
                    }
                )
            )

            supabase_chunks.append({
                "sermon_id": sermon_id,
                "chunk_text": chunk["text"],
                "chunk_index": i,
                "start_time_seconds": chunk["start_time"],
                "end_time_seconds": chunk["end_time"],
                "qdrant_id": qdrant_id
            })

        # store vectors
        qdrant.upsert(
            collection_name=COLLECTION_NAME,
            points=qdrant_points
        )

        # store metadata
        supabase.table("sermon_chunks")\
            .insert(supabase_chunks)\
            .execute()

        # update status
        supabase.table("sermons")\
            .update({"status": "ready"})\
            .eq("id", sermon_id)\
            .execute()

        print("Processing complete")

    except Exception as e:

        print("Processing failed:", str(e))

        supabase.table("sermons")\
            .update({
                "status": "failed",
                "transcript_text": f"Error: {str(e)}"
            })\
            .eq("id", sermon_id)\
            .execute()

    finally:

        if audio_file and os.path.exists(audio_file):
            os.remove(audio_file)