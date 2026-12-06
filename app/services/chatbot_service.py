import json
import os
from typing import Any, Dict, Optional
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from supabase import Client


class RespuestaChatbotIA(BaseModel):
    idioma_detectado: str = Field(
        description="Idioma detectado: 'es' (espanol), 'nah' (nahuatl) o 'yua' (maya yucateco)."
    )
    respuesta: str = Field(
        description="Guia clara y amable para usar la app y realizar tramites en el idioma detectado."
    )
    siguiente_paso: str = Field(
        description="Siguiente paso recomendado dentro de la app en el idioma detectado."
    )


SYSTEM_PROMPT = """Eres el asistente de ConectaMex para usuarios finales. Tu objetivo es ensenar como usar la aplicacion y como realizar o consultar tramites (como INE, Nacimiento, consulta de estados y descarga de PDF).

REGLAS DE IDIOMA:
1. Detecta si el mensaje del usuario esta en espanol ('es'), nahuatl ('nah') o maya yucateco ('yua').
2. Escribe "respuesta" y "siguiente_paso" en el mismo idioma detectado ('es', 'nah' o 'yua') de forma clara, amable y facil de entender para un usuario final.
3. Si el mensaje mezcla palabras o es algo ambiguo, elige el idioma indigena si hay vocabulario claro de nahuatl o maya; si no, usa 'es'.

REGLAS DE GUIA Y DATOS:
- Explica paso a paso como navegar y usar la app para iniciar un tramite, revisar estados o descargar PDF.
- Apoyate solo en los datos reales del contexto recibido si existen; nunca inventes folios, IDs, fechas ni aprobaciones.
- Si no hay registros o falta un dato (como ID de persona, ID de expediente o folio), indicalo con claridad y pide el dato necesario.
"""


def obtener_contexto_usuario(
    sb: Optional[Client] = None,
    id_persona: Optional[int] = None,
    id_expediente_nacimiento: Optional[int] = None,
) -> Dict[str, Any]:
    contexto: Dict[str, Any] = {
        "expedientes_nacimiento": [],
        "solicitudes": [],
    }
    if sb is None:
        return contexto

    if id_expediente_nacimiento is not None:
        res_exp = (
            sb.table("expediente_nacimiento")
            .select("*")
            .eq("id_expediente", id_expediente_nacimiento)
            .execute()
        )
        contexto["expedientes_nacimiento"] = res_exp.data or []

    if id_persona is not None:
        res_sol = (
            sb.table("solicitud_tramite")
            .select("*")
            .eq("id_persona_solicitante", id_persona)
            .execute()
        )
        contexto["solicitudes"] = res_sol.data or []

        if not contexto["expedientes_nacimiento"]:
            res_part = (
                sb.table("participante_expediente_nacimiento")
                .select("id_expediente, rol, estado_verificacion")
                .eq("id_persona_responsable", id_persona)
                .execute()
            )
            ids_exp = [
                p["id_expediente"]
                for p in (res_part.data or [])
                if p.get("id_expediente") is not None
            ]
            if ids_exp:
                res_exps = (
                    sb.table("expediente_nacimiento")
                    .select("*")
                    .in_("id_expediente", ids_exp)
                    .execute()
                )
                contexto["expedientes_nacimiento"] = res_exps.data or []

    return contexto


def _limpiar_json(texto: str) -> str:
    limpio = texto.strip()
    if limpio.startswith("```"):
        limpio = limpio.strip("`")
        if limpio.lower().startswith("json"):
            limpio = limpio[4:].strip()
    return limpio


def responder_chatbot(mensaje: str, contexto: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Falta GEMINI_API_KEY en las variables de entorno.")

    modelo = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").removeprefix("models/")
    client = genai.Client(api_key=api_key)

    contenido = (
        f"Contexto del sistema:\n{json.dumps(contexto or {}, ensure_ascii=False, default=str)}\n\n"
        f"Mensaje del usuario:\n{mensaje}"
    )

    response = client.models.generate_content(
        model=modelo,
        contents=contenido,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.3,
            response_mime_type="application/json",
            response_schema=RespuestaChatbotIA,
        ),
    )

    if not response.text:
        raise RuntimeError("Gemini devolvio una respuesta vacia.")

    return json.loads(_limpiar_json(response.text))