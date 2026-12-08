# web/tests/test_dados.py
"""Testes de carregamento/agregacao sobre a serie diaria REAL."""
import pandas as pd
import pytest

from web.backend import dados
from web.backend import configuracao as C


def test_serie_real_carrega_com_colunas_esperadas():
    quadro = dados.serie()
    assert list(quadro.columns) == ["data"] + C.VARIAVEIS
    assert len(quadro) > 1000
    assert quadro["data"].is_monotonic_increasing
    assert (quadro["precipitacao_mm"] >= 0).all()


def test_limites_e_proximo_dia():
    ini, fim = dados.limites()
    assert ini == "2016-02-01"
    assert fim == "2019-11-30"
    assert dados.proxima_data().strftime("%Y-%m-%d") == "2019-12-01"


def test_validacao_de_periodo():
    dados.validar_periodo("2019-01-01", "2019-02-01")
    with pytest.raises(dados.ErroPeriodo):
        dados.validar_periodo("2019-05-01", "2019-01-01")
    with pytest.raises(dados.ErroPeriodo):
        dados.validar_periodo("nao-e-data", None)


def test_resumo_de_periodo_conhecido():
    # 2019-01-01 .. 2019-01-31 -> 31 dias
    resumo = dados.resumo("2019-01-01", "2019-01-31")
    assert resumo["dias"] == 31
    assert resumo["precipitacao_acumulada_mm"] >= 0
    assert resumo["inicio"] == "2019-01-01" and resumo["fim"] == "2019-01-31"


def test_resumo_de_periodo_sem_dados_informa_aviso():
    resumo = dados.resumo("2030-01-01", "2030-01-31")
    assert resumo["dias"] == 0
    assert "aviso" in resumo


def test_mensal_soma_precipitacao():
    mensal = dados.mensal("2019-01-01", "2019-03-31")
    assert len(mensal) == 3
    assert all("precipitacao_mm" in linha for linha in mensal)
    assert mensal[0]["mes"] == "2019-01"


def test_correlacao_e_simetrica_com_diagonal_unitaria():
    corr = dados.correlacao("2016-02-01", "2019-11-30")
    matriz = corr["matriz"]
    assert len(matriz) == len(C.VARIAVEIS)
    for i in range(len(matriz)):
        assert matriz[i][i] == pytest.approx(1.0, abs=1e-6)
        for j in range(len(matriz)):
            assert matriz[i][j] == pytest.approx(matriz[j][i], abs=1e-9)
            assert -1.0 <= matriz[i][j] <= 1.0


def test_historico_contem_todas_as_secoes():
    hist = dados.historico("2019-01-01", "2019-03-01")
    assert set(hist) >= {"periodo", "disponivel", "diaria", "mensal", "correlacao"}
    assert len(hist["diaria"]) == 60
    assert len(hist["mensal"]) == 3


def test_filtro_reduz_a_serie():
    todos = dados.filtrar(None, None)
    poucos = dados.filtrar("2019-01-01", "2019-01-31")
    assert len(poucos) == 31
    assert len(poucos) < len(todos)
    assert poucos["data"].min() >= pd.Timestamp("2019-01-01")
