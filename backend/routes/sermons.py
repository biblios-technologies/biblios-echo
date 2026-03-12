from fastapi import APIRouter, BackgroundTasks, HTTPException

from core.database import supabase
from models.schemas import YouTubeUploadRequest
from services.youtube import get_youtube_info
from services.pipeline import process_youtube_video

router = APIRouter(prefix="/api/sermons", tags=["sermons"])


@router.get("/")
async def get_sermons():
    """
    Return all sermons
    """

    result = (
        supabase.table("sermons")
        .select("*")
        .order("date", desc=True)
        .execute()
    )

    return {"sermons": result.data}


@router.post("/upload-youtube")
async def upload_youtube_sermon(
    request: YouTubeUploadRequest,
    background_tasks: BackgroundTasks
):
    """
    Upload sermon from YouTube URL
    """

    try:

        video_info = get_youtube_info(request.youtube_url)

        sermon_data = {
            "title": request.title or video_info["title"],
            "speaker": request.speaker or video_info["channel"],
            "date": request.date,
            "source_url": request.youtube_url,
            "thumbnail_url": video_info["thumbnail_url"],
            "duration_seconds": video_info["duration_seconds"],
            "status": "processing"
        }

        response = (
            supabase.table("sermons")
            .insert(sermon_data)
            .execute()
        )

        sermon_id = response.data[0]["id"]

        # start processing in background
        background_tasks.add_task(
            process_youtube_video,
            sermon_id,
            request.youtube_url
        )

        return {
            "status": "processing",
            "sermon_id": sermon_id
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{sermon_id}")
async def delete_sermon(sermon_id: str):
    """
    Delete sermon and its chunks
    """

    try:

        # delete chunk metadata
        supabase.table("sermon_chunks")\
            .delete()\
            .eq("sermon_id", sermon_id)\
            .execute()

        # delete sermon
        supabase.table("sermons")\
            .delete()\
            .eq("id", sermon_id)\
            .execute()

        return {"status": "deleted"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))