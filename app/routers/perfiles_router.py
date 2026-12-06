from datetime import date
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.database import get_supabase_client

router = APIRouter(prefix="/personas", tags=["Perfiles y Autollenado"])


class DomicilioCreate(BaseModel):
    calle: str
    numero_exterior: str
    numero_interior: Optional[str] = None
    colonia: str
    codigo_postal: str
    municipio: str
    estado: str
    es_principal: bool = True


class FamiliarCreate(BaseModel):
    id_tipo_parentesco: int
    curp: Optional[str] = None
    nombres: str
    apellido_paterno: str
    apellido_materno: Optional[str] = None
    fecha_nacimiento: date
    lugar_nacimiento: Optional[str] = None
    estado_civil: Optional[str] = "SOLTERO"


@router.get("/{id_persona}/autollenado")
def obtener_datos_autollenado(id_persona: str):
    sb = get_supabase_client()

    try:
        res_persona = (
            sb.table("persona")
            .select("*")
            .eq("id_persona", id_persona)
            .execute()
        )
        if not res_persona.data:
            raise HTTPException(status_code=404, detail="Persona no encontrada")

        persona = res_persona.data[0]

        res_domicilio = (
            sb.table("domicilio")
            .select("*")
            .eq("id_persona", id_persona)
            .limit(1)
            .execute()
        )
        domicilio = res_domicilio.data[0] if res_domicilio.data else None

        familiares = []
        try:
            res_relaciones = (
                sb.table("parentesco")
                .select(
                    "id_parentesco, id_persona2, estado_verificacion, tipo_parentesco(nombre), persona_relacionada:persona!parentesco_id_persona2_fkey(id_persona, nombres, apellido_paterno, apellido_materno, curp, fecha_nacimiento)"
                )
                .eq("id_persona1", id_persona)
                .execute()
            )
            for rel in res_relaciones.data or []:
                datos_fam = rel.get("persona_relacionada") or {}
                nombre_parentesco = (rel.get("tipo_parentesco") or {}).get("nombre")
                familiares.append({
                    "id_parentesco": rel.get("id_parentesco"),
                    "parentesco": nombre_parentesco,
                    "estado_verificacion": rel.get("estado_verificacion"),
                    **datos_fam,
                })
        except Exception:
            familiares = []

        return {
            "persona": persona,
            "domicilio": domicilio,
            "familiares": familiares,
        }

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/{id_persona}/domicilio", status_code=201)
def agregar_domicilio(id_persona: str, data: DomicilioCreate):
    sb = get_supabase_client()

    try:
        persona = sb.table("persona").select("id_persona").eq("id_persona", id_persona).execute()
        if not persona.data:
            raise HTTPException(status_code=404, detail="Persona no encontrada")

        payload = data.model_dump(exclude_none=True)
        payload["id_persona"] = id_persona

        res = sb.table("domicilio").insert(payload).execute()
        return {"message": "Domicilio guardado", "domicilio": res.data[0]}

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/{id_persona}/familiares", status_code=201)
def agregar_familiar(id_persona: str, data: FamiliarCreate):
    sb = get_supabase_client()
    id_familiar_creado: Optional[str] = None

    try:
        titular = sb.table("persona").select("id_persona").eq("id_persona", id_persona).execute()
        if not titular.data:
            raise HTTPException(status_code=404, detail="Persona titular no encontrada")

        datos_familiar = data.model_dump(exclude={"id_tipo_parentesco"}, exclude_none=True)
        datos_familiar["fecha_nacimiento"] = data.fecha_nacimiento.isoformat()

        res_fam = sb.table("persona").insert(datos_familiar).execute()
        if not res_fam.data:
            raise HTTPException(status_code=500, detail="No se pudo registrar a la persona familiar")

        familiar_creado = res_fam.data[0]
        id_familiar_creado = familiar_creado["id_persona"]

        res_rel = sb.table("parentesco").insert({
            "id_persona1": id_persona,
            "id_persona2": id_familiar_creado,
            "id_tipo_parentesco": data.id_tipo_parentesco,
            "estado_verificacion": "PENDIENTE",
        }).execute()

        if not res_rel.data:
            raise RuntimeError("No se pudo crear la relación de parentesco")

        return {
            "message": "Familiar registrado y vinculado",
            "familiar": familiar_creado,
            "relacion": res_rel.data[0],
        }

    except HTTPException:
        raise
    except Exception as exc:
        if id_familiar_creado:
            try:
                sb.table("persona").delete().eq("id_persona", id_familiar_creado).execute()
            except Exception:
                pass
        raise HTTPException(status_code=500, detail=str(exc)) from exc