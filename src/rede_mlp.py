from __future__ import annotations

import warnings

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.neural_network import MLPRegressor

from src.metricas import raiz_erro_quadratico
from src.regressao_linear import montar_matriz


def treinar(
    entradas: np.ndarray,
    calendario: np.ndarray,
    alvos: np.ndarray,
    entradas_validacao: np.ndarray,
    calendario_validacao: np.ndarray,
    alvos_validacao: np.ndarray,
    camadas: tuple[int, ...] = (64, 32),
    semente: int = 42,
    max_epocas: int = 400,
    paciencia: int = 30,
) -> tuple[MLPRegressor, dict]:
    modelo = MLPRegressor(
        hidden_layer_sizes=camadas,
        activation="relu",
        solver="adam",
        alpha=0.001,
        learning_rate_init=0.001,
        max_iter=1,
        warm_start=True,
        random_state=semente,
        early_stopping=False,
    )
    x_treino = montar_matriz(entradas, calendario)
    y_treino = np.asarray(alvos, dtype=float)
    x_val = montar_matriz(entradas_validacao, calendario_validacao)
    melhor_rmse = float("inf")
    melhor_coefs = None
    melhor_intercepts = None
    sem_melhora = 0
    epocas = 0

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        for epoca in range(1, max_epocas + 1):
            modelo.fit(x_treino, y_treino)
            epocas = epoca
            erro = raiz_erro_quadratico(alvos_validacao, modelo.predict(x_val))
            if erro < melhor_rmse - 1e-4:
                melhor_rmse = erro
                melhor_coefs = [coeficiente.copy() for coeficiente in modelo.coefs_]
                melhor_intercepts = [intercepto.copy() for intercepto in modelo.intercepts_]
                sem_melhora = 0
            else:
                sem_melhora += 1
                if sem_melhora >= paciencia:
                    break

    if melhor_coefs is None:
        raise RuntimeError("O MLP não registrou nenhuma época válida.")
    modelo.coefs_ = melhor_coefs
    modelo.intercepts_ = melhor_intercepts
    return modelo, {"epocas": epocas, "rmse_validacao": melhor_rmse}


def prever(modelo: MLPRegressor, entradas: np.ndarray, calendario: np.ndarray) -> np.ndarray:
    return modelo.predict(montar_matriz(entradas, calendario))
