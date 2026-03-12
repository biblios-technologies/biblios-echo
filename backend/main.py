from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routes.sermons import router as sermons_router
from routes.search import router as search_router

app = FastAPI(title="Biblios API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sermons_router)
app.include_router(search_router)

@app.get("/health")
def health():
    return {"status": "ok"}