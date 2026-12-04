"""Configuration for the legacy FastAPI backend. Echo uses its own local settings."""
import os

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")

COLLECTION_NAME = "sermons"
VECTOR_SIZE = 384
