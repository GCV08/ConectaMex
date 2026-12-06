from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Dict, List
from fpdf import FPDF


def _limpiar(texto: Any) -> str:
    return str(texto or "").encode("latin-1", errors="replace").decode("latin-1")


def _escribir_linea(pdf: FPDF, texto: str, alto: float = 6.0) -> None:
    ancho_util = pdf.w - pdf.l_margin - pdf.r_margin
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(ancho_util, alto, _limpiar(texto))


def generar_pdf_acta_nacimiento(
    expediente: Dict[str, Any],
    participantes: List[Dict[str, Any]],
    solicitud: Dict[str, Any] | None = None,
) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    _escribir_linea(pdf, "ConectaMex - Constancia / Acta de Nacimiento", alto=10.0)

    pdf.set_font("Helvetica", "", 10)
    _escribir_linea(
        pdf,
        f"Emitido: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
    )
    pdf.ln(3)

    nombre_completo = " ".join(
        p
        for p in [
            expediente.get("nombres_menor"),
            expediente.get("apellido_paterno"),
            expediente.get("apellido_materno"),
        ]
        if p
    )
    folio = (solicitud or {}).get("folio") or f"NAC-{expediente.get('id_expediente')}"
    estado_sol = (solicitud or {}).get("estado") or "-"

    pdf.set_font("Helvetica", "B", 12)
    _escribir_linea(pdf, "Datos del registrado", alto=8.0)
    pdf.set_font("Helvetica", "", 10)
    _escribir_linea(pdf, f"Folio: {folio} | ID Expediente: {expediente.get('id_expediente')}")
    _escribir_linea(pdf, f"Nombre completo: {nombre_completo}")
    _escribir_linea(pdf, f"Fecha de nacimiento: {expediente.get('fecha_nacimiento')}")
    _escribir_linea(
        pdf,
        f"Lugar de nacimiento: {expediente.get('lugar_nacimiento') or 'No especificado'}",
    )
    _escribir_linea(
        pdf,
        f"Estado del expediente: {expediente.get('estado_expediente')} | Solicitud: {estado_sol}",
    )

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    _escribir_linea(pdf, "Participantes / Responsables", alto=8.0)
    pdf.set_font("Helvetica", "", 10)
    if participantes:
        for part in participantes:
            _escribir_linea(
                pdf,
                f"- Persona ID: {part.get('id_persona_responsable')} | "
                f"Rol: {part.get('rol')} | "
                f"Verificacion: {part.get('estado_verificacion')}",
            )
    else:
        _escribir_linea(pdf, "Sin participantes registrados.")

    buf = BytesIO()
    pdf.output(buf)
    return buf.getvalue()


def generar_pdf_tramite_ine(tramite: Dict[str, Any]) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    _escribir_linea(pdf, "ConectaMex - Comprobante de Tramite INE", alto=10.0)

    pdf.set_font("Helvetica", "", 10)
    _escribir_linea(
        pdf,
        f"Emitido: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
    )
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 12)
    _escribir_linea(pdf, "Detalle del registro INE", alto=8.0)
    pdf.set_font("Helvetica", "", 10)
    for clave, valor in tramite.items():
        _escribir_linea(pdf, f"{clave}: {valor}")

    buf = BytesIO()
    pdf.output(buf)
    return buf.getvalue()