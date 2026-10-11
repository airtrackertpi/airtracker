"""Registro de llamadas a servicios externos en la tabla de auditoría."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from apps.core.models import ApiLog

if TYPE_CHECKING:
    from apps.hysplit.models import Run


@contextmanager
def api_call(
    service: str,
    operation: str,
    *,
    run: "Run | None" = None,
    params: dict[str, Any] | None = None,
    simulated: bool = False,
) -> Iterator[ApiLog]:
    """Registra una llamada externa en ApiLog, haya salido bien o mal.

    Dentro del bloque se pueden completar http_status, detail y los contadores
    que reporte el servicio. Si el bloque lanza una excepción, la llamada queda
    registrada como fallida y la excepción se propaga. Los parámetros nunca
    deben incluir claves de acceso.
    """
    entry = ApiLog(
        service=service,
        operation=operation,
        run=run,
        request_params=params or {},
        simulated=simulated,
    )
    started = time.monotonic()
    try:
        yield entry
    except Exception as exc:
        entry.success = False
        entry.detail = f"{exc.__class__.__name__}: {exc}"[:2000]
        raise
    finally:
        entry.duration_ms = int((time.monotonic() - started) * 1000)
        entry.save()
