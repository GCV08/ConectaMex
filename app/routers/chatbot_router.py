from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.database import get_supabase_client
from app.services.chatbot_service import obtener_contexto_usuario, responder_chatbot

router = APIRouter(prefix="/chatbot", tags=["Chatbot"])


class MensajeChatbotInput(BaseModel):
    mensaje: str = Field(..., min_length=1)
    id_persona: Optional[int] = None
    id_expediente_nacimiento: Optional[int] = None


@router.post("/mensaje")
def enviar_mensaje_chatbot(payload: MensajeChatbotInput):
    try:
        sb = get_supabase_client()
        contexto = obtener_contexto_usuario(
            sb=sb,
            id_persona=payload.id_persona,
            id_expediente_nacimiento=payload.id_expediente_nacimiento,
        )
        return responder_chatbot(payload.mensaje, contexto)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Error en chatbot IA: {exc}") from exc