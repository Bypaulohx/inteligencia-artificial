# web/backend/previsao.py
"""Previsao do proximo dia e comparacao observado x previsto.

Todas as previsoes sao calculadas a partir de observacoes REAIS e, quando
existem, de modelos realmente treinados. Nenhum valor e inventado: se um
modelo nao foi treinado, isso e sinalizado explicitamente.
"""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from . import configuracao as C
from . import dados
from .util import limpar


def carregar_bundle() -> dict | None:
    """Carrega modelos treinados em disco. Retorna None se nao houver."""
    if not C.METADATA.is_file():
        return None
    meta = json.loads(C.METADATA.read_text(encoding="utf-8"))
    bundle: dict = {
        "meta": meta,
        "modelos": {},
        "disponivel": False,
        "erro": None,
    }
    try:
        import joblib
        import torch
        from src import rede_lstm

        bundle["modelos"]["regressao_linear"] = joblib.load(C.MODELOS_DIR / "linear.joblib")
        bundle["modelos"]["dense"] = joblib.load(C.MODELOS_DIR / "dense.joblib")
        bundle["modelos"]["mlp"] = joblib.load(C.MODELOS_DIR / "mlp.joblib")

        cfg_lstm = meta["modelos"]["lstm"]
        # 5 variaveis meteorologicas + 2 features de calendario = 7 entradas
        rede = rede_lstm.RedeLSTM(7, int(cfg_lstm["unidades"]))
        estado_dict = torch.load(
            C.MODELOS_DIR / "lstm.pt", map_location="cpu", weights_only=True
        )
        rede.load_state_dict(estado_dict)
        rede.eval()
        bundle["modelos"]["lstm"] = rede

        bundle["media"] = np.asarray(meta["media_treino"], dtype=float)
        bundle["desvio"] = np.asarray(meta["desvio_treino"], dtype=float)
        bundle["disponivel"] = True
    except Exception as erro:  # dependencia ausente, arquivo corrompido, etc.
        bundle["erro"] = f"Modelos treinados indisponiveis: {erro}"
    return bundle


def _calendario(alvo: pd.Timestamp) -> np.ndarray:
    doy = float(alvo.day_of_year)
    return np.array(
        [[math.sin(2 * math.pi * doy / 366.0), math.cos(2 * math.pi * doy / 366.0)]],
        dtype=float,
    )


def _climatologia_real(alvo: pd.Timestamp) -> float:
    """Media mensal de precipitacao calculada SOBRE o periodo de treino real."""
    from src import preparacao

    cfg = preparacao.carregar_configuracao()
    limite = pd.Timestamp(cfg["periodo"]["treino_fim"])
    quadro = dados.serie()
    treino = quadro[quadro["data"] <= limite]
    do_mes = treino[treino["data"].dt.month == int(alvo.month)]["precipitacao_mm"]
    if len(do_mes):
        return float(do_mes.mean())
    return float(treino["precipitacao_mm"].mean()) if len(treino) else 0.0


def prever_proximo_dia(bundle: dict | None) -> dict:
    """Previsao para o dia seguinte ao ultimo registro da serie real."""
    from src import rede_lstm, regressao_linear, rede_mlp

    quadro = dados.serie()
    alvo = dados.proxima_data()
    calendario = _calendario(alvo)

    por_modelo: dict[str, dict] = {}
    # Baselines: sempre disponiveis, calculados de dados reais.
    por_modelo["persistencia"] = {
        "mm": float(max(quadro["precipitacao_mm"].iloc[-1], 0.0)),
        "treinado": True,
        "janela": None,
        "tipo": "baseline",
    }
    por_modelo["climatologia_mensal"] = {
        "mm": float(max(_climatologia_real(alvo), 0.0)),
        "treinado": True,
        "janela": None,
        "tipo": "baseline",
    }

    modelos_nn = ("regressao_linear", "dense", "mlp", "lstm")
    if bundle and bundle.get("disponivel"):
        janela_recente = quadro.tail(C.JANELA_MAXIMA)
        for nome in modelos_nn:
            cfg = bundle["meta"]["modelos"].get(nome)
            if not cfg:
                continue
            janela = int(cfg["janela"])
            janela_df = janela_recente.tail(janela)
            if len(janela_df) < janela:
                continue
            bruta = janela_df[C.VARIAVEIS].to_numpy(dtype=float)  # (janela, 5)
            escalada = (bruta - bundle["media"]) / bundle["desvio"]
            x = escalada[None, :, :]  # (1, janela, 5)
            modelo = bundle["modelos"].get(nome)
            if modelo is None:
                continue
            if nome == "lstm":
                bruto = rede_lstm.prever(modelo, x, calendario)
            elif nome == "regressao_linear":
                bruto = regressao_linear.prever(modelo, x, calendario)
            else:
                bruto = rede_mlp.prever(modelo, x, calendario)
            valor = float(np.maximum(np.asarray(bruto, dtype=float).reshape(-1)[0], 0.0))
            por_modelo[nome] = {
                "mm": valor,
                "treinado": True,
                "janela": janela,
                "tipo": "rede_neural" if nome != "regressao_linear" else "linear",
            }
    else:
        for nome in modelos_nn:
            por_modelo[nome] = {
                "mm": None,
                "treinado": False,
                "janela": None,
                "tipo": "indisponivel",
            }

    historico = dados._registros(dados.janela_recente(C.JANELA_MAXIMA))
    return {"alvo": alvo, "por_modelo": por_modelo, "historico": historico}


def montar_previsao(estado) -> dict:
    metricas = estado.metricas or {}
    geral = metricas.get("geral", [])
    melhor = min(geral, key=lambda item: item.get("rmse", float("inf"))) if geral else None
    nome_melhor = melhor["modelo"] if melhor else None

    bruto = prever_proximo_dia(estado.bundle)
    por_modelo = limpar(bruto["por_modelo"])
    alvo = bruto["alvo"]
    estimativa = por_modelo.get(nome_melhor, {}).get("mm") if nome_melhor else None

    avisos = []
    if not estado.bundle or not estado.bundle.get("disponivel"):
        avisos.append(
            "Modelos de aprendizado ainda nao foram treinados nesta instalacao. "
            "Apenas os baselines (persistencia e climatologia) estao disponiveis. "
            "Use a aba Treinamento para treinar os modelos."
        )
    if not estado.previsoes_teste:
        avisos.append(
            "A comparacao observado x previsto no conjunto de teste ainda nao "
            "esta disponivel; execute um treinamento para gera-la."
        )

    comparacao = estado.previsoes_teste or {"disponivel": False, "aviso": "Indisponivel."}

    return limpar(
        {
            "data_prevista": alvo.strftime("%Y-%m-%d"),
            "ultima_observacao": dados.ultima_data().strftime("%Y-%m-%d"),
            "melhor_modelo": nome_melhor,
            "melhor_modelo_rotulo": C.NOMES_MODELOS.get(nome_melhor, nome_melhor),
            "melhor_rmse": melhor.get("rmse") if melhor else None,
            "estimativa_mm": estimativa,
            "por_modelo": por_modelo,
            "modelos_treinados": bool(estado.bundle and estado.bundle.get("disponivel")),
            "historico_utilizado": limpar(bruto["historico"]),
            "janela_maxima": C.JANELA_MAXIMA,
            "comparacao_teste": comparacao,
            "avisos": avisos,
        }
    )
