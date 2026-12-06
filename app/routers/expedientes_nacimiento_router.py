from datetime import date, datetime, timezone
from enum import Enum
from typing import List, Optional
from uuid import uuid4
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.database import get_supabase_client
from fastapi.responses import Response
from app.services.documentos_pdf import generar_pdf_acta_nacimiento

router = APIRouter(prefix="/nacimiento", tags=["Nacimiento"])


class RolParticipanteNacimientoEnum(str, Enum):
    MADRE = "MADRE"
    PADRE = "PADRE"
    TUTOR = "TUTOR"


class ParticipanteNacimientoInput(BaseModel):
    id_persona_responsable: int
    rol: RolParticipanteNacimientoEnum
    id_parentesco: Optional[int] = None


class ExpedienteNacimientoCreate(BaseModel):
    id_persona_solicitante: int
    id_persona_interesada: int
    id_persona_menor: Optional[int] = None
    nombres_menor: str
    apellido_paterno: str
    apellido_materno: Optional[str] = None
    fecha_nacimiento: date
    lugar_nacimiento: Optional[str] = None
    participantes: List[ParticipanteNacimientoInput] = Field(default_factory=list)


class AsociarParticipanteInput(BaseModel):
    id_persona_responsable: int
    rol: RolParticipanteNacimientoEnum
    id_parentesco: Optional[int] = None


def _resolver_id_tipo_tramite_nacimiento(sb) -> int:
    res = sb.table("tipo_tramite").select("id_tipo_tramite, nombre").execute()
    for fila in res.data or []:
        nombre = (fila.get("nombre") or "").upper()
        if "NACIMIENTO" in nombre:
            return fila["id_tipo_tramite"]
    raise HTTPException(
        status_code=400,
        detail="No se encontró un trámite de NACIMIENTO configurado en tipo_tramite",
    )


def _buscar_posibles_duplicados(
    sb,
    nombres_menor: str,
    apellido_paterno: str,
    fecha_nacimiento: date,
) -> list:
    res = sb.table("expediente_nacimiento").select("*").execute()
    duplicados = []
    nom_limpio = nombres_menor.strip().upper()
    ap_limpio = apellido_paterno.strip().upper()
    fecha_str = fecha_nacimiento.isoformat()

    for exp in res.data or []:
        mismo_nombre = (exp.get("nombres_menor") or "").strip().upper() == nom_limpio
        mismo_ap = (exp.get("apellido_paterno") or "").strip().upper() == ap_limpio
        misma_fecha = str(exp.get("fecha_nacimiento") or "") == fecha_str

        if mismo_nombre and mismo_ap and misma_fecha:
            duplicados.append(exp)

    return duplicados


@router.get("/persona/{id_persona}")
def listar_nacimientos_por_persona(id_persona: int):
    sb = get_supabase_client()
    try:
        ids_expediente = set()

        sol_res = (
            sb.table("solicitud_tramite")
            .select("id_solicitud, folio, estado, fecha_solicitud, id_persona_solicitante, id_persona_interesada, id_expediente_nacimiento")
            .or_(f"id_persona_solicitante.eq.{id_persona},id_persona_interesada.eq.{id_persona}")
            .not_.is_("id_expediente_nacimiento", "null")
            .execute()
        )
        solicitudes_por_exp = {}
        for sol in sol_res.data or []:
            id_exp = sol.get("id_expediente_nacimiento")
            if id_exp is not None:
                ids_expediente.add(id_exp)
                solicitudes_por_exp[id_exp] = sol

        menor_res = (
            sb.table("expediente_nacimiento")
            .select("id_expediente")
            .eq("id_persona_menor", id_persona)
            .execute()
        )
        for fila in menor_res.data or []:
            if fila.get("id_expediente") is not None:
                ids_expediente.add(fila["id_expediente"])

        part_res = (
            sb.table("participante_expediente_nacimiento")
            .select("id_expediente")
            .eq("id_persona_responsable", id_persona)
            .execute()
        )
        for fila in part_res.data or []:
            if fila.get("id_expediente") is not None:
                ids_expediente.add(fila["id_expediente"])

        if not ids_expediente:
            return {"id_persona": id_persona, "expedientes": [], "total": 0}

        exp_res = (
            sb.table("expediente_nacimiento")
            .select("*")
            .in_("id_expediente", list(ids_expediente))
            .order("id_expediente", desc=True)
            .execute()
        )

        todos_part_res = (
            sb.table("participante_expediente_nacimiento")
            .select("*")
            .in_("id_expediente", list(ids_expediente))
            .execute()
        )
        part_por_exp = {}
        for p in todos_part_res.data or []:
            part_por_exp.setdefault(p["id_expediente"], []).append(p)

        resultado = []
        for exp in exp_res.data or []:
            id_exp = exp["id_expediente"]
            resultado.append(
                {
                    "expediente": exp,
                    "solicitud": solicitudes_por_exp.get(id_exp),
                    "participantes": part_por_exp.get(id_exp, []),
                }
            )

        return {
            "id_persona": id_persona,
            "expedientes": resultado,
            "total": len(resultado),
        }
    except HTTPException:
        raise
    except Exception as exc:
        msg = str(exc)
        if "23503" in msg or "23505" in msg or "22P02" in msg or "PGRST" in msg:
            raise HTTPException(
                status_code=400,
                detail=f"Datos o referencias inválidas en la base de datos: {msg}",
            ) from exc
        raise HTTPException(status_code=400, detail=msg) from exc


