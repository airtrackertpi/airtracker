"""Compara el tdump guardado de una corrida real con un tdump de la web de READY.

Herramienta de la validación de corridas HYSPLIT con datos reales
(docs/testing-hysplit-runs-api-vs-web/validacion-hysplit.md): recibe el id de
la corrida y el archivo tdump descargado de la web de READY para los mismos
parámetros, y compara nodo a nodo la latitud, longitud, altura AGL y presión
de cada trayectoria.

Uso: python manage.py comparar_tdump <id_corrida> <archivo_tdump_ready>
"""

from math import cos, radians
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.hysplit.models import Run

Nodo = tuple[float, float, float, float, float]  # lat, lon, altura AGL, presión, edad

KM_POR_GRADO = 111.32
DIRECCIONES = {"forward": "proa", "backward": "retro"}


def extraer_puntos(texto: str) -> tuple[dict[tuple[int, str], Nodo], list[str]]:
    """Extrae los nodos de un tdump y su cabecera.

    Los nodos quedan indexados por (trayectoria, "MM-DD HH:MM"). En el tdump
    la columna 1 es el número de trayectoria (una por altura de inicio) y la 2
    la grilla meteorológica; siguen año, mes, día, hora, minuto, hora de
    pronóstico, edad en horas y lat, lon, altura, presión.
    """
    puntos: dict[tuple[int, str], Nodo] = {}
    cabecera: list[str] = []
    for linea in texto.splitlines():
        if linea.strip():
            cabecera.append(linea)
        campos = linea.split()
        if len(campos) == 13 and campos[0].isdigit():
            trayectoria = int(campos[0])
            instante = f"{int(campos[3]):02d}-{int(campos[4]):02d} {int(campos[5]):02d}:00"
            edad = float(campos[8])
            puntos[(trayectoria, instante)] = tuple(float(x) for x in campos[9:13]) + (edad,)
    return puntos, cabecera


def comparar(
    puntos_a: dict[tuple[int, str], Nodo], puntos_b: dict[tuple[int, str], Nodo]
) -> tuple[list[dict], list[tuple[int, str]], list[tuple[int, str]]]:
    """Compara dos listados de nodos.

    Devuelve el resumen por trayectoria (deltas máximos, nodos exactos a 2
    decimales y el nodo peor) y las claves que quedaron sin contraparte en
    cada lado, que se excluyen de la comparación.
    """
    solo_a = sorted(set(puntos_a) - set(puntos_b))
    solo_b = sorted(set(puntos_b) - set(puntos_a))
    comunes = set(puntos_a) & set(puntos_b)
    resumen = []
    for trayectoria in sorted({clave[0] for clave in comunes}):
        claves = sorted(clave for clave in comunes if clave[0] == trayectoria)
        maximos = [max(abs(puntos_a[k][i] - puntos_b[k][i]) for k in claves) for i in range(4)]
        exactos = sum(
            round(puntos_a[k][0], 2) == round(puntos_b[k][0], 2)
            and round(puntos_a[k][1], 2) == round(puntos_b[k][1], 2)
            for k in claves
        )
        peor = max(
            claves, key=lambda k: sum(abs(puntos_a[k][i] - puntos_b[k][i]) for i in (0, 1))
        )
        resumen.append(
            {
                "trayectoria": trayectoria,
                "nodos": len(claves),
                "exactos": exactos,
                "deltas": maximos,
                "peor": peor,
            }
        )
    return resumen, solo_a, solo_b


def grillas_de_cabecera(cabecera: list[str]) -> list[str]:
    """Convierte las líneas de grillas meteorológicas del tdump en texto legible."""
    try:
        cantidad = int(cabecera[0].split()[0])
    except (IndexError, ValueError):
        return []
    grillas = []
    for linea in cabecera[1 : cantidad + 1]:
        campos = linea.split()
        if len(campos) >= 5 and campos[0].isalpha():
            nombre = campos[0]
            anio, mes, dia, hora = (int(x) for x in campos[1:5])
            grillas.append(f"{nombre} {anio + 2000:04d}-{mes:02d}-{dia:02d} {hora:02d}:00 UTC")
    return grillas


