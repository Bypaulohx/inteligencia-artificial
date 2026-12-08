# web/backend/open_meteo.py
"""Integracao independente com a API Open-Meteo (tempo real / previsao).

Modulo autonomo: nao altera ``src/``, os modelos treinados nem os resultados
historicos. Responsabilidades:

- Consulta HTTP ( urllib, sem dependencias novas ) com timeout;
- Conversao do JSON para o vocabulario do projeto;
- Validacao da estrutura recebida;
- Cache em memoria com TTL + registro do horario da ultima atualizacao;
- Busca de localidades (geocoding);
- Degradacao graciosa: falhas viram mensagens genericas, NUNCA erros internos
  e NUNCA dados ficticios.

Documentacao: https://open-meteo.com/en/docs
"""
from __future__ import annotations

import json
import logging
import math
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from . import configuracao as C

registro = logging.getLogger("open_meteo")

BASE_URL = "https://api.open-meteo.com/v1/forecast"
GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FONTE = "Open-Meteo (api.open-meteo.com/v1/forecast)"
FUSO = "America/Sao_Paulo"

PALMAS = {"nome": "Palmas, TO", "latitude": -10.2491, "longitude": -48.3243}

CURRENT = (
    "temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,precipitation"
)
HOURLY = (
    "temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,"
    "precipitation,precipitation_probability"
)
DAILY = (
    "precipitation_sum,precipitation_probability_max,"
    "temperature_2m_max,temperature_2m_min"
)

TTL_CACHE = 15 * 60          # segundos: evita requisicoes excessivas
TTL_GEO = 6 * 60 * 60       # geocoding muda pouco
TEMPO_LIMITE = 8.0          # segundos
DIAS_PREVISAO = 8           # hoje + 7 proximos dias
HORAS_PREVISAO = 48
DIAS_PASSADO = 14           # para o cenario experimental (somente passado)

AVISO_INDISPONIVEL = (
    "Nao foi possivel obter os dados meteorologicos no momento. "
    "Tente novamente em alguns instantes."
)
AVISO_CACHE = (
    "O servico meteorologico esta indisponivel. Exibindo os ultimos dados "
    "reais obtidos (cache), que podem estar desatualizados."
)

UNIDADES = {
    "temperatura_c": "°C",
    "umidade_pct": "%",
    "pressao_mb": "hPa (≈ mb)",
    "vento_ms": "m/s (wind_speed_unit=ms)",
    "precipitacao_mm": "mm",
    "probabilidade_chuva_pct": "%",
}

ESTADO_ARQUIVO = C.RUNTIME / "estado_tempo_real.json"


class ErroOpenMeteo(Exception):
    """Base dos erros tratados desta integracao."""


class DadosInvalidos(ErroOpenMeteo):
    """Resposta da API fora do formato esperado."""


# ---------------------------------------------------------------------------
# relogio local (America/Sao_Paulo = UTC-3, sem DST desde 2019)
# ---------------------------------------------------------------------------
def _fuso_local():
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(FUSO)
    except Exception:  # Windows sem base tzdata: fallback equivalente
        return timezone(timedelta(hours=-3))


def _agora_local() -> str:
    return datetime.now(_fuso_local()).isoformat(timespec="seconds")


def _hoje_local() -> str:
    return datetime.now(_fuso_local()).strftime("%Y-%m-%d")


def _num(valor):
    """Converte para float finito; ausencia/NaN vira None (nunca inventa valor)."""
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return numero if math.isfinite(numero) else None


# ---------------------------------------------------------------------------
# cache + registro da ultima atualizacao
# ---------------------------------------------------------------------------
class CacheMeteorologico:
    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._itens: dict[tuple, tuple[float, object]] = {}
        self.ultima_atualizacao: str | None = None
        self.ultima_falha: str | None = None
        self.total_consultas = 0

    def obter(self, chave, ttl: float, forcar: bool = False):
        with self._trava:
            if forcar:
                return None
            item = self._itens.get(chave)
            if item and (time.monotonic() - item[0]) < ttl:
                return item[1]
            return None

    def antigo(self, chave):
        with self._trava:
            item = self._itens.get(chave)
            return item[1] if item else None

    def guardar(self, chave, valor, registrar: bool = True) -> None:
        with self._trava:
            self._itens[chave] = (time.monotonic(), valor)
            if registrar:
                self.ultima_atualizacao = _agora_local()
                self.total_consultas += 1
        if registrar:
            _persistir_estado(self.estado())

    def registrar_falha(self) -> None:
        with self._trava:
            self.ultima_falha = _agora_local()

    def estado(self) -> dict:
        with self._trava:
            return {
                "ultima_atualizacao": self.ultima_atualizacao,
                "ultima_falha": self.ultima_falha,
                "total_consultas": self.total_consultas,
                "ttl_cache_s": TTL_CACHE,
                "fonte": FONTE,
                "fuso_horario": FUSO,
                "localidade_padrao": PALMAS["nome"],
            }


CACHE = CacheMeteorologico()