@router.post("/expedientes", status_code=201)
def crear_expediente_nacimiento(data: ExpedienteNacimientoCreate):
    sb = get_supabase_client()
    try:
        if not data.nombres_menor.strip() or not data.apellido_paterno.strip():
            raise HTTPException(
                status_code=400,
                detail="Debes indicar nombres_menor y apellido_paterno",
            )

        id_tipo_tramite = _resolver_id_tipo_tramite_nacimiento(sb)

        duplicados = _buscar_posibles_duplicados(
            sb, data.nombres_menor, data.apellido_paterno, data.fecha_nacimiento
        )
        if duplicados:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "Se detectó un posible expediente duplicado; no se fusiona automáticamente",
                    "expedientes_coincidentes": [e.get("id_expediente") for e in duplicados],
                },
            )

        ahora = datetime.now(timezone.utc).isoformat()
        folio = f"NAC-{uuid4().hex[:8].upper()}"

        solicitud_payload = {
            "id_tipo_tramite": id_tipo_tramite,
            "id_persona_solicitante": data.id_persona_solicitante,
            "id_persona_interesada": data.id_persona_interesada,
            "fecha_solicitud": ahora,
            "estado": "EN_REVISION",
            "folio": folio,
        }
        sol_res = sb.table("solicitud_tramite").insert(solicitud_payload).execute()
        if not sol_res.data:
            raise HTTPException(status_code=400, detail="No se pudo crear la solicitud base")

        id_solicitud = sol_res.data[0]["id_solicitud"]

        exp_payload = {
            "id_persona_menor": data.id_persona_menor,
            "nombres_menor": data.nombres_menor.strip(),
            "apellido_paterno": data.apellido_paterno.strip(),
            "apellido_materno": data.apellido_materno.strip() if data.apellido_materno else None,
            "fecha_nacimiento": data.fecha_nacimiento.isoformat(),
            "lugar_nacimiento": data.lugar_nacimiento.strip() if data.lugar_nacimiento else None,
            "estado_expediente": "PENDIENTE",
            "fecha_creacion": ahora,
            "fecha_actualizacion": ahora,
        }
        exp_res = sb.table("expediente_nacimiento").insert(exp_payload).execute()
        if not exp_res.data:
            raise HTTPException(status_code=400, detail="No se pudo crear el expediente de nacimiento")

        id_expediente = exp_res.data[0]["id_expediente"]

        sol_upd = (
            sb.table("solicitud_tramite")
            .update({"id_expediente_nacimiento": id_expediente})
            .eq("id_solicitud", id_solicitud)
            .execute()
        )
        solicitud_actualizada = sol_upd.data[0] if sol_upd.data else sol_res.data[0]

        participantes_creados = []
        vistos = set()

        lista_participantes = list(data.participantes)
        if not any(
            p.id_persona_responsable == data.id_persona_solicitante for p in lista_participantes
        ):
            lista_participantes.insert(
                0,
                ParticipanteNacimientoInput(
                    id_persona_responsable=data.id_persona_solicitante,
                    rol=RolParticipanteNacimientoEnum.TUTOR,
                ),
            )

        for part in lista_participantes:
            clave = (part.id_persona_responsable, part.rol.value)
            if clave in vistos:
                raise HTTPException(
                    status_code=400,
                    detail=f"Participante duplicado con el mismo rol ({part.rol.value}) en el expediente",
                )
            vistos.add(clave)

            part_res = (
                sb.table("participante_expediente_nacimiento")
                .insert(
                    {
                        "id_expediente": id_expediente,
                        "id_persona_responsable": part.id_persona_responsable,
                        "rol": part.rol.value,
                        "id_parentesco": part.id_parentesco,
                        "estado_verificacion": "PENDIENTE",
                        "fecha_vinculacion": ahora,
                    }
                )
                .execute()
            )
            if part_res.data:
                participantes_creados.append(part_res.data[0])

        return {
            "message": "Expediente de nacimiento creado",
            "folio": folio,
            "solicitud": solicitud_actualizada,
            "expediente": exp_res.data[0],
            "participantes": participantes_creados,
        }
    except HTTPException:
        raise
    except Exception as exc:
        msg = str(exc)
        if "23503" in msg or "23505" in msg or "22P02" in msg or "PGRST" in msg:
            raise HTTPException(
                status_code=400,
                detail=f"Datos o referencias inválidas en la base de datos: {msg}",
            ) from exc
        raise HTTPException(status_code=400, detail=msg) from exc


