from __future__ import annotations

import numpy as np
from sklearn.linear_model import LinearRegression


def montar_matriz(entradas: np.ndarray, calendario: np.ndarray) -> np.ndarray:
    plano = np.asarray(entradas, dtype=float).reshape(len(entradas), -1)
    return np.column_stack([plano, np.asarray(calendario, dtype=float)])


def treinar(entradas: np.ndarray, calendario: np.ndarray, alvos: np.ndarray) -> LinearRegression:
    modelo = LinearRegression()
    modelo.fit(montar_matriz(entradas, calendario), np.asarray(alvos, dtype=float))
    return modelo


def prever(modelo: LinearRegression, entradas: np.ndarray, calendario: np.ndarray) -> np.ndarray:
    return modelo.predict(montar_matriz(entradas, calendario))
