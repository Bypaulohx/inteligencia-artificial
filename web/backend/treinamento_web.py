# web/backend/treinamento_web.py
"""Pipeline de treinamento do sistema web.

Reaproveita integralmente a metodologia e os modulos do projeto original
(``src``): preparacao cronologica, escala ajustada APENAS no treino,
baselines, regressao linear, Dense, MLP e LSTM, janelas de 7 e 14 dias,
selecao por RMSE de validacao e avaliacao final no conjunto de teste.

Diferenca em relacao a ``src/treinamento.py``: os exemplos sao reconstruidos
a partir de ``dados/processados/serie_diaria.csv`` (dados reais ja agregados),
pois os CSVs horarios brutos nao acompanham o repositorio. Nenhum dado e
simulado e o conjunto de teste e usado somente na avaliacao final.

Todos os artefatos sao gravados em ``web/runtime`` (novos arquivos); nenhum
arquivo existente do projeto e alterado.
"""
from __future__ import annotations

import json
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
import torch

from src import (
    preparacao,
    rede_lstm,
    rede_mlp,
    referencias,
    regressao_linear,
)
from src.metricas import calcular_metricas, habilidade, raiz_erro_quadratico

from . import configuracao as C
from . import dados, modelo_dense
from .util import limpar


def construir_partes() -> tuple[dict, object, dict]:
    """Reconstrui treino/validacao/teste a partir da serie diaria real."""
    cfg = preparacao.carregar_configuracao()
    quadro = pd.read_csv(C.SERIE_DIARIA, parse_dates=["data"])
    for coluna in C.VARIAVEIS:
        if coluna not in quadro.columns:
            raise ValueError(f"Coluna ausente na serie diaria: {coluna}")
    exemplos = preparacao.construir_exemplos(quadro, C.JANELA_MAXIMA)
    # valor bruto (nao escalado) do dia anterior, para o baseline de persistencia
    exemplos["precipitacao_anterior"] = exemplos["entradas"][:, -1, 0].copy()
    partes = preparacao.dividir_cronologicamente(exemplos, cfg)
    partes, escala = preparacao.ajustar_escala(partes)  # fit SOMENTE no treino
    return partes, escala, cfg


def _recortar(parte: dict, janela: int) -> dict:
    nova = dict(parte)
    nova["entradas"] = parte["entradas"][:, -janela:, :]
    return nova


def _registrar(nome: str, real, previsto, base_p: float, base_c: float) -> dict:
    linha = calcular_metricas(real, previsto)
    linha["habilidade_persistencia"] = habilidade(linha["rmse"], base_p)
    linha["habilidade_climatologia"] = habilidade(linha["rmse"], base_c)
    linha["modelo"] = nome
    linha["rotulo"] = C.NOMES_MODELOS.get(nome, nome)
    return linha