@router.post("/expedientes/{id_expediente}/participantes", status_code=201)
def agregar_participante_nacimiento(id_expediente: int, part: AsociarParticipanteInput):
    sb = get_supabase_client()
    try:
        exp_res = (
            sb.table("expediente_nacimiento")
            .select("id_expediente")
            .eq("id_expediente", id_expediente)
            .execute()
        )
        if not exp_res.data:
            raise HTTPException(
                status_code=400,
                detail="El expediente de nacimiento indicado no existe",
            )

        existentes = (
            sb.table("participante_expediente_nacimiento")
            .select("id_participante, id_persona_responsable, rol")
            .eq("id_expediente", id_expediente)
            .eq("id_persona_responsable", part.id_persona_responsable)
            .eq("rol", part.rol.value)
            .execute()
        )
        if existentes.data:
            raise HTTPException(
                status_code=400,
                detail="Esa persona responsable ya está registrada con ese rol en el expediente",
            )

        ahora = datetime.now(timezone.utc).isoformat()
        res = (
            sb.table("participante_expediente_nacimiento")
            .insert(
                {
                    "id_expediente": id_expediente,
                    "id_persona_responsable": part.id_persona_responsable,
                    "rol": part.rol.value,
                    "id_parentesco": part.id_parentesco,
                    "estado_verificacion": "PENDIENTE",
                    "fecha_vinculacion": ahora,
                }
            )
            .execute()
        )
        return {
            "message": "Participante agregado al expediente",
            "participante": res.data[0] if res.data else None,
        }
    except HTTPException:
        raise
    except Exception as exc:
        msg = str(exc)
        if "23503" in msg or "23505" in msg or "22P02" in msg or "PGRST" in msg:
            raise HTTPException(
                status_code=400,
                detail=f"Datos o referencias inválidas en la base de datos: {msg}",
            ) from exc
        raise HTTPException(status_code=400, detail=msg) from exc


@router.get("/expedientes/{id_expediente}")
def obtener_expediente_nacimiento(id_expediente: int):
    sb = get_supabase_client()
    try:
        exp_res = (
            sb.table("expediente_nacimiento")
            .select("*")
            .eq("id_expediente", id_expediente)
            .execute()
        )
        if not exp_res.data:
            raise HTTPException(status_code=400, detail="Expediente de nacimiento no encontrado")

        part_res = (
            sb.table("participante_expediente_nacimiento")
            .select("*")
            .eq("id_expediente", id_expediente)
            .execute()
        )
        return {
            "expediente": exp_res.data[0],
            "participantes": part_res.data or [],
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    from fastapi.responses import Response
from app.services.documentos_pdf import generar_pdf_acta_nacimiento


@router.get("/expedientes/{id_expediente}/pdf")
def descargar_acta_nacimiento_pdf(id_expediente: int):
    sb = get_supabase_client()
    try:
        exp_res = (
            sb.table("expediente_nacimiento")
            .select("*")
            .eq("id_expediente", id_expediente)
            .execute()
        )
        if not exp_res.data:
            raise HTTPException(status_code=400, detail="Expediente de nacimiento no encontrado")

        part_res = (
            sb.table("participante_expediente_nacimiento")
            .select("*")
            .eq("id_expediente", id_expediente)
            .execute()
        )
        sol_res = (
            sb.table("solicitud_tramite")
            .select("*")
            .eq("id_expediente_nacimiento", id_expediente)
            .execute()
        )

        pdf_bytes = generar_pdf_acta_nacimiento(
            expediente=exp_res.data[0],
            participantes=part_res.data or [],
            solicitud=sol_res.data[0] if sol_res.data else None,
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="acta_nacimiento_{id_expediente}.pdf"'
            },
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc