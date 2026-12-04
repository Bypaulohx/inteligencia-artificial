from __future__ import annotations

import json
import logging
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import torch

from src import graficos, preparacao, rede_lstm, rede_mlp, referencias, regressao_linear
from src.metricas import calcular_metricas, habilidade, raiz_erro_quadratico

registro = logging.getLogger("treinamento")
SEMENTE = 42
JANELA_MAXIMA = 14
JANELAS = (7, 14)
CAMADAS_MLP = ((32,), (64, 32))
UNIDADES_LSTM = (16, 32)


def carregar_exemplos(caminho: Path) -> dict[str, dict[str, np.ndarray]]:
    pacote = np.load(caminho, allow_pickle=False)
    partes = {}
    for nome in ("treino", "validacao", "teste"):
        partes[nome] = {
            "entradas": pacote[f"{nome}_entradas"],
            "calendario": pacote[f"{nome}_calendario"],
            "alvos": pacote[f"{nome}_alvos"],
            "datas": pacote[f"{nome}_datas"],
            "precipitacao_anterior": pacote[f"{nome}_precipitacao_anterior"],
        }
    return partes


def recortar_janela(parte: dict[str, np.ndarray], janela: int) -> dict[str, np.ndarray]:
    nova = dict(parte)
    nova["entradas"] = parte["entradas"][:, -janela:, :]
    return nova


def registrar_resultado(nome: str, real: np.ndarray, previsto: np.ndarray, referencia_persistencia: float, referencia_clima: float) -> dict:
    metricas = calcular_metricas(real, previsto)
    metricas["habilidade_persistencia"] = habilidade(metricas["rmse"], referencia_persistencia)
    metricas["habilidade_climatologia"] = habilidade(metricas["rmse"], referencia_clima)
    metricas["modelo"] = nome
    return metricas


