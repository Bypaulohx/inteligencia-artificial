from __future__ import annotations

import numpy as np


def persistencia(precipitacao_anterior: np.ndarray) -> np.ndarray:
    return np.asarray(precipitacao_anterior, dtype=float).reshape(-1)


def climatologia_mensal(
    datas_treino: np.ndarray,
    alvos_treino: np.ndarray,
    datas_consulta: np.ndarray,
) -> np.ndarray:
    treino = np.asarray(alvos_treino, dtype=float).reshape(-1)
    meses_treino = np.array([int(data[5:7]) for data in datas_treino])
    medias = {
        mes: float(treino[meses_treino == mes].mean())
        for mes in range(1, 13)
        if np.any(meses_treino == mes)
    }
    if not medias:
        raise ValueError("O treino não tem meses para calcular a climatologia.")
    media_geral = float(treino.mean())
    meses = [int(data[5:7]) for data in datas_consulta]
    return np.array([medias.get(mes, media_geral) for mes in meses], dtype=float)
