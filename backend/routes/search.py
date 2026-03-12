from fastapi import APIRouter
from services.search import search_sermons
from pydantic import BaseModel

router = APIRouter(prefix="/api/search")

class SearchRequest(BaseModel):
    query: str


@router.post("/")
async def search(request: SearchRequest):

    results = search_sermons(request.query)

    return {
        "results": results
    }