def executar() -> dict:
    np.random.seed(C.SEMENTE)
    torch.manual_seed(C.SEMENTE)

    C.MODELOS_DIR.mkdir(parents=True, exist_ok=True)
    C.RUNTIME.mkdir(parents=True, exist_ok=True)

    partes, escala, _cfg = construir_partes()
    real_teste = partes["teste"]["alvos"]

    # ---- baselines (sem treinamento) ----------------------------------
    previsoes: dict[str, np.ndarray] = {
        "persistencia": referencias.persistencia(partes["teste"]["precipitacao_anterior"]),
        "climatologia_mensal": referencias.climatologia_mensal(
            partes["treino"]["datas"],
            partes["treino"]["alvos"],
            partes["teste"]["datas"],
        ),
    }
    base_p = raiz_erro_quadratico(real_teste, previsoes["persistencia"])
    base_c = raiz_erro_quadratico(real_teste, previsoes["climatologia_mensal"])
    resultados = [
        _registrar(nome, real_teste, previsto, base_p, base_c)
        for nome, previsto in previsoes.items()
    ]
    configs: dict[str, dict] = {}

    # ---- Regressao Linear ----------------------------------------------
    melhor = None
    for janela in C.JANELAS:
        rec = {n: _recortar(p, janela) for n, p in partes.items()}
        modelo = regressao_linear.treinar(
            rec["treino"]["entradas"], rec["treino"]["calendario"], rec["treino"]["alvos"]
        )
        rmse_val = raiz_erro_quadratico(
            rec["validacao"]["alvos"],
            regressao_linear.prever(
                modelo, rec["validacao"]["entradas"], rec["validacao"]["calendario"]
            ),
        )
        if melhor is None or rmse_val < melhor["rmse"]:
            melhor = {"janela": janela, "rmse": rmse_val, "modelo": modelo, "rec": rec}
    joblib.dump(melhor["modelo"], C.MODELOS_DIR / "linear.joblib")
    previsoes["regressao_linear"] = regressao_linear.prever(
        melhor["modelo"],
        melhor["rec"]["teste"]["entradas"],
        melhor["rec"]["teste"]["calendario"],
    )
    linha = _registrar("regressao_linear", real_teste, previsoes["regressao_linear"], base_p, base_c)
    linha.update({"janela": melhor["janela"], "rmse_validacao": melhor["rmse"]})
    resultados.append(linha)
    configs["regressao_linear"] = {"janela": melhor["janela"]}

    # ---- Dense (1 camada oculta) e MLP (2 camadas) ----------------------
    for familia, opcoes, arquivo, modulo in (
        ("dense", C.CAMADAS_DENSE, "dense.joblib", modelo_dense),
        ("mlp", C.CAMADAS_MLP, "mlp.joblib", rede_mlp),
    ):
        melhor = None
        for janela in C.JANELAS:
            rec = {n: _recortar(p, janela) for n, p in partes.items()}
            for camadas in opcoes:
                modelo, info = modulo.treinar(
                    rec["treino"]["entradas"],
                    rec["treino"]["calendario"],
                    rec["treino"]["alvos"],
                    rec["validacao"]["entradas"],
                    rec["validacao"]["calendario"],
                    rec["validacao"]["alvos"],
                    camadas=camadas,
                    semente=C.SEMENTE,
                )
                rmse_val = info["rmse_validacao"]
                if melhor is None or rmse_val < melhor["rmse"]:
                    melhor = {
                        "janela": janela,
                        "camadas": list(camadas),
                        "epocas": info["epocas"],
                        "rmse": rmse_val,
                        "modelo": modelo,
                        "rec": rec,
                    }
        joblib.dump(melhor["modelo"], C.MODELOS_DIR / arquivo)
        previsoes[familia] = modulo.prever(
            melhor["modelo"],
            melhor["rec"]["teste"]["entradas"],
            melhor["rec"]["teste"]["calendario"],
        )
        linha = _registrar(familia, real_teste, previsoes[familia], base_p, base_c)
        linha.update(
            {
                "janela": melhor["janela"],
                "camadas": melhor["camadas"],
                "epocas": melhor["epocas"],
                "rmse_validacao": melhor["rmse"],
            }
        )
        resultados.append(linha)
        configs[familia] = {"janela": melhor["janela"], "camadas": melhor["camadas"]}

    # ---- LSTM -----------------------------------------------------------
    melhor = None
    for janela in C.JANELAS:
        rec = {n: _recortar(p, janela) for n, p in partes.items()}
        for unidades in C.UNIDADES_LSTM:
            modelo, info = rede_lstm.treinar(
                rec["treino"]["entradas"],
                rec["treino"]["calendario"],
                rec["treino"]["alvos"],
                rec["validacao"]["entradas"],
                rec["validacao"]["calendario"],
                rec["validacao"]["alvos"],
                unidades=unidades,
                semente=C.SEMENTE,
            )
            rmse_val = info["rmse_validacao"]
            if melhor is None or rmse_val < melhor["rmse"]:
                melhor = {
                    "janela": janela,
                    "unidades": unidades,
                    "epocas": info["epocas_executadas"],
                    "rmse": rmse_val,
                    "modelo": modelo,
                    "rec": rec,
                }
    torch.save(melhor["modelo"].state_dict(), C.MODELOS_DIR / "lstm.pt")
    previsoes["lstm"] = rede_lstm.prever(
        melhor["modelo"],
        melhor["rec"]["teste"]["entradas"],
        melhor["rec"]["teste"]["calendario"],
    )
    linha = _registrar("lstm", real_teste, previsoes["lstm"], base_p, base_c)
    linha.update(
        {
            "janela": melhor["janela"],
            "unidades": melhor["unidades"],
            "epocas": melhor["epocas"],
            "rmse_validacao": melhor["rmse"],
        }
    )
    resultados.append(linha)
    configs["lstm"] = {"janela": melhor["janela"], "unidades": melhor["unidades"]}

    # ---- metricas por recorte sazonal (seca / chuvas) -------------------
    meses = np.array([int(str(d)[5:7]) for d in partes["teste"]["datas"]])
    estacoes = {
        "maio_a_setembro": (meses >= 5) & (meses <= 9),
        "marco_abril_outubro_novembro": (meses <= 4) | (meses >= 10),
    }
    por_recorte = []
    for nome, previsto in previsoes.items():
        for estacao, mascara in estacoes.items():
            linha = calcular_metricas(real_teste[mascara], previsto[mascara])
            linha["modelo"] = nome
            linha["recorte"] = estacao
            linha["dias"] = int(mascara.sum())
            por_recorte.append(linha)

    nome_melhor = min(resultados, key=lambda item: item["rmse"])["modelo"]

    metricas_doc = limpar(
        {
            "geral": resultados,
            "por_recorte": por_recorte,
            "melhor_modelo": nome_melhor,
            "fonte": "treinamento_executado",
            "criado_em": datetime.now().isoformat(timespec="seconds"),
            "semente": C.SEMENTE,
            "janelas": list(C.JANELAS),
            "split": {n: int(len(p["alvos"])) for n, p in partes.items()},
        }
    )
    C.METRICAS_RUNTIME.write_text(
        json.dumps(metricas_doc, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    previsoes_doc = limpar(
        {
            "disponivel": True,
            "datas": [str(d) for d in partes["teste"]["datas"]],
            "real": np.asarray(real_teste, dtype=float).tolist(),
            **{nome: np.asarray(val, dtype=float).tolist() for nome, val in previsoes.items()},
            "modelos": list(previsoes.keys()),
        }
    )
    C.PREVISOES_TESTE.write_text(
        json.dumps(previsoes_doc, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    metadata = limpar(
        {
            "criado_em": datetime.now().isoformat(timespec="seconds"),
            "melhor_modelo": nome_melhor,
            "modelos": configs,
            "media_treino": np.asarray(escala.mean_, dtype=float).tolist(),
            "desvio_treino": np.asarray(escala.scale_, dtype=float).tolist(),
            "n_features": len(C.VARIAVEIS),
            "n_entradas_lstm": len(C.VARIAVEIS) + 2,
        }
    )
    C.METADATA.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    _gerar_figuras(resultados, partes, previsoes)
    return {"metricas": metricas_doc, "resultados": resultados}


def _gerar_figuras(resultados, partes, previsoes) -> None:
    """Regera figuras (Agg, sem depender de display). Nao e fatal se falhar."""
    try:
        import matplotlib

        matplotlib.use("Agg", force=True)
        from src import graficos

        C.FIGURAS_DIR.mkdir(parents=True, exist_ok=True)
        quadro = dados.serie()
        graficos.serie_mensal(quadro, C.FIGURAS_DIR / "precipitacao_mensal.png")
        graficos.correlacao(quadro, C.FIGURAS_DIR / "correlacao_diaria.png")
        graficos.previsoes(
            partes["teste"]["datas"],
            partes["teste"]["alvos"],
            {nome: previsoes[nome] for nome in ("climatologia_mensal", "regressao_linear", "mlp", "lstm")},
            C.FIGURAS_DIR / "previsao_teste.png",
        )
        graficos.barras_rmse(
            [item["modelo"] for item in resultados],
            [item["rmse"] for item in resultados],
            C.FIGURAS_DIR / "rmse_teste.png",
        )
    except Exception as erro:  # figuras sao opcionais; nunca derrubam o treino
        print(f"[aviso] nao foi possivel regerar figuras: {erro}")


if __name__ == "__main__":
    import logging

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    res = executar()
    for item in res["resultados"]:
        print(f"{item['modelo']:22s} RMSE={item['rmse']:.3f} MAE={item['mae']:.3f}")
