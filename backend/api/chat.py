
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from backend.ai.ollama import ask_ai

router = APIRouter()

class ChatRequest(BaseModel):
    message: str

@router.post("/api/chat")
async def chat(request: ChatRequest):

    if not request.message.strip():
        raise HTTPException(
            status_code=400,
            detail="Mesaj boş olamaz."
        )

    try:
        answer = ask_ai(request.message)

        return {
            "success": True,
            "name": "Işınova AI",
            "reply": answer
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"AI bağlantı hatası: {str(error)}"
        )
