# web/tests/test_api.py
"""Testes de integracao da API (FastAPI + TestClient)."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import web.backend.app as appmod
from web.backend.app import app


@pytest.fixture()
def cliente():
    with TestClient(app) as c:  # dispara o lifespan (ESTADO.recarregar)
        yield c


def test_saude(cliente):
    r = cliente.get("/api/saude")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["status"] == "ok"
    assert corpo["dados_disponiveis"] is True
    assert corpo["registros"] == 1399
    assert "periodo" in corpo and "estacao" in corpo


def test_dashboard(cliente):
    r = cliente.get("/api/dashboard")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["resumo"]["dias"] == 1399
    assert corpo["resumo"]["precipitacao_acumulada_mm"] > 0
    assert corpo["previsao_proximo_dia"]["data_prevista"] == "2019-12-01"
    assert corpo["melhor_modelo"]["nome"] in ("climatologia_mensal", "lstm", "mlp", "regressao_linear", "dense", "persistencia")


def test_dashboard_com_filtro(cliente):
    r = cliente.get("/api/dashboard", params={"inicio": "2019-01-01", "fim": "2019-01-31"})
    assert r.status_code == 200
    assert r.json()["resumo"]["dias"] == 31


def test_historico(cliente):
    r = cliente.get("/api/historico", params={"inicio": "2019-01-01", "fim": "2019-03-01"})
    assert r.status_code == 200
    corpo = r.json()
    assert len(corpo["diaria"]) == 60
    assert len(corpo["mensal"]) == 3
    assert len(corpo["correlacao"]["matriz"]) == 5


def test_modelos(cliente):
    r = cliente.get("/api/modelos")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["disponivel"] is True
    assert len(corpo["geral"]) >= 5
    assert corpo["melhor_modelo"] in [g["modelo"] for g in corpo["geral"]]


def test_previsao_endpoint(cliente):
    r = cliente.get("/api/previsao")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["data_prevista"] == "2019-12-01"
    assert set(corpo["por_modelo"]) >= {"persistencia", "climatologia_mensal", "regressao_linear", "dense", "mlp", "lstm"}
    assert len(corpo["historico_utilizado"]) == 14


def test_validacao_formato_de_data(cliente):
    assert cliente.get("/api/historico?inicio=19-01-01").status_code == 422


def test_validacao_periodo_invertido(cliente):
    r = cliente.get("/api/historico?inicio=2020-01-01&fim=2019-01-01")
    assert r.status_code == 400
    assert "erro" in r.json()


def test_periodo_sem_dados_informa_aviso(cliente):
    r = cliente.get("/api/historico?inicio=2030-01-01&fim=2030-01-31")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["diaria"] == []
    assert corpo["aviso"]


def test_imagens_lista_e_arquivo(cliente):
    r = cliente.get("/api/imagens")
    assert r.status_code == 200
    assert "precipitacao_mensal.png" in r.json()["imagens"]
    arquivo = cliente.get("/api/imagens/precipitacao_mensal.png")
    assert arquivo.status_code == 200
    assert arquivo.headers["content-type"].startswith("image/png")


def test_imagem_inexistente_e_path_traversal(cliente):
    assert cliente.get("/api/imagens/naoexiste.png").status_code == 404
    assert cliente.get("/api/imagens/..%2fconfig.yaml").status_code == 404


def test_respostas_nao_contem_nan_ou_infinity(cliente):
    for rota in ("/api/saude", "/api/dashboard", "/api/modelos", "/api/previsao", "/api/historico"):
        texto = cliente.get(rota).text
        assert "NaN" not in texto, rota
        assert "Infinity" not in texto, rota


def test_status_treinamento(cliente):
    r = cliente.get("/api/treinamento")
    assert r.status_code == 200
    assert r.json()["status"] in ("ocioso", "em_execucao", "concluido", "erro")


def test_treinamento_impede_execucoes_simultaneas(cliente, monkeypatch):
    monkeypatch.setattr(appmod.ESTADO, "iniciar", lambda: False)
    r = cliente.post("/api/treinamento")
    assert r.status_code == 409


def test_treinamento_inicia_quando_livre(cliente, monkeypatch):
    class ThreadFalsa:
        def __init__(self, *args, **kwargs): pass
        def start(self): pass

    monkeypatch.setattr(appmod.ESTADO, "iniciar", lambda: True)
    monkeypatch.setattr(appmod.ESTADO, "status", lambda: {
        "status": "em_execucao", "mensagem": "Treinamento em execucao.",
        "iniciado_em": None, "finalizado_em": None, "resultados": None, "erro": None,
    })
    monkeypatch.setattr(appmod.threading, "Thread", ThreadFalsa)
    r = cliente.post("/api/treinamento")
    assert r.status_code == 202
    assert r.json()["status"] == "em_execucao"


def test_previsao_informa_quando_nao_ha_modelos(cliente, monkeypatch):
    vazio = SimpleNamespace(metricas=None, bundle=None, previsoes_teste=None)
    monkeypatch.setattr(appmod, "ESTADO", vazio)
    r = cliente.get("/api/previsao")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["modelos_treinados"] is False
    assert corpo["estimativa_mm"] is None
    assert corpo["avisos"]
    assert all(v["mm"] is None for k, v in corpo["por_modelo"].items()
               if k in ("regressao_linear", "dense", "mlp", "lstm"))


@pytest.mark.skipif(not appmod.C.FRONTEND_DIST.is_dir(), reason="frontend nao compilado")
def test_frontend_compilado_e_servido(cliente):
    r = cliente.get("/")
    assert r.status_code == 200
    assert 'id="app"' in r.text
