from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from app.database import get_supabase_client
from enum import Enum
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from app.database import get_supabase_client

router = APIRouter(prefix="/solicitudes", tags=["Solicitudes de Trámites"])

class SolicitudCreate(BaseModel):
    id_tipo_tramite: int
    id_persona_solicitante: int

class EstadoSolicitud(str, Enum):
    RECIBIDA = "RECIBIDA"
    EN_REVISION = "EN_REVISION"
    REQUIERE_INFORMACION = "REQUIERE_INFORMACION"
    ATENDIDA = "ATENDIDA"
    RECHAZADA = "RECHAZADA"
    CANCELADA = "CANCELADA"


@router.post("", status_code=201)
def crear_solicitud(data: SolicitudCreate):
    sb = get_supabase_client()

    try:
        solicitante = (
            sb.table("persona")
            .select("id_persona")
            .eq("id_persona", data.id_persona_solicitante)
            .execute()
        )
        if not solicitante.data:
            raise HTTPException(status_code=404, detail="Persona solicitante no encontrada")

        id_interesada = getattr(data, "id_persona_interesada", None) or data.id_persona_solicitante
        if id_interesada != data.id_persona_solicitante:
            interesada = (
                sb.table("persona")
                .select("id_persona")
                .eq("id_persona", id_interesada)
                .execute()
            )
            if not interesada.data:
                raise HTTPException(status_code=404, detail="Persona interesada no encontrada")

        tramite = (
            sb.table("tipo_tramite")
            .select("id_tipo_tramite")
            .eq("id_tipo_tramite", data.id_tipo_tramite)
            .execute()
        )
        if not tramite.data:
            raise HTTPException(status_code=404, detail="Tipo de trámite no encontrado")

        folio = f"CMX-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

        payload = data.model_dump(exclude_none=True)
        payload["id_persona_interesada"] = id_interesada
        payload["fecha_solicitud"] = datetime.now(timezone.utc).isoformat()
        payload["estado"] = "RECIBIDA"
        payload["folio"] = folio

        res = sb.table("solicitud_tramite").insert(payload).execute()
        if not res.data:
            raise HTTPException(status_code=500, detail="No se pudo crear la solicitud")

        return {
            "message": "Solicitud creada",
            "solicitud": res.data[0],
        }

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("")
def listar_solicitudes(
    id_persona: Optional[int] = Query(default=None),
    estado: Optional[EstadoSolicitud] = Query(default=None),
):
    sb = get_supabase_client()

    try:
        query = sb.table("solicitud_tramite").select(
            "id_solicitud, folio, id_tipo_tramite, id_persona_solicitante, id_persona_interesada, fecha_solicitud, estado, tipo_tramite(nombre, descripcion)"
        )

        if id_persona is not None:
            query = query.or_(
                f"id_persona_solicitante.eq.{id_persona},id_persona_interesada.eq.{id_persona}"
            )

        if estado is not None:
            query = query.eq("estado", estado.value)

        res = query.order("id_solicitud", desc=True).execute()

        solicitudes = []
        for row in res.data or []:
            tramite_info = row.get("tipo_tramite") or {}
            solicitudes.append({
                "id_solicitud": row.get("id_solicitud"),
                "folio": row.get("folio"),
                "id_tipo_tramite": row.get("id_tipo_tramite"),
                "nombre_tramite": tramite_info.get("nombre"),
                "descripcion_tramite": tramite_info.get("descripcion"),
                "id_persona_solicitante": row.get("id_persona_solicitante"),
                "id_persona_interesada": row.get("id_persona_interesada"),
                "fecha_solicitud": row.get("fecha_solicitud"),
                "estado": row.get("estado"),
            })

        return {"solicitudes": solicitudes}

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc