from rest_framework.throttling import SimpleRateThrottle


class RunCreateRateThrottle(SimpleRateThrottle):
    """Limita las solicitudes de corridas por dirección IP para proteger la cuota de NOAA.

    La tasa se configura con HYSPLIT_RUNS_THROTTLE_RATE. Las solicitudes que se
    resuelven desde la caché también cuentan, porque el límite es por cliente.
    """

    scope = "runs_create"

    def get_cache_key(self, request, view) -> str:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}
