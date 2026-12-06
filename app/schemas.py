from datetime import date, datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ============================================================================
# 1. PERSONAS
# ============================================================================

EstadoCivil = Literal["SOLTERO", "CASADO", "DIVORCIADO", "VIUDO", "UNION_LIBRE"]
EstadoPersona = Literal["ACTIVO", "FINADO", "INACTIVO"]
IdiomaPreferido = Literal["es", "maya", "nahuatl"]


class PersonaBase(BaseModel):
    curp: Optional[str] = Field(
        default=None,
        min_length=18,
        max_length=18,
        description="Opcional para menores sin registro previo.",
    )
    nombres: str = Field(..., min_length=1, max_length=100)
    apellido_paterno: str = Field(..., min_length=1, max_length=100)
    apellido_materno: Optional[str] = Field(default=None, max_length=100)
    fecha_nacimiento: date
    lugar_nacimiento: Optional[str] = Field(default=None, max_length=150)
    estado_civil: EstadoCivil = "SOLTERO"


class PersonaCreate(PersonaBase):
    pass


class PersonaUpdate(BaseModel):
    curp: Optional[str] = Field(default=None, min_length=18, max_length=18)
    nombres: Optional[str] = Field(default=None, min_length=1, max_length=100)
    apellido_paterno: Optional[str] = Field(default=None, min_length=1, max_length=100)
    apellido_materno: Optional[str] = Field(default=None, max_length=100)
    fecha_nacimiento: Optional[date] = None
    lugar_nacimiento: Optional[str] = Field(default=None, max_length=150)
    estado_civil: Optional[EstadoCivil] = None


class PersonaResponse(PersonaBase):
    id_persona: int
    estado_persona: EstadoPersona = "ACTIVO"

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# 2. DOMICILIOS
# ============================================================================

class DomicilioBase(BaseModel):
    calle: str = Field(..., min_length=1, max_length=150)
    numero_exterior: str = Field(..., min_length=1, max_length=20)
    numero_interior: Optional[str] = Field(default=None, max_length=20)
    colonia: str = Field(..., min_length=1, max_length=100)
    municipio: str = Field(..., min_length=1, max_length=100)
    estado: str = Field(..., min_length=1, max_length=100)
    codigo_postal: str = Field(..., min_length=5, max_length=10)
    es_principal: bool = True


class DomicilioCreate(DomicilioBase):
    id_persona: int


class DomicilioUpdate(BaseModel):
    calle: Optional[str] = Field(default=None, min_length=1, max_length=150)
    numero_exterior: Optional[str] = Field(default=None, min_length=1, max_length=20)
    numero_interior: Optional[str] = Field(default=None, max_length=20)
    colonia: Optional[str] = Field(default=None, min_length=1, max_length=100)
    municipio: Optional[str] = Field(default=None, min_length=1, max_length=100)
    estado: Optional[str] = Field(default=None, min_length=1, max_length=100)
    codigo_postal: Optional[str] = Field(default=None, min_length=5, max_length=10)
    es_principal: Optional[bool] = None


class DomicilioResponse(DomicilioBase):
    id_domicilio: int
    id_persona: int

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# 3. AUTENTICACIÓN Y USUARIOS
# ============================================================================

class UsuarioRegistroRequest(BaseModel):
    """Registra una persona y su cuenta de usuario en una sola petición."""
    # Datos de cuenta
    correo: EmailStr
    telefono: Optional[str] = Field(default=None, min_length=10, max_length=15)
    contrasena: str = Field(..., min_length=8, max_length=72)
    idioma_preferido: IdiomaPreferido = "es"

    # Datos personales
    curp: Optional[str] = Field(default=None, min_length=18, max_length=18)
    nombres: str = Field(..., min_length=1, max_length=100)
    apellido_paterno: str = Field(..., min_length=1, max_length=100)
    apellido_materno: Optional[str] = Field(default=None, max_length=100)
    fecha_nacimiento: date
    lugar_nacimiento: Optional[str] = Field(default=None, max_length=150)
    estado_civil: EstadoCivil = "SOLTERO"


class UsuarioLoginRequest(BaseModel):
    correo: EmailStr
    contrasena: str = Field(..., min_length=1)


class UsuarioResponse(BaseModel):
    id_usuario: int
    id_persona: int
    correo: EmailStr
    telefono: Optional[str] = None
    idioma_preferido: IdiomaPreferido = "es"
    estado: str = "ACTIVO"
    creado_en: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: UsuarioResponse
    persona: PersonaResponse


# ============================================================================
# 4. PARENTESCOS Y AUTOLLENADO
# ============================================================================

class FamiliarAutollenado(BaseModel):
    """Resumen de un familiar vinculado para precargar trámites (ej. hijos o cónyuge)."""
    id_parentesco: int
    parentesco: str  # Ej: 'MADRE', 'PADRE', 'HIJO', 'CONYUGE'
    estado_verificacion: str  # Ej: 'VERIFICADO', 'PENDIENTE'
    persona: PersonaResponse

    model_config = ConfigDict(from_attributes=True)


class AutollenadoResponse(BaseModel):
    """Paquete completo que consume Android para precargar cualquier formulario."""
    persona: PersonaResponse
    domicilio_principal: Optional[DomicilioResponse] = None
    domicilios: list[DomicilioResponse] = Field(default_factory=list)
    familiares: list[FamiliarAutollenado] = Field(default_factory=list)