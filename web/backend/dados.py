# web/backend/dados.py
"""Leitura e agregacao da serie diaria REAL (INMET, estacao A009 Palmas-TO).

A unica fonte de observacoes e ``dados/processados/serie_diaria.csv``,
produto da agregacao horaria->diaria do pipeline original. Nenhum dado e
simulado: todas as metricas, graficos e agregados derivam deste arquivo.
"""
from __future__ import annotations

import functools
from datetime import timedelta

import numpy as np
import pandas as pd

from . import configuracao as C
from .util import limpar

COLUNAS = ["data"] + C.VARIAVEIS


class ErroPeriodo(ValueError):
    """Periodo invalido informado pelo cliente."""


@functools.lru_cache(maxsize=1)
def serie() -> pd.DataFrame:
    if not C.SERIE_DIARIA.is_file():
        raise FileNotFoundError(
            "Serie diaria nao encontrada. Execute a coleta/preparacao do projeto "
            "ou verifique dados/processados/serie_diaria.csv."
        )
    quadro = pd.read_csv(C.SERIE_DIARIA, parse_dates=["data"])
    faltantes = [coluna for coluna in COLUNAS if coluna not in quadro.columns]
    if faltantes:
        raise ValueError(f"Colunas ausentes na serie diaria: {faltantes}")
    quadro = quadro[COLUNAS].sort_values("data").drop_duplicates("data").reset_index(drop=True)
    return quadro


def limites() -> tuple[str, str]:
    quadro = serie()
    return quadro["data"].min().strftime("%Y-%m-%d"), quadro["data"].max().strftime("%Y-%m-%d")


def validar_periodo(inicio: str | None, fim: str | None) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Valida strings AAAA-MM-DD e garante inicio <= fim."""
    try:
        ini = pd.Timestamp(inicio) if inicio else pd.Timestamp(limites()[0])
        fim_ts = pd.Timestamp(fim) if fim else pd.Timestamp(limites()[1])
    except (ValueError, TypeError) as erro:
        raise ErroPeriodo(f"Data invalida. Use o formato AAAA-MM-DD. Detalhe: {erro}") from erro
    if pd.isna(ini) or pd.isna(fim_ts):
        raise ErroPeriodo("Data invalida. Use o formato AAAA-MM-DD.")
    if ini > fim_ts:
        raise ErroPeriodo("A data inicial nao pode ser posterior a data final.")
    return ini, fim_ts


def filtrar(inicio: str | None, fim: str | None) -> pd.DataFrame:
    ini, fim_ts = validar_periodo(inicio, fim)
    quadro = serie()
    return quadro[(quadro["data"] >= ini) & (quadro["data"] <= fim_ts)].reset_index(drop=True)


def _registros(quadro: pd.DataFrame, coluna_data: str = "data") -> list[dict]:
    saida = []
    for _, linha in quadro.iterrows():
        item = {}
        for coluna in quadro.columns:
            valor = linha[coluna]
            if coluna == coluna_data:
                item[coluna] = (
                    valor.strftime("%Y-%m-%d") if hasattr(valor, "strftime") else str(valor)
                )
            else:
                item[coluna] = None if pd.isna(valor) else float(valor)
        saida.append(item)
    return saida


def resumo(inicio: str | None, fim: str | None) -> dict:
    ini, fim_ts = validar_periodo(inicio, fim)
    recorte = filtrar(ini.strftime("%Y-%m-%d"), fim_ts.strftime("%Y-%m-%d"))
    if recorte.empty:
        return {
            "inicio": ini.strftime("%Y-%m-%d"),
            "fim": fim_ts.strftime("%Y-%m-%d"),
            "dias": 0,
            "aviso": "Nenhuma observacao no periodo selecionado.",
        }
    return {
        "inicio": recorte["data"].min().strftime("%Y-%m-%d"),
        "fim": recorte["data"].max().strftime("%Y-%m-%d"),
        "dias": int(len(recorte)),
        "precipitacao_acumulada_mm": round(float(recorte["precipitacao_mm"].sum()), 2),
        "temperatura_media_c": round(float(recorte["temperatura_c"].mean()), 2),
        "umidade_media_pct": round(float(recorte["umidade_pct"].mean()), 2),
        "pressao_media_mb": round(float(recorte["pressao_mb"].mean()), 2),
        "vento_medio_ms": round(float(recorte["vento_ms"].mean()), 2),
        "dias_com_chuva": int((recorte["precipitacao_mm"] >= 1.0).sum()),
    }


def mensal(inicio: str | None, fim: str | None) -> list[dict]:
    recorte = filtrar(inicio, fim)
    if recorte.empty:
        return []
    base = recorte.copy()
    base["mes"] = base["data"].dt.to_period("M").astype(str)
    agrupado = base.groupby("mes", as_index=False).agg(
        precipitacao_mm=("precipitacao_mm", "sum"),
        temperatura_c=("temperatura_c", "mean"),
        umidade_pct=("umidade_pct", "mean"),
        pressao_mb=("pressao_mb", "mean"),
        vento_ms=("vento_ms", "mean"),
    )
    return _registros(agrupado, coluna_data="mes")


def correlacao(inicio: str | None, fim: str | None) -> dict:
    recorte = filtrar(inicio, fim)
    if len(recorte) < 2:
        return {
            "labels": C.VARIAVEIS,
            "matriz": [],
            "aviso": "Dados insuficientes para calcular correlacao no periodo.",
        }
    matriz = recorte[C.VARIAVEIS].corr().fillna(0.0)
    return {
        "labels": C.VARIAVEIS,
        "rotulos": [C.ROTULOS[c] for c in C.VARIAVEIS],
        "matriz": [[float(v) for v in linha] for linha in matriz.to_numpy()],
    }


def historico(inicio: str | None, fim: str | None) -> dict:
    ini, fim_ts = validar_periodo(inicio, fim)
    si, sf = ini.strftime("%Y-%m-%d"), fim_ts.strftime("%Y-%m-%d")
    diaria = _registros(filtrar(si, sf))
    return limpar(
        {
            "periodo": {"inicio": si, "fim": sf},
            "disponivel": {"inicio": limites()[0], "fim": limites()[1]},
            "diaria": diaria,
            "mensal": mensal(si, sf),
            "correlacao": correlacao(si, sf),
            "aviso": None if diaria else "Nenhuma observacao no periodo selecionado.",
        }
    )


def ultima_data() -> pd.Timestamp:
    return serie()["data"].max()


def proxima_data() -> pd.Timestamp:
    return ultima_data() + timedelta(days=1)


def janela_recente(janela: int) -> pd.DataFrame:
    """Ultimos ``janela`` dias reais, usados como historico da previsao."""
    quadro = serie()
    return quadro.tail(janela).reset_index(drop=True)