class Command(BaseCommand):
    help = (
        "Compara el tdump guardado de una corrida real con el tdump descargado de la web de "
        "READY para los mismos parámetros "
        "(docs/testing-hysplit-runs-api-vs-web/validacion-hysplit.md)."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument("corrida_id", type=int, help="id de la corrida real (Run)")
        parser.add_argument(
            "tdump_ready", type=Path, help="archivo tdump descargado de la web de READY"
        )
        parser.add_argument(
            "--tolerancia",
            type=float,
            default=0.05,
            help="tolerancia en grados por nodo (0.05 por defecto, ≈ 5 km).",
        )

    def handle(self, *args, **options) -> None:
        corrida = Run.objects.filter(simulated=False, pk=options["corrida_id"]).first()
        if corrida is None:
            raise CommandError("No existe una corrida real con ese id.")
        if not corrida.tdump:
            raise CommandError("La corrida no tiene tdump guardado.")
        ruta = options["tdump_ready"]
        if not ruta.exists():
            raise CommandError(f"No se encontró el archivo {ruta}.")
        tolerancia = options["tolerancia"]

        puntos_api, _ = extraer_puntos(corrida.tdump)
        puntos_web, cabecera_web = extraer_puntos(ruta.read_text())

        direccion = DIRECCIONES.get(corrida.direction, corrida.direction)
        origen = f"{corrida.location.y:.2f}, {corrida.location.x:.2f}"
        alturas = ", ".join(f"{h} m" for h in corrida.heights_m)
        self.stdout.write(
            f"Corrida #{corrida.pk} · {direccion} · {corrida.dataset} · "
            f"{corrida.duration_hours} h · origen {origen}"
        )
        self.stdout.write(
            f" inicio {corrida.start_time:%Y-%m-%d %H:%M} UTC · alturas: {alturas} · "
            f"estado: {corrida.get_status_display()}"
        )
        grillas = grillas_de_cabecera(cabecera_web)
        texto_grillas = ", ".join(grillas) if grillas else "no legible en el tdump de READY"
        self.stdout.write(f"Grillas meteorológicas de READY: {texto_grillas}")

        resumen, solo_api, solo_web = comparar(puntos_api, puntos_web)
        total = sum(fila["nodos"] for fila in resumen)
        if total == 0:
            raise CommandError(
                "No hubo nodos comparables entre los dos tdump: no coincide ninguna hora de "
                "ninguna trayectoria. Verifica que el archivo sea el tdump de endpoints de la "
                "MISMA corrida (mismos parámetros) y no otro archivo, por ejemplo el zip de "
                "resultados o el export GIS."
            )
        self.stdout.write(f"Nodos comparados: {total}")
        for lado, claves, puntos in (
            ("la web de READY", solo_web, puntos_web),
            ("Air Tracker", solo_api, puntos_api),
        ):
            for clave in claves:
                edad = puntos[clave][4]
                self.stdout.write(
                    f"  Nodo sin contraparte en {lado}: nivel {clave[0]}, edad {edad:+.0f} h "
                    "(excluido de la comparación)"
                )
        if resumen:
            self.stdout.write("")
            self.stdout.write(
                f"{'Nivel':>9} {'Δ lat máx':>16} {'Δ lon máx':>16} "
                f"{'Δ altura':>9} {'Δ presión':>9} {'Peor nodo':>9}"
            )
            km_lon = KM_POR_GRADO * cos(radians(corrida.location.y))

            def con_km(delta: float, km_por_grado: float) -> str:
                return f"{delta:.4f}° ({delta * km_por_grado:.1f} km)"

            for fila in resumen:
                dlat, dlon, daltura, dpresion = fila["deltas"]
                altura = corrida.heights_m[fila["trayectoria"] - 1]
                edad = puntos_api[fila["peor"]][4]
                self.stdout.write(
                    f"{f'{altura} m':>9} {con_km(dlat, KM_POR_GRADO):>16} "
                    f"{con_km(dlon, km_lon):>16} {f'{daltura:.1f} m':>9} "
                    f"{f'{dpresion:.1f} hPa':>9} {f'{edad:+.0f} h':>9}"
                )

        peor_delta = max((max(fila["deltas"][:2]) for fila in resumen), default=0.0)
        separacion_km = peor_delta * KM_POR_GRADO
        exactos = sum(fila["exactos"] for fila in resumen)
        self.stdout.write("")
        if peor_delta <= tolerancia:
            self.stdout.write(
                self.style.SUCCESS(
                    f"VEREDICTO: la corrida coincide con la web de READY dentro de la tolerancia "
                    f"de {tolerancia}° (≈ {tolerancia * KM_POR_GRADO:.0f} km). "
                    f"Peor separación: {peor_delta:.4f}° (≈ {separacion_km:.1f} km)."
                )
            )
        else:
            self.stdout.write(
                self.style.ERROR(
                    f"VEREDICTO: la corrida queda FUERA de la tolerancia de {tolerancia}° "
                    f"(≈ {tolerancia * KM_POR_GRADO:.0f} km). "
                    f"Peor separación: {peor_delta:.4f}° (≈ {separacion_km:.1f} km)."
                )
            )
        self.stdout.write(
            f"Coincidencia exacta a 2 decimales: {exactos} de {total} nodos comparados."
        )
