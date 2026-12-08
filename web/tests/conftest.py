# web/tests/conftest.py
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


# ---------------------------------------------------------------------------
# Fixtures para a integracao Open-Meteo (respostas simuladas, SEM internet)
# ---------------------------------------------------------------------------
import pytest  # noqa: E402


@pytest.fixture
def fabricar_payload():
    """Monta um JSON identico ao da Open-Meteo, com dias passados + previsao."""
    import math
    from datetime import datetime, timedelta

    from web.backend import open_meteo as om

    def _fabricar(dias_passado=14, dias_previsao=8):
        hoje = datetime.strptime(om._hoje_local(), "%Y-%m-%d")
        inicio = hoje - timedelta(days=dias_passado)
        total = dias_passado + dias_previsao
        tempos_h = []
        for d in range(total):
            dia = (inicio + timedelta(days=d)).strftime("%Y-%m-%d")
            tempos_h.extend(f"{dia}T{h:02d}:00" for h in range(24))
        tempos_d = [
            (inicio + timedelta(days=d)).strftime("%Y-%m-%d") for d in range(total)
        ]
        n = len(tempos_h)

        def serie(fn):
            return [round(fn(i), 3) for i in range(n)]

        return {
            "latitude": -10.2491,
            "longitude": -48.3243,
            "elevation": 280.0,
            "timezone": "America/Sao_Paulo",
            "utc_offset_seconds": -10800,
            "current": {
                "time": hoje.strftime("%Y-%m-%d") + "T14:00",
                "temperature_2m": 29.4,
                "relative_humidity_2m": 63.0,
                "surface_pressure": 979.2,
                "wind_speed_10m": 1.8,
                "precipitation": 0.0,
            },
            "hourly": {
                "time": tempos_h,
                "temperature_2m": serie(lambda i: 27 + 3 * math.sin(i / 24)),
                "relative_humidity_2m": serie(lambda i: 60 + 8 * math.cos(i / 24)),
                "surface_pressure": serie(lambda i: 979 + 0.6 * math.sin(i / 48)),
                "wind_speed_10m": serie(lambda i: 1.5 + 0.4 * (i % 7)),
                "precipitation": [0.4 if i % 24 == 12 else 0.0 for i in range(n)],
                "precipitation_probability": [20 + (i % 60) for i in range(n)],
            },
            "daily": {
                "time": tempos_d,
                "precipitation_sum": [0.4 if d % 3 == 0 else 0.0 for d in range(total)],
                "precipitation_probability_max": [30 + (d % 5) * 10 for d in range(total)],
                "temperature_2m_max": [32.0 + d % 3 for d in range(total)],
                "temperature_2m_min": [22.0 + d % 2 for d in range(total)],
            },
        }

    return _fabricar


@pytest.fixture
def payload_valido(fabricar_payload):
    return fabricar_payload()


@pytest.fixture
def payload_geocoding():
    return {
        "results": [
            {
                "name": "Palmas",
                "admin1": "Tocantins",
                "country": "Brasil",
                "latitude": -10.2491,
                "longitude": -48.3243,
            },
            {
                "name": "Palmas",
                "admin1": "Paraná",
                "country": "Brasil",
                "latitude": -26.4833,
                "longitude": -52.0,
            },
        ]
    }
