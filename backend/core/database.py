from qdrant_client import QdrantClient
from supabase import create_client
from sentence_transformers import SentenceTransformer

from core.config import *

qdrant = QdrantClient(
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY
)

supabase = create_client(
    SUPABASE_URL,
    SUPABASE_KEY
)

embedding_model = SentenceTransformer("all-MiniLM-L6-v2")