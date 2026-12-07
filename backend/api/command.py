from fastapi import APIRouter, BackgroundTasks

from backend.models import ChatRequest
from backend.services.deploy import open_mark_42
from backend.services.handle import handle_command

router = APIRouter()

@router.post("/command")
def command(req: ChatRequest, background_tasks: BackgroundTasks):

    result = handle_command(req.message)

    if result:
        if req.message.strip().lower() == "deploy mark 42":
            background_tasks.add_task(open_mark_42)
        return {
            "handled": True,
            "response": result
        }

    return {
        "handled": False
    }