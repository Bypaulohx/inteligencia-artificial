# web/tests/test_previsao.py
"""Testes de previsao, limpeza de JSON e carregamento do bundle treinado."""
import math

import numpy as np
import pandas as pd
import pytest

from web.backend import configuracao as C, previsao
from web.backend.util import limpar


def test_limpar_converte_nan_e_inf_em_none():
    resultado = limpar({"a": float("nan"), "b": float("inf"), "c": np.float64(2.5), "d": [np.int64(3)]})
    assert resultado["a"] is None
    assert resultado["b"] is None
    assert resultado["c"] == 2.5 and isinstance(resultado["c"], float)
    assert resultado["d"] == [3]


def test_calendario_tem_duas_features_limitadas():
    cal = previsao._calendario(pd.Timestamp("2019-12-01"))
    assert cal.shape == (1, 2)
    assert np.all(np.abs(cal) <= 1.0)


def test_climatologia_real_e_finita_e_positiva():
    valor = previsao._climatologia_real(pd.Timestamp("2019-12-01"))
    assert math.isfinite(valor) and valor >= 0


def test_prever_proximo_dia_sem_modelos_treinados():
    """Sem bundle, apenas baselines reais aparecem; NNs ficam explicitamente indisponiveis."""
    bruto = previsao.prever_proximo_dia(None)
    assert bruto["alvo"].strftime("%Y-%m-%d") == "2019-12-01"
    pm = bruto["por_modelo"]
    assert pm["persistencia"]["mm"] >= 0
    assert pm["climatologia_mensal"]["mm"] >= 0
    for nome in ("regressao_linear", "dense", "mlp", "lstm"):
        assert pm[nome]["mm"] is None
        assert pm[nome]["treinado"] is False
    assert len(bruto["historico"]) == C.JANELA_MAXIMA


@pytest.mark.skipif(not C.METADATA.is_file(), reason="modelos ainda nao treinados")
def test_bundle_treinado_gera_previsoes_finitas_para_todos_os_modelos():
    bundle = previsao.carregar_bundle()
    assert bundle is not None and bundle["disponivel"] is True
    bruto = previsao.prever_proximo_dia(bundle)
    for nome, info in bruto["por_modelo"].items():
        assert info["mm"] is not None, nome
        assert math.isfinite(info["mm"]), nome
        assert info["mm"] >= 0, nome


@pytest.mark.skipif(not C.METRICAS_RUNTIME.is_file(), reason="treinamento ainda nao executado")
def test_montar_previsao_com_estado_real():
    from web.backend.estado import Estado

    estado = Estado()
    estado.recarregar()
    doc = previsao.montar_previsao(estado)
    assert doc["data_prevista"] == "2019-12-01"
    assert doc["melhor_modelo"] in C.NOMES_MODELOS
    assert doc["comparacao_teste"]["disponivel"] is True
    assert len(doc["comparacao_teste"]["datas"]) == 275
    assert len(doc["historico_utilizado"]) == C.JANELA_MAXIMA
