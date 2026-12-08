# web/tests/test_metricas.py
"""Testes das metricas e dos baselines (metodologia original em src/)."""
import math

import numpy as np
import pytest

from src.metricas import (
    calcular_metricas,
    erro_absoluto_medio,
    erro_percentual_condicional,
    erro_quadratico_medio,
    habilidade,
    preparar_vetores,
    raiz_erro_quadratico,
)
from src.referencias import climatologia_mensal, persistencia


def test_previsoes_negativas_sao_limitadas_a_zero():
    real, previsto = preparar_vetores(np.array([5.0, 2.0]), np.array([-3.0, 1.0]))
    assert np.allclose(real, [5.0, 2.0])
    assert np.allclose(previsto, [0.0, 1.0])


def test_vetores_de_tamanhos_diferentes_levantam_erro():
    with pytest.raises(ValueError):
        preparar_vetores(np.array([1.0, 2.0]), np.array([1.0]))


def test_vetor_vazio_levanta_erro():
    with pytest.raises(ValueError):
        preparar_vetores(np.array([]), np.array([]))


def test_metricas_conhecidas_com_clipagem():
    real = np.array([0.0, 1.0, 2.0, 10.0])
    previsto = np.array([0.0, 0.5, -1.0, 8.0])  # -1 vira 0
    assert erro_quadratico_medio(real, previsto) == pytest.approx(2.0625)
    assert raiz_erro_quadratico(real, previsto) == pytest.approx(math.sqrt(2.0625))
    assert erro_absoluto_medio(real, previsto) == pytest.approx(1.125)


def test_mape_condicional_ignora_dias_sem_chuva():
    real = np.array([0.0, 1.0, 2.0, 10.0])
    previsto = np.array([50.0, 0.5, 0.0, 8.0])
    # apenas indices com real >= 1 mm: (0.5, 1.0, 0.2) -> media 0.5666...
    assert erro_percentual_condicional(real, previsto) == pytest.approx(1.7 / 3.0)
    # o dia sem chuva (real=0) com previsao 50 NAO entra no calculo


def test_mape_condicional_sem_dias_de_chuva_retorna_nan():
    valor = erro_percentual_condicional(np.array([0.0, 0.0]), np.array([1.0, 2.0]))
    assert math.isnan(valor)


def test_habilidade():
    assert habilidade(5.0, 10.0) == pytest.approx(0.5)
    assert habilidade(12.0, 10.0) == pytest.approx(-0.2)
    with pytest.raises(ValueError):
        habilidade(5.0, 0.0)


def test_calcular_metricas_agrega_todas_as_chaves():
    resultado = calcular_metricas(np.array([1.0, 3.0]), np.array([1.0, 2.0]))
    assert set(resultado) == {"mse", "rmse", "mae", "mape_dias_com_pelo_menos_1mm"}


def test_persistencia_retorna_o_dia_anterior():
    assert np.allclose(persistencia(np.array([1.0, 0.0, 4.5])), [1.0, 0.0, 4.5])


def test_climatologia_mensal_usando_apenas_treino():
    datas = np.array(["2017-01-01", "2017-01-02", "2017-02-01"], dtype="U10")
    alvos = np.array([2.0, 4.0, 9.0])
    consulta = np.array(["2018-01-10", "2018-02-10", "2018-03-10"], dtype="U10")
    resultado = climatologia_mensal(datas, alvos, consulta)
    assert resultado[0] == pytest.approx(3.0)   # media de janeiro (treino)
    assert resultado[1] == pytest.approx(9.0)   # media de fevereiro (treino)
    assert resultado[2] == pytest.approx(5.0)   # mes ausente -> media geral do treino
