from collections.abc import Callable
from typing import Any

import requests

from apps.hysplit.clients.base import (
    HysplitClient,
    HysplitClientError,
    StatusResult,
    SubmitResult,
    build_trajectory_payload,
    parse_daily_counts,
)
from apps.hysplit.params import TrajectoryParams

AuthHeaders = Callable[[str], dict[str, str]]


class RealHysplitClient(HysplitClient):
    """Cliente de la READY Web API de NOAA (docs/READY_Web_API_User_Guide_v0.7.0.pdf).

    PENDIENTE: la forma de enviar la API key se describe en un documento que
    NOAA entrega al registrarse. Cuando el IDEAM lo tenga, implemente una
    función auth_headers(api_key) -> encabezados y úsela en get_hysplit_client.
    Mientras tanto, cualquier llamada falla con un mensaje explícito y la
    verificación hysplit.E003 impide arrancar con HYSPLIT_MODE=live.
    """

    simulated = False

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout: int,
        auth_headers: AuthHeaders | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout
        self._auth_headers = auth_headers
        self._session = session or requests.Session()

    def _hide_key(self, text: str) -> str:
        return text.replace(self._api_key, "***") if self._api_key else text

    def _request(self, method: str, path: str, accept: str, **kwargs: Any) -> requests.Response:
        if self._auth_headers is None:
            raise HysplitClientError(
                "La autenticación con la READY Web API aún no está implementada "
                "(falta el documento de autenticación de NOAA)."
            )
        headers = {"Accept": accept, **self._auth_headers(self._api_key)}
        try:
            response = self._session.request(
                method, f"{self._base_url}{path}", headers=headers, timeout=self._timeout, **kwargs
            )
        except requests.RequestException as exc:
            message = f"No fue posible conectar con NOAA: {self._hide_key(str(exc))}"
            raise HysplitClientError(message) from None
        if response.status_code != 200:
            raise HysplitClientError(
                f"NOAA respondió con código {response.status_code}: "
                f"{self._hide_key(response.text.strip()[:300])}",
                status_code=response.status_code,
            )
        return response

    def _json(self, response: requests.Response) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError as exc:
            raise HysplitClientError("NOAA devolvió una respuesta que no es JSON.") from exc
        if not isinstance(data, dict):
            raise HysplitClientError("NOAA devolvió una respuesta JSON inesperada.")
        return data

    def submit_trajectory(self, params: TrajectoryParams) -> SubmitResult:
        response = self._request(
            "POST", "/api/v1/traj", "application/json", json=build_trajectory_payload(params)
        )
        data = self._json(response)
        if not data.get("uuid"):
            raise HysplitClientError(f"NOAA no devolvió un UUID: {data.get('message', '')}")
        return SubmitResult(uuid=str(data["uuid"]), daily_counts=parse_daily_counts(data))

    def get_trajectory_status(self, uuid: str) -> StatusResult:
        data = self._json(self._request("GET", f"/api/v1/traj/status/{uuid}", "application/json"))
        if not data.get("jobStatus"):
            raise HysplitClientError("NOAA no informó el estado de la corrida.")
        return StatusResult(
            uuid=uuid,
            job_status=str(data["jobStatus"]).upper(),
            daily_counts=parse_daily_counts(data),
        )

    def download_trajectory(self, uuid: str) -> bytes:
        return self._request("GET", f"/api/v1/traj/download/{uuid}", "application/zip").content
