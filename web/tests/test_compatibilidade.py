# web/tests/test_compatibilidade.py
"""Testes da auditoria de compatibilidade (ponto fundamental da integracao)."""
from fastapi.testclient import TestClient

from web.backend import compatibilidade, configuracao as C
from web.backend.app import app


def test_veredito_mantem_as_origens_separadas():
    doc = compatibilidade.avaliar()
    conclusao = doc["conclusao"]
    assert conclusao["veredito"] == "manter_separadas"
    assert conclusao["alimentar_modelo_automaticamente"] is False
    assert conclusao["estruturalmente_compativel"] is True
    assert conclusao["estatisticamente_compativel"] is False
    assert len(conclusao["motivos"]) >= 4


def test_verificacoes_cobrem_todos_os_aspectos_exigidos():
    doc = compatibilidade.avaliar()
    ids = {v["id"] for v in doc["verificacoes"]}
    assert {
        "variaveis", "unidades", "frequencia", "janela_temporal",
        "distribuicao", "normalizacao_dominio", "vazamento_futuro",
    } <= ids


def test_esquema_de_treino_declarado():
    doc = compatibilidade.avaliar()
    esquema = doc["esquema_treino"]
    assert esquema["variaveis"] == C.VARIAVEIS
    assert esquema["janelas"] == [7, 14]
    assert esquema["agregacao"]["precipitacao_mm"] == "soma horaria no dia"
    assert "EXCLUSIVAMENTE" in esquema["normalizacao"]
    assert set(doc["mapeamento_open_meteo"]) == set(C.VARIAVEIS)
    assert "3.6" in doc["mapeamento_open_meteo"]["vento_ms"]["conversao"]


def test_nao_usa_informacao_futura_como_entrada():
    doc = compatibilidade.avaliar()
    vazamento = next(v for v in doc["verificacoes"] if v["id"] == "vazamento_futuro")
    assert vazamento["status"] == "ok"
    assert vazamento["usa_informacao_futura_como_entrada"] is False
    assert "NAO" in doc["regra"] or "nao" in doc["regra"].lower()


def test_distribuicao_detecta_valor_fora_do_dominio_do_treino():
    amostra = {
        "atual": {
            "precipitacao_mm": 1.0,
            "temperatura_c": 28.0,
            "umidade_pct": 62.0,
            "pressao_mb": 5000.0,   # absurdo: |z| gigante
            "vento_ms": 1.5,
        }
    }
    doc = compatibilidade.avaliar(amostra)
    dist = next(v for v in doc["verificacoes"] if v["id"] == "distribuicao")
    assert dist["status"] == "incompativel"
    assert "pressao_mb" in dist["fora_de_dominio"]
    assert doc["conclusao"]["alimentar_modelo_automaticamente"] is False


def test_distribuicao_com_dados_normais_ainda_pede_separacao():
    amostra = {
        "atual": {
            "precipitacao_mm": 0.0, "temperatura_c": 28.0,
            "umidade_pct": 62.0, "pressao_mb": 979.0, "vento_ms": 1.5,
        }
    }
    doc = compatibilidade.avaliar(amostra)
    dist = next(v for v in doc["verificacoes"] if v["id"] == "distribuicao")
    assert dist["z_scores"]  # calculou z-scores reais
    # mesmo dentro do dominio amostral, a fonte/scaler impedem o uso automatico
    assert doc["conclusao"]["alimentar_modelo_automaticamente"] is False


def test_endpoint_compatibilidade():
    with TestClient(app) as c:
        r = c.get("/api/tempo-real/compatibilidade")
        assert r.status_code == 200
        corpo = r.json()
        assert corpo["conclusao"]["veredito"] == "manter_separadas"
        assert "NaN" not in r.text and "Infinity" not in r.text
