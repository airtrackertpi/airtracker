"""Radio de búsqueda alrededor de una corrida que elige el usuario en la interfaz.

Se usa para los puntos de calor FIRMS y las estaciones SISAIRE cercanas a la
trayectoria. Es un criterio espacial de selección, no una relación causal.
"""

import math

from django.conf import settings
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request

MIN_BUFFER_KM = 1.0


def buffer_from_request(request: Request, param: str = "buffer_km") -> float | None:
    """Radio en km del parámetro de consulta, o None si no viene (valor por defecto)."""
    raw = request.query_params.get(param, "").strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValidationError({param: ["Debe ser un número de kilómetros."]}) from exc
    maximum = settings.RUN_BUFFER_MAX_KM
    if not math.isfinite(value) or not MIN_BUFFER_KM <= value <= maximum:
        raise ValidationError(
            {param: [f"Debe estar entre {MIN_BUFFER_KM:g} y {maximum:g} km."]}
        )
    return round(value, 1)
