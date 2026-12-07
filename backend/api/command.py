from fastapi import APIRouter

from backend.models import ChatRequest
from backend.services.deploy import MARK_42_URL
from backend.services.handle import handle_command

router = APIRouter()

@router.post("/command")
def command(req: ChatRequest):

    result = handle_command(req.message)

    if result:
        response = {
            "handled": True,
            "response": result
        }
        if req.message.strip().lower() == "deploy mark 42":
            response["open_url"] = MARK_42_URL
        return response

    return {
        "handled": False
    }