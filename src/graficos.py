from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def salvar_figura(figura, caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    figura.tight_layout()
    figura.savefig(caminho, dpi=150)
    plt.close(figura)


def serie_mensal(dias: pd.DataFrame, caminho: Path) -> None:
    dados = dias.copy()
    dados["data"] = pd.to_datetime(dados["data"])
    mensal = dados.set_index("data")["precipitacao_mm"].resample("MS").sum()
    figura, eixo = plt.subplots(figsize=(10, 4))
    eixo.bar(mensal.index, mensal.to_numpy(), width=20, color="#1f4e79")
    eixo.set_title("Precipitação mensal acumulada em Palmas-TO")
    eixo.set_ylabel("milímetros")
    eixo.set_xlabel("mês")
    salvar_figura(figura, caminho)


def correlacao(dias: pd.DataFrame, caminho: Path) -> None:
    colunas = [
        "precipitacao_mm",
        "temperatura_c",
        "umidade_pct",
        "pressao_mb",
        "vento_ms",
    ]
    matriz = dias[colunas].corr(numeric_only=True)
    figura, eixo = plt.subplots(figsize=(6, 5))
    imagem = eixo.imshow(matriz.to_numpy(), cmap="RdBu_r", vmin=-1, vmax=1)
    eixo.set_xticks(range(len(colunas)), colunas, rotation=45, ha="right")
    eixo.set_yticks(range(len(colunas)), colunas)
    figura.colorbar(imagem, ax=eixo, fraction=0.046)
    eixo.set_title("Correlação entre as variáveis diárias")
    salvar_figura(figura, caminho)


def previsoes(datas: np.ndarray, real: np.ndarray, curvas: dict[str, np.ndarray], caminho: Path) -> None:
    eixo_x = pd.to_datetime(datas)
    figura, eixo = plt.subplots(figsize=(11, 4))
    eixo.plot(eixo_x, real, label="observado", color="black", linewidth=1.2)
    for nome, valores in curvas.items():
        eixo.plot(eixo_x, np.maximum(valores, 0.0), label=nome, linewidth=1.0)
    eixo.set_title("Precipitação diária no conjunto de teste")
    eixo.set_ylabel("milímetros")
    eixo.legend()
    salvar_figura(figura, caminho)


def barras_rmse(nomes: list[str], valores: list[float], caminho: Path) -> None:
    figura, eixo = plt.subplots(figsize=(8, 4))
    eixo.bar(nomes, valores, color="#1f4e79")
    eixo.set_ylabel("RMSE (mm)")
    eixo.set_title("RMSE no conjunto de teste")
    eixo.tick_params(axis="x", rotation=20)
    salvar_figura(figura, caminho)
