from datetime import date
from typing import Optional
from uuid import uuid4
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from app.database import get_supabase_client
from enum import Enum
from fastapi.responses import Response
from app.services.documentos_pdf import generar_pdf_tramite_ine

router = APIRouter(prefix="/ine", tags=["INE"])

ESTADOS_ACTIVOS_INE = ("RECIBIDA", "EN_REVISION", "REQUIERE_INFORMACION")

class TipoSolicitudIneEnum(str, Enum):
    PRIMERA_VEZ = "PRIMERA_VEZ"
    RENOVACION = "RENOVACION"
    ROBO = "ROBO"
    EXTRAVIO = "EXTRAVIO"

class SolicitudIneCreate(BaseModel):
    id_persona_solicitante: int
    id_persona_interesada: int
    id_tipo_solicitud_ine: int
    fecha_evento: Optional[date] = None
    descripcion_evento: Optional[str] = None


def _resolver_id_tipo_tramite_ine(sb) -> int:
    res = sb.table("tipo_tramite").select("id_tipo_tramite, nombre").execute()
    for fila in res.data or []:
        nombre = (fila.get("nombre") or "").upper()
        if "INE" in nombre:
            return fila["id_tipo_tramite"]
    raise HTTPException(
        status_code=400,
        detail="No se encontró un trámite de INE configurado en tipo_tramite",
    )


def _resolver_tipo_solicitud_ine(sb, data: SolicitudIneCreate) -> tuple[int, str]:
    res = sb.table("tipo_solicitud_ine").select("id_tipo_solicitud_ine, nombre").execute()
    filas = res.data or []

    if data.id_tipo_solicitud_ine is not None:
        for fila in filas:
            if fila["id_tipo_solicitud_ine"] == data.id_tipo_solicitud_ine:
                return fila["id_tipo_solicitud_ine"], (fila.get("nombre") or "").upper()
        raise HTTPException(status_code=404, detail="Tipo de solicitud INE no encontrado")

    if data.tipo_solicitud:
        objetivo = data.tipo_solicitud.strip().upper()
        for fila in filas:
            if (fila.get("nombre") or "").strip().upper() == objetivo:
                return fila["id_tipo_solicitud_ine"], objetivo
        raise HTTPException(
            status_code=404,
            detail=f"No existe el tipo de solicitud INE '{data.tipo_solicitud}'",
        )


    raise HTTPException(
        status_code=400,
        detail="Debes indicar tipo_solicitud (ej. RENOVACION, PRIMERA_VEZ, ROBO, EXTRAVIO)",
    )


@router.get("/tipos")
def listar_tipos_solicitud_ine():
    sb = get_supabase_client()
    try:
        res = sb.table("tipo_solicitud_ine").select("*").order("id_tipo_solicitud_ine").execute()
        return {"tipos_solicitud_ine": res.data or []}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/solicitudes", status_code=201)
