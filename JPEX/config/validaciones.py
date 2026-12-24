"""Validadores de campo que usan varias apps. Van en el modelo, así valen también en el admin."""
import re
import unicodedata

from django.core.exceptions import ValidationError

FOTO_MAXIMO_MB = 8


def validar_monto_positivo(valor):
    if valor is not None and valor <= 0:
        raise ValidationError("El monto tiene que ser mayor que 0.")


def validar_foto(archivo):
    """Hasta 8 MB. Que el contenido sea una imagen lo revisa ImageField."""
    if archivo.size > FOTO_MAXIMO_MB * 1024 * 1024:
        raise ValidationError(f"La foto pesa más de {FOTO_MAXIMO_MB} MB. Subí una más liviana.")


def validar_telefono(valor):
    """De 8 a 15 números; se aceptan +, espacios, guiones y paréntesis."""
    if not re.fullmatch(r"[\d\s+()\-]+", valor or "") or not 8 <= len(solo_numeros(valor)) <= 15:
        raise ValidationError("Escribí un teléfono válido, con código de área (por ejemplo 221 555-1234).")


def validar_dni(valor):
    if not re.fullmatch(r"\d{7,8}", valor or ""):
        raise ValidationError("El DNI tiene que tener 7 u 8 números, sin puntos.")


def validar_hex(valor):
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", valor or ""):
        raise ValidationError("Escribí el color como #RRGGBB, por ejemplo #000000.")


def solo_numeros(texto):
    return re.sub(r"\D", "", texto or "")


def telefono_whatsapp(texto):
    """El número como lo pide wa.me. Si parece local de Argentina, le suma 549."""
    numero = solo_numeros(texto).lstrip("0")
    return numero if numero.startswith("54") or len(numero) > 11 else f"549{numero}"


def una_linea(texto):
    """Sin espacios de más."""
    return " ".join((texto or "").split())


def normalizar(texto):
    """Para comparar nombres: sin acentos, mayúsculas ni espacios de más."""
    partes = unicodedata.normalize("NFD", texto or "")
    return una_linea("".join(c for c in partes if unicodedata.category(c) != "Mn").casefold())