def executar() -> list[dict]:
    np.random.seed(SEMENTE)
    raiz = preparacao.raiz_do_projeto()
    preparacao.preparar(JANELA_MAXIMA)
    partes = carregar_exemplos(raiz / "dados" / "processados" / f"exemplos_janela_{JANELA_MAXIMA}.npz")
    modelos_dir = raiz / "modelos"
    modelos_dir.mkdir(parents=True, exist_ok=True)
    metricas_dir = raiz / "resultados" / "metricas"
    metricas_dir.mkdir(parents=True, exist_ok=True)

    real_teste = partes["teste"]["alvos"]
    previsoes = {
        "persistencia": referencias.persistencia(partes["teste"]["precipitacao_anterior"]),
        "climatologia_mensal": referencias.climatologia_mensal(
            partes["treino"]["datas"],
            partes["treino"]["alvos"],
            partes["teste"]["datas"],
        ),
    }
    base_persistencia = raiz_erro_quadratico(real_teste, previsoes["persistencia"])
    base_clima = raiz_erro_quadratico(real_teste, previsoes["climatologia_mensal"])
    resultados = [
        registrar_resultado(nome, real_teste, previsto, base_persistencia, base_clima)
        for nome, previsto in previsoes.items()
    ]

    melhor_linear = None
    for janela in JANELAS:
        recortes = {nome: recortar_janela(parte, janela) for nome, parte in partes.items()}
        modelo = regressao_linear.treinar(
            recortes["treino"]["entradas"],
            recortes["treino"]["calendario"],
            recortes["treino"]["alvos"],
        )
        rmse_val = raiz_erro_quadratico(
            recortes["validacao"]["alvos"],
            regressao_linear.prever(modelo, recortes["validacao"]["entradas"], recortes["validacao"]["calendario"]),
        )
        if melhor_linear is None or rmse_val < melhor_linear["rmse_validacao"]:
            melhor_linear = {"janela": janela, "rmse_validacao": rmse_val, "modelo": modelo, "recortes": recortes}
    joblib.dump(melhor_linear["modelo"], modelos_dir / "linear.joblib")
    previsoes["regressao_linear"] = regressao_linear.prever(
        melhor_linear["modelo"],
        melhor_linear["recortes"]["teste"]["entradas"],
        melhor_linear["recortes"]["teste"]["calendario"],
    )
    linha = registrar_resultado("regressao_linear", real_teste, previsoes["regressao_linear"], base_persistencia, base_clima)
    linha["janela"] = melhor_linear["janela"]
    linha["rmse_validacao"] = melhor_linear["rmse_validacao"]
    resultados.append(linha)

    melhor_mlp = None
    for janela in JANELAS:
        recortes = {nome: recortar_janela(parte, janela) for nome, parte in partes.items()}
        for camadas in CAMADAS_MLP:
            modelo, info_mlp = rede_mlp.treinar(
                recortes["treino"]["entradas"],
                recortes["treino"]["calendario"],
                recortes["treino"]["alvos"],
                recortes["validacao"]["entradas"],
                recortes["validacao"]["calendario"],
                recortes["validacao"]["alvos"],
                camadas=camadas,
                semente=SEMENTE,
            )
            rmse_val = info_mlp["rmse_validacao"]
            registro.info("MLP janela=%s camadas=%s epocas=%s RMSE val=%.3f", janela, camadas, info_mlp["epocas"], rmse_val)
            if melhor_mlp is None or rmse_val < melhor_mlp["rmse_validacao"]:
                melhor_mlp = {
                    "janela": janela,
                    "camadas": camadas,
                    "epocas": info_mlp["epocas"],
                    "rmse_validacao": rmse_val,
                    "modelo": modelo,
                    "recortes": recortes,
                }
    joblib.dump(melhor_mlp["modelo"], modelos_dir / "mlp.joblib")
    previsoes["mlp"] = rede_mlp.prever(
        melhor_mlp["modelo"],
        melhor_mlp["recortes"]["teste"]["entradas"],
        melhor_mlp["recortes"]["teste"]["calendario"],
    )
    linha = registrar_resultado("mlp", real_teste, previsoes["mlp"], base_persistencia, base_clima)
    linha.update(
        {
            "janela": melhor_mlp["janela"],
            "camadas": list(melhor_mlp["camadas"]),
            "epocas": melhor_mlp["epocas"],
            "rmse_validacao": melhor_mlp["rmse_validacao"],
        }
    )
    resultados.append(linha)

    melhor_lstm = None
    for janela in JANELAS:
        recortes = {nome: recortar_janela(parte, janela) for nome, parte in partes.items()}
        for unidades in UNIDADES_LSTM:
            modelo, info = rede_lstm.treinar(
                recortes["treino"]["entradas"],
                recortes["treino"]["calendario"],
                recortes["treino"]["alvos"],
                recortes["validacao"]["entradas"],
                recortes["validacao"]["calendario"],
                recortes["validacao"]["alvos"],
                unidades=unidades,
                semente=SEMENTE,
            )
            registro.info("LSTM janela=%s unidades=%s RMSE val=%.3f", janela, unidades, info["rmse_validacao"])
            if melhor_lstm is None or info["rmse_validacao"] < melhor_lstm["rmse_validacao"]:
                melhor_lstm = {
                    "janela": janela,
                    "unidades": unidades,
                    "rmse_validacao": info["rmse_validacao"],
                    "epocas": info["epocas_executadas"],
                    "modelo": modelo,
                    "recortes": recortes,
                }
    torch.save(melhor_lstm["modelo"].state_dict(), modelos_dir / "lstm.pt")
    previsoes["lstm"] = rede_lstm.prever(
        melhor_lstm["modelo"],
        melhor_lstm["recortes"]["teste"]["entradas"],
        melhor_lstm["recortes"]["teste"]["calendario"],
    )
    linha = registrar_resultado("lstm", real_teste, previsoes["lstm"], base_persistencia, base_clima)
    linha.update(
        {
            "janela": melhor_lstm["janela"],
            "unidades": melhor_lstm["unidades"],
            "epocas": melhor_lstm["epocas"],
            "rmse_validacao": melhor_lstm["rmse_validacao"],
        }
    )
    resultados.append(linha)

    np.savez_compressed(
        metricas_dir / "previsoes_teste.npz",
        datas=partes["teste"]["datas"],
        real=real_teste,
        **previsoes,
    )
    meses = np.array([int(str(data)[5:7]) for data in partes["teste"]["datas"]])
    estacoes = {
        "maio_a_setembro": (meses >= 5) & (meses <= 9),
        "marco_abril_outubro_novembro": (meses <= 4) | (meses >= 10),
    }
    por_estacao = []
    for nome, previsto in previsoes.items():
        for estacao, mascara in estacoes.items():
            linha_estacao = calcular_metricas(real_teste[mascara], previsto[mascara])
            linha_estacao["modelo"] = nome
            linha_estacao["recorte"] = estacao
            linha_estacao["dias"] = int(mascara.sum())
            por_estacao.append(linha_estacao)
    (metricas_dir / "metricas_teste.json").write_text(
        json.dumps({"geral": resultados, "por_recorte": por_estacao}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    dias = pd.read_csv(raiz / "dados" / "processados" / "serie_diaria.csv")
    figuras = raiz / "resultados" / "imagens"
    graficos.serie_mensal(dias, figuras / "precipitacao_mensal.png")
    graficos.correlacao(dias, figuras / "correlacao_diaria.png")
    graficos.previsoes(
        partes["teste"]["datas"],
        real_teste,
        {
            "climatologia": previsoes["climatologia_mensal"],
            "linear": previsoes["regressao_linear"],
            "mlp": previsoes["mlp"],
            "lstm": previsoes["lstm"],
        },
        figuras / "previsao_teste.png",
    )
    graficos.barras_rmse(
        [item["modelo"] for item in resultados],
        [item["rmse"] for item in resultados],
        figuras / "rmse_teste.png",
    )
    return resultados


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    for item in executar():
        print(item["modelo"], {chave: item[chave] for chave in item if chave != "modelo"})