def crear_solicitud_ine(data: SolicitudIneCreate):
    sb = get_supabase_client()
    try:
        id_tipo_tramite = _resolver_id_tipo_tramite_ine(sb)

        tipo_res = (
            sb.table("tipo_solicitud_ine")
            .select("id_tipo_solicitud_ine, nombre")
            .eq("id_tipo_solicitud_ine", data.id_tipo_solicitud_ine)
            .execute()
        )
        if not tipo_res.data:
            raise HTTPException(
                status_code=400,
                detail="Tipo de solicitud INE no encontrado",
            )

        tipo_nombre = (tipo_res.data[0].get("nombre") or "").upper()
        es_incidente = tipo_nombre in ("ROBO", "EXTRAVIO")

        if es_incidente and not data.fecha_evento and not data.descripcion_evento:
            raise HTTPException(
                status_code=400,
                detail="Para robo o extravío debes indicar fecha_evento o descripcion_evento",
            )

        activas_res = (
            sb.table("solicitud_ine")
            .select("id_solicitud_ine, id_solicitud, id_tipo_solicitud_ine, estado_validacion")
            .eq("id_persona", data.id_persona_interesada)
            .in_("estado_validacion", list(ESTADOS_ACTIVOS_INE))
            .execute()
        )
        for item in activas_res.data or []:
            if item.get("id_tipo_solicitud_ine") == data.id_tipo_solicitud_ine:
                raise HTTPException(
                    status_code=400,
                    detail="Ya existe una solicitud activa de INE de este tipo para la persona",
                )

        folio = f"INE-{uuid4().hex[:8].upper()}"
        solicitud_payload = {
            "id_tipo_tramite": id_tipo_tramite,
            "id_persona_solicitante": data.id_persona_solicitante,
            "id_persona_interesada": data.id_persona_interesada,
            "fecha_solicitud": date.today().isoformat(),
            "estado": "RECIBIDA",
            "folio": folio,
        }
        sol_res = sb.table("solicitud_tramite").insert(solicitud_payload).execute()
        if not sol_res.data:
            raise HTTPException(status_code=400, detail="No se pudo crear la solicitud base")

        id_solicitud = sol_res.data[0]["id_solicitud"]

        ine_payload = {
            "id_solicitud": id_solicitud,
            "id_persona": data.id_persona_interesada,
            "id_tipo_solicitud_ine": data.id_tipo_solicitud_ine,
            "estado_validacion": "RECIBIDA",
            "fecha_evento": data.fecha_evento.isoformat() if data.fecha_evento else None,
            "descripcion_evento": data.descripcion_evento,
        }
        ine_res = sb.table("solicitud_ine").insert(ine_payload).execute()

        reporte_creado = None
        if es_incidente:
            rep_res = (
                sb.table("reporte_ine")
                .insert(
                    {
                        "id_solicitud": id_solicitud,
                        "id_persona": data.id_persona_interesada,
                        "tipo_reporte": tipo_nombre,
                        "fecha_incidente": data.fecha_evento.isoformat() if data.fecha_evento else None,
                        "descripcion_incidente": data.descripcion_evento,
                        "estado": "RECIBIDA",
                    }
                )
                .execute()
            )
            reporte_creado = rep_res.data[0] if rep_res.data else None

        return {
            "message": "Solicitud INE registrada (no genera reposición automática si es robo/extravío)",
            "folio": folio,
            "solicitud": sol_res.data[0],
            "detalle_ine": ine_res.data[0] if ine_res.data else None,
            "reporte_ine": reporte_creado,
        }
    except HTTPException:
        raise
    except Exception as exc:
        msg = str(exc)
        if "23503" in msg or "23505" in msg or "22P02" in msg:
            raise HTTPException(
                status_code=400,
                detail=f"Datos o referencias inválidas en la base de datos: {msg}",
            ) from exc
        raise HTTPException(status_code=400, detail=msg) from exc


@router.get("/historial/{id_persona}")
def historial_ine_persona(
    id_persona: int,
    tipo_solicitud: Optional[TipoSolicitudIneEnum] = Query(default=None),
):
    sb = get_supabase_client()
    try:
        query = (
            sb.table("solicitud_ine")
            .select(
                "id_solicitud_ine, id_solicitud, id_persona, id_tipo_solicitud_ine, estado_validacion, fecha_evento, descripcion_evento, tipo_solicitud_ine(nombre), solicitud_tramite(folio, estado, fecha_solicitud)"
            )
            .eq("id_persona", id_persona)
        )

        if tipo_solicitud is not None:
            tipo_res = (
                sb.table("tipo_solicitud_ine")
                .select("id_tipo_solicitud_ine, nombre")
                .eq("nombre", tipo_solicitud.value)
                .execute()
            )
            if not tipo_res.data:
                raise HTTPException(
                    status_code=400,
                    detail=f"El tipo '{tipo_solicitud.value}' no está registrado en tipo_solicitud_ine",
                )
            id_tipo = tipo_res.data[0]["id_tipo_solicitud_ine"]
            query = query.eq("id_tipo_solicitud_ine", id_tipo)

        res = query.order("id_solicitud_ine", desc=True).execute()
        return {"persona": id_persona, "historial_ine": res.data or []}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    from fastapi.responses import Response
from app.services.documentos_pdf import generar_pdf_tramite_ine


@router.get("/solicitudes/{id_solicitud_ine}/pdf")
def descargar_comprobante_ine_pdf(id_solicitud_ine: int):
    sb = get_supabase_client()
    try:
        res = (
            sb.table("solicitud_ine")
            .select("*")
            .eq("id_solicitud_ine", id_solicitud_ine)
            .execute()
        )
        if not res.data:
            raise HTTPException(status_code=400, detail="Solicitud de INE no encontrada")

        pdf_bytes = generar_pdf_tramite_ine(res.data[0])
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="comprobante_ine_{id_solicitud_ine}.pdf"'
            },
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc