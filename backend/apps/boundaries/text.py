import re
import unicodedata


def normalize_name(text: str) -> str:
    """Texto en minúsculas, sin tildes ni signos, para comparar nombres.

    "BOGOTÁ, D.C." → "bogota dc"; "NARIÑO" → "narino" (la ñ se trata como n, igual
    en los datos y en lo que escribe el usuario).
    """
    without_accents = "".join(
        char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char)
    )
    lowered = without_accents.lower().replace(".", "")
    return re.sub(r"[^a-z0-9]+", " ", lowered).strip()