def _persistir_estado(estado: dict) -> None:
    """Registro duravel em web/runtime (isolado); falha silenciosa."""
    try:
        C.RUNTIME.mkdir(parents=True, exist_ok=True)
        ESTADO_ARQUIVO.write_text(
            json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError:
        pass


def limpar_cache() -> None:
    with CACHE._trava:
        CACHE._itens.clear()


# ---------------------------------------------------------------------------
# HTTP (ponto unico de mock nos testes)
# ---------------------------------------------------------------------------
def _requisitar(url: str, tempo_limite: float = TEMPO_LIMITE):
    requisicao = urllib.request.Request(
        url,
        headers={
            "User-Agent": "pluvia-ia/1.0 (pesquisa academica local)",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(requisicao, timeout=tempo_limite) as resposta:
        return json.loads(resposta.read().decode("utf-8"))


def montar_url(lat: float, lon: float, modo: str = "previsao") -> str:
    parametros = {
        "latitude": f"{float(lat):.4f}",
        "longitude": f"{float(lon):.4f}",
        "current": CURRENT,
        "hourly": HOURLY,
        "daily": DAILY,
        "timezone": FUSO,
        # INMET usa m/s; o padrao da Open-Meteo e km/h
        "wind_speed_unit": "ms",
    }
    if modo == "passado":
        parametros["past_days"] = DIAS_PASSADO
        parametros["forecast_days"] = 1
    else:
        parametros["forecast_days"] = DIAS_PREVISAO
        parametros["forecast_hours"] = HORAS_PREVISAO
    return BASE_URL + "?" + urllib.parse.urlencode(parametros)


def _url_geocoding(nome: str) -> str:
    return GEO_URL + "?" + urllib.parse.urlencode(
        {"name": nome, "count": 6, "language": "pt", "format": "json"}
    )


# ---------------------------------------------------------------------------
# validacao e conversao
# ---------------------------------------------------------------------------
def validar(bruto: object) -> bool:
    """Garante que a resposta tem a estrutura minima esperada."""
    if not isinstance(bruto, dict):
        raise DadosInvalidos("Resposta nao e um objeto JSON.")
    for bloco in ("current", "hourly", "daily"):
        if not isinstance(bruto.get(bloco), dict):
            raise DadosInvalidos(f"Bloco '{bloco}' ausente.")

    horaria, diaria, atual = bruto["hourly"], bruto["daily"], bruto["current"]
    tempos_h, tempos_d = horaria.get("time"), diaria.get("time")
    if not isinstance(tempos_h, list) or not tempos_h:
        raise DadosInvalidos("Serie horaria vazia.")
    if not isinstance(tempos_d, list) or not tempos_d:
        raise DadosInvalidos("Serie diaria vazia.")

    for campo in (
        "temperature_2m", "relative_humidity_2m", "surface_pressure",
        "wind_speed_10m", "precipitation", "precipitation_probability",
    ):
        valores = horaria.get(campo)
        if not isinstance(valores, list) or len(valores) != len(tempos_h):
            raise DadosInvalidos(f"Coluna horaria '{campo}' invalida.")
    for campo in (
        "precipitation_sum", "precipitation_probability_max",
        "temperature_2m_max", "temperature_2m_min",
    ):
        valores = diaria.get(campo)
        if not isinstance(valores, list) or len(valores) != len(tempos_d):
            raise DadosInvalidos(f"Coluna diaria '{campo}' invalida.")
    for campo in (
        "temperature_2m", "relative_humidity_2m", "surface_pressure",
        "wind_speed_10m", "precipitation",
    ):
        if campo not in atual:
            raise DadosInvalidos(f"Condicao atual '{campo}' ausente.")
    return True


def _indice_hora(tempos: list, alvo: str):
    if not tempos:
        return None
    chave = str(alvo)[:13]  # AAAA-MM-DDTHH
    for i, t in enumerate(tempos):
        if str(t)[:13] == chave:
            return i
    for i, t in enumerate(tempos):
        if str(t)[:13] >= chave:
            return i
    return 0


def converter(bruto: dict, lat: float, lon: float) -> dict:
    atual, horaria, diaria = bruto["current"], bruto["hourly"], bruto["daily"]
    idx = _indice_hora(horaria["time"], str(atual.get("time", "")))
    probabilidade_atual = (
        _num(horaria["precipitation_probability"][idx]) if idx is not None else None
    )

    condicao_atual = {
        "horario": str(atual.get("time", "")),
        "temperatura_c": _num(atual.get("temperature_2m")),
        "umidade_pct": _num(atual.get("relative_humidity_2m")),
        "pressao_mb": _num(atual.get("surface_pressure")),
        "vento_ms": _num(atual.get("wind_speed_10m")),
        "precipitacao_mm": _num(atual.get("precipitation")),
        "probabilidade_chuva_pct": probabilidade_atual,
    }

    serie_horaria = [
        {
            "horario": str(t),
            "temperatura_c": _num(horaria["temperature_2m"][i]),
            "umidade_pct": _num(horaria["relative_humidity_2m"][i]),
            "pressao_mb": _num(horaria["surface_pressure"][i]),
            "vento_ms": _num(horaria["wind_speed_10m"][i]),
            "precipitacao_mm": _num(horaria["precipitation"][i]),
            "probabilidade_chuva_pct": _num(horaria["precipitation_probability"][i]),
        }
        for i, t in enumerate(horaria["time"])
    ]

    serie_diaria = [
        {
            "data": str(t)[:10],
            "precipitacao_mm": _num(diaria["precipitation_sum"][i]),
            "probabilidade_chuva_pct": _num(diaria["precipitation_probability_max"][i]),
            "temperatura_max_c": _num(diaria["temperature_2m_max"][i]),
            "temperatura_min_c": _num(diaria["temperature_2m_min"][i]),
        }
        for i, t in enumerate(diaria["time"])
    ]

    return {
        "localidade": {
            "latitude": float(lat),
            "longitude": float(lon),
            "fuso_horario": bruto.get("timezone", FUSO),
            "elevacao_m": _num(bruto.get("elevation")),
        },
        "atual": condicao_atual,
        "horaria": serie_horaria,
        "diaria": serie_diaria,
        "unidades": dict(UNIDADES),
    }


def _envelope(dados, *, em_cache: bool, desatualizado: bool, aviso=None) -> dict:
    return {
        "disponivel": True,
        "em_cache": em_cache,
        "desatualizado": desatualizado,
        "ultima_atualizacao": CACHE.ultima_atualizacao,
        "consultado_em": _agora_local(),
        "fonte": FONTE,
        "aviso": aviso,
        "dados": dados,
    }


def _indisponivel() -> dict:
    return {
        "disponivel": False,
        "em_cache": False,
        "desatualizado": False,
        "ultima_atualizacao": CACHE.ultima_atualizacao,
        "consultado_em": _agora_local(),
        "fonte": FONTE,
        "aviso": AVISO_INDISPONIVEL,
        "dados": None,
    }


def _chave(lat, lon, modo: str) -> tuple:
    return (round(float(lat), 4), round(float(lon), 4), modo)


def consultar(lat: float, lon: float, forcar: bool = False, modo: str = "previsao") -> dict:
    """Consulta com cache e degradacao graciosa. Nunca levanta erro ao cliente."""
    chave = _chave(lat, lon, modo)
    em_cache = CACHE.obter(chave, TTL_CACHE, forcar=forcar)
    if em_cache is not None:
        return _envelope(em_cache, em_cache=True, desatualizado=False)

    try:
        bruto = _requisitar(montar_url(lat, lon, modo), TEMPO_LIMITE)
        validar(bruto)
        dados = converter(bruto, lat, lon)
        CACHE.guardar(chave, dados)
        return _envelope(dados, em_cache=False, desatualizado=False)
    except Exception as erro:
        # Detalhe fica APENAS no log interno; o cliente recebe mensagem generica.
        registro.warning("Falha na consulta Open-Meteo (%s): %s", type(erro).__name__, erro)
        CACHE.registrar_falha()
        antigo = CACHE.antigo(chave)
        if antigo is not None:
            return _envelope(antigo, em_cache=True, desatualizado=True, aviso=AVISO_CACHE)
        return _indisponivel()


def buscar_cidades(nome: str) -> dict:
    nome = (nome or "").strip()
    if len(nome) < 2:
        return {"disponivel": False, "resultados": [], "aviso": "Informe ao menos 2 caracteres."}
    chave = ("geo", nome.casefold())
    em_cache = CACHE.obter(chave, TTL_GEO)
    if em_cache is not None:
        return em_cache
    try:
        bruto = _requisitar(_url_geocoding(nome), TEMPO_LIMITE)
        brutos = bruto.get("results", []) if isinstance(bruto, dict) else []
        resultados = [
            {
                "nome": item.get("name"),
                "regiao": item.get("admin1") or "",
                "pais": item.get("country") or "",
                "latitude": _num(item.get("latitude")),
                "longitude": _num(item.get("longitude")),
            }
            for item in brutos
            if item.get("latitude") is not None and item.get("longitude") is not None
        ]
        doc = {
            "disponivel": True,
            "resultados": resultados,
            "aviso": None if resultados else "Nenhuma localidade encontrada.",
        }
        CACHE.guardar(chave, doc, registrar=False)
        return doc
    except Exception as erro:
        registro.warning("Falha no geocoding Open-Meteo: %s", erro)
        return {"disponivel": False, "resultados": [], "aviso": AVISO_INDISPONIVEL}


def primeira_localidade(nome: str):
    doc = buscar_cidades(nome)
    resultados = doc.get("resultados") or []
    return resultados[0] if resultados else None


def ultimo_em_cache(modo: str = "previsao"):
    """Ultimo payload em cache (sem disparar nova requisicao)."""
    with CACHE._trava:
        for chave, (_instante, valor) in CACHE._itens.items():
            if isinstance(chave, tuple) and len(chave) == 3 and chave[2] == modo:
                return valor
    return None


def estado() -> dict:
    return CACHE.estado()
