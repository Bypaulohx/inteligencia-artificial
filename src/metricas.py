from __future__ import annotations

import numpy as np


def preparar_vetores(real: np.ndarray, previsto: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    real = np.asarray(real, dtype=float).reshape(-1)
    previsto = np.asarray(previsto, dtype=float).reshape(-1)
    if real.shape != previsto.shape:
        raise ValueError("Os vetores real e previsto precisam ter o mesmo tamanho.")
    if len(real) == 0:
        raise ValueError("Não há observações para calcular as métricas.")
    return real, np.maximum(previsto, 0.0)


def erro_quadratico_medio(real: np.ndarray, previsto: np.ndarray) -> float:
    real, previsto = preparar_vetores(real, previsto)
    return float(np.mean((real - previsto) ** 2))


def raiz_erro_quadratico(real: np.ndarray, previsto: np.ndarray) -> float:
    return float(np.sqrt(erro_quadratico_medio(real, previsto)))


def erro_absoluto_medio(real: np.ndarray, previsto: np.ndarray) -> float:
    real, previsto = preparar_vetores(real, previsto)
    return float(np.mean(np.abs(real - previsto)))


def erro_percentual_condicional(real: np.ndarray, previsto: np.ndarray, minimo_mm: float = 1.0) -> float:
    real, previsto = preparar_vetores(real, previsto)
    mascara = real >= minimo_mm
    if not np.any(mascara):
        return float("nan")
    return float(np.mean(np.abs((real[mascara] - previsto[mascara]) / real[mascara])))


def habilidade(rmse_modelo: float, rmse_referencia: float) -> float:
    if rmse_referencia == 0:
        raise ValueError("A referência tem RMSE zero e a habilidade não fica definida.")
    return float(1.0 - rmse_modelo / rmse_referencia)


def calcular_metricas(real: np.ndarray, previsto: np.ndarray) -> dict[str, float]:
    return {
        "mse": erro_quadratico_medio(real, previsto),
        "rmse": raiz_erro_quadratico(real, previsto),
        "mae": erro_absoluto_medio(real, previsto),
        "mape_dias_com_pelo_menos_1mm": erro_percentual_condicional(real, previsto),
    }
