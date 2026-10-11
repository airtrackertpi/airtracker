import io
import random
import time
import uuid
import zipfile
from collections.abc import Callable

from django.core.cache import cache

from apps.hysplit.clients.base import (
    HysplitClient,
    HysplitClientError,
    NoaaJobStatus,
    StatusResult,
    SubmitResult,
)
from apps.hysplit.params import TrajectoryParams
from apps.hysplit.synthetic import synthetic_tdump

STATE_TTL_SECONDS = 24 * 3600


class MockHysplitClient(HysplitClient):
    """Simula la READY Web API sin llamar a NOAA.

    Reproduce el ciclo real: la corrida pasa por QUEUED y RUNNING según el
    tiempo transcurrido y termina en COMPLETED (o CRASHED, con la probabilidad
    configurada). La descarga es un zip con un tdump en el formato de HYSPLIT.
    El estado se guarda en la caché (Redis) porque el envío, las consultas y la
    descarga ocurren en tareas distintas.
    """

    simulated = True

    def __init__(
        self,
        queued_seconds: float,
        running_seconds: float,
        failure_rate: float = 0.0,
        clock: Callable[[], float] = time.time,
        rng: Callable[[], float] = random.random,
    ) -> None:
        self.queued_seconds = queued_seconds
        self.running_seconds = running_seconds
        self.failure_rate = failure_rate
        self.clock = clock
        self.rng = rng

    @staticmethod
    def _key(job_uuid: str) -> str:
        return f"hysplit-mock:{job_uuid}"

    def submit_trajectory(self, params: TrajectoryParams) -> SubmitResult:
        job_uuid = str(uuid.uuid4())
        state = {
            "submitted_at": self.clock(),
            "params": params.canonical(),
            "crash": self.rng() < self.failure_rate,
        }
        cache.set(self._key(job_uuid), state, timeout=STATE_TTL_SECONDS)
        return SubmitResult(uuid=job_uuid, daily_counts=None)

    def get_trajectory_status(self, uuid: str) -> StatusResult:
        state = cache.get(self._key(uuid))
        if state is None:
            return StatusResult(uuid=uuid, job_status=NoaaJobStatus.EXPIRED, daily_counts=None)
        elapsed = self.clock() - state["submitted_at"]
        if elapsed < self.queued_seconds:
            status = NoaaJobStatus.QUEUED
        elif elapsed < self.queued_seconds + self.running_seconds:
            status = NoaaJobStatus.RUNNING
        elif state["crash"]:
            status = NoaaJobStatus.CRASHED
        else:
            status = NoaaJobStatus.COMPLETED
        return StatusResult(uuid=uuid, job_status=status, daily_counts=None)

    def download_trajectory(self, uuid: str) -> bytes:
        if self.get_trajectory_status(uuid).job_status != NoaaJobStatus.COMPLETED:
            raise HysplitClientError("La corrida simulada no tiene resultados disponibles.")
        params = TrajectoryParams.from_canonical(cache.get(self._key(uuid))["params"])

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("tdump", synthetic_tdump(params))
            archive.writestr(
                "MESSAGE",
                "Corrida simulada por Air Tracker (HYSPLIT_MODE=mock). "
                "No corresponde a un cálculo de HYSPLIT.\n",
            )
        return buffer.getvalue()
