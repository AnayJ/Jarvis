import logging

from fastapi import APIRouter

from backend.models import ChatRequest
from backend.services.handle import handle_command

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/command")
def command(req: ChatRequest):
    try:
        result = handle_command(req.message)
    except Exception:
        logger.exception("Command handling failed")
        return {
            "handled": True,
            "success": False,
            "response": "Jarvis couldn't complete that command. Please try again.",
            "action": None,
        }

    if result is None:
        return {"handled": False, "success": False, "response": None, "action": None}

    if isinstance(result, dict):
        return {
            "handled": True,
            "success": result.get("success") is True,
            "response": result.get("response"),
            "action": result.get("action"),
        }

    return {
        "handled": True,
        "success": True,
        "response": result,
        "action": None,
    }