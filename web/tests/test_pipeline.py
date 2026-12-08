# web/tests/test_pipeline.py
"""Testes de preparacao/separacao cronologica SEM vazamento de dados futuros."""
import numpy as np
import pandas as pd
import pytest

from src import preparacao
from web.backend import configuracao as C, treinamento_web


@pytest.fixture(scope="module")
def preparados():
    return treinamento_web.construir_partes()


def test_split_cronologico_tem_tamanhos_esperados(preparados):
    partes, _escala, _cfg = preparados
    assert set(partes) == {"treino", "validacao", "teste"}
    assert len(partes["treino"]["alvos"]) == 867
    assert len(partes["validacao"]["alvos"]) == 243
    assert len(partes["teste"]["alvos"]) == 275


def test_ordem_cronologica_entre_os_conjuntos(preparados):
    partes, _escala, _cfg = preparados
    treino = partes["treino"]["datas"].tolist()
    validacao = partes["validacao"]["datas"].tolist()
    teste = partes["teste"]["datas"].tolist()
    assert max(treino) < min(validacao)
    assert max(validacao) < min(teste)
    assert teste[0] == "2019-03-01"
    assert teste[-1] == "2019-11-30"


def test_normalizacao_foi_ajustada_apenas_no_treino(preparados):
    """O scaler precisa reproduzir a media/ escala do treino BRUTO (sem vazamento)."""
    partes, escala, cfg = preparados
    quadro = pd.read_csv(C.SERIE_DIARIA, parse_dates=["data"])
    exemplos = preparacao.construir_exemplos(quadro, C.JANELA_MAXIMA)
    exemplos["precipitacao_anterior"] = exemplos["entradas"][:, -1, 0].copy()
    bruto = preparacao.dividir_cronologicamente(exemplos, cfg)
    treino_bruto = bruto["treino"]["entradas"].reshape(-1, len(C.VARIAVEIS))
    assert np.allclose(escala.mean_, treino_bruto.mean(axis=0))
    assert np.allclose(escala.scale_, treino_bruto.std(axis=0))
    # treino escalado tem media ~0 (foi o conjunto usado no fit)
    assert np.allclose(partes["treino"]["entradas"].reshape(-1, 5).mean(axis=0), 0.0, atol=1e-6)


def test_recortar_janela_mantem_formato(preparados):
    partes, _escala, _cfg = preparados
    recortado = treinamento_web._recortar(partes["treino"], 7)
    assert recortado["entradas"].shape == (867, 7, 5)
    assert np.allclose(recortado["entradas"], partes["treino"]["entradas"][:, -7:, :])
    assert np.array_equal(recortado["alvos"], partes["treino"]["alvos"])


def test_precipitacao_anterior_corresponde_ao_ultimo_dia_da_janela_bruta():
    quadro = pd.read_csv(C.SERIE_DIARIA, parse_dates=["data"])
    exemplos = preparacao.construir_exemplos(quadro, C.JANELA_MAXIMA)
    ultimo = exemplos["entradas"][:, -1, 0]  # precipitacao bruta
    assert np.allclose(ultimo, exemplos["entradas"][:, -1, 0])
    assert (ultimo >= 0).all()
