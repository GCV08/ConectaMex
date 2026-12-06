import os
from datetime import datetime, timedelta, timezone
import bcrypt
import jwt
from fastapi import APIRouter, HTTPException, status

from app.database import get_supabase_client
supabase = get_supabase_client()

from app.schemas import (
    PersonaResponse,
    TokenResponse,
    UsuarioLoginRequest,
    UsuarioRegistroRequest,
    UsuarioResponse,
)

router = APIRouter(prefix="/auth", tags=["Autenticación"])

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "clave-temporal-solo-dev")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))


def create_access_token(id_usuario: int, id_persona: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS)
    payload = {
        "sub": str(id_usuario),
        "id_persona": id_persona,
        "exp": expire,
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


@router.post("/registro", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def registrar_usuario(data: UsuarioRegistroRequest):
    # 1. Verificar que el correo no exista
    existente = (
        supabase.table("usuario")
        .select("id_usuario")
        .eq("correo", data.correo)
        .execute()
    )
    if existente.data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El correo ya está registrado.",
        )

    # 2. Insertar en tabla persona
    persona_payload = {
        "curp": data.curp,
        "nombres": data.nombres,
        "apellido_paterno": data.apellido_paterno,
        "apellido_materno": data.apellido_materno,
        "fecha_nacimiento": data.fecha_nacimiento.isoformat(),
        "lugar_nacimiento": data.lugar_nacimiento,
        "estado_civil": data.estado_civil,
    }
    persona_res = supabase.table("persona").insert(persona_payload).execute()
    if not persona_res.data:
        raise HTTPException(status_code=500, detail="Error al crear la persona.")
    persona_creada = persona_res.data[0]

    # 3. Insertar en tabla usuario
    usuario_payload = {
        "id_persona": persona_creada["id_persona"],
        "correo": data.correo,
        "telefono": data.telefono,
        "contrasena_hash": hash_password(data.contrasena),
        "idioma_preferido": data.idioma_preferido,
    }
    usuario_res = supabase.table("usuario").insert(usuario_payload).execute()
    if not usuario_res.data:
        raise HTTPException(status_code=500, detail="Error al crear el usuario.")
    usuario_creado = usuario_res.data[0]

    token = create_access_token(
        id_usuario=usuario_creado["id_usuario"],
        id_persona=persona_creada["id_persona"],
    )

    return TokenResponse(
        access_token=token,
        usuario=UsuarioResponse(**usuario_creado),
        persona=PersonaResponse(**persona_creada),
    )


@router.post("/login", response_model=TokenResponse)
def iniciar_sesion(data: UsuarioLoginRequest):
    usuario_res = (
        supabase.table("usuario")
        .select("*")
        .eq("correo", data.correo)
        .execute()
    )
    if not usuario_res.data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos.",
        )

    usuario = usuario_res.data[0]
    if not verify_password(data.contrasena, usuario["contrasena_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos.",
        )

    persona_res = (
        supabase.table("persona")
        .select("*")
        .eq("id_persona", usuario["id_persona"])
        .single()
        .execute()
    )

    token = create_access_token(
        id_usuario=usuario["id_usuario"],
        id_persona=usuario["id_persona"],
    )

    return TokenResponse(
        access_token=token,
        usuario=UsuarioResponse(**usuario),
        persona=PersonaResponse(**persona_res.data),
    )