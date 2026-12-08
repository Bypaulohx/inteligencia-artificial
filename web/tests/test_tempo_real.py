# web/tests/test_tempo_real.py
"""Testes da integracao Open-Meteo (respostas simuladas, sem internet)."""
import pytest
from fastapi.testclient import TestClient

from web.backend import compatibilidade, configuracao as C, open_meteo as om
from web.backend.app import app


@pytest.fixture(autouse=True)
def cache_limpo():
    om.limpar_cache()
    om.CACHE.ultima_atualizacao = None
    om.CACHE.ultima_falha = None
    om.CACHE.total_consultas = 0
    yield
    om.limpar_cache()


def _mock(monkeypatch, payload, payload_geo=None, erro=None):
    chamadas = {"n": 0, "urls": []}

    def falso(url, tempo_limite=om.TEMPO_LIMITE):
        chamadas["n"] += 1
        chamadas["urls"].append(url)
        if erro is not None:
            raise erro
        if "geocoding-api" in url:
            return payload_geo or {"results": []}
        return payload

    monkeypatch.setattr(om, "_requisitar", falso)
    return chamadas


# ---------------------------------------------------------------------------
# Modulo isolado
# ---------------------------------------------------------------------------
def test_montar_url_inclui_fuso_unidades_e_previsao():
    url = om.montar_url(-10.2491, -48.3243)
    assert "api.open-meteo.com/v1/forecast" in url
    assert "timezone=America%2FSao_Paulo" in url
    assert "wind_speed_unit=ms" in url          # converte vento para m/s (INMET)
    assert "forecast_days=8" in url             # hoje + 7 dias
    assert "past_days" not in url


def test_montar_url_modo_passado_nao_pede_previsao_futura():
    url = om.montar_url(-10.2491, -48.3243, modo="passado")
    assert "past_days=14" in url
    assert "forecast_days=1" in url


def test_conversao_da_resposta(monkeypatch, payload_valido):
    _mock(monkeypatch, payload_valido)
    env = om.consultar(-10.2491, -48.3243)
    assert env["disponivel"] is True
    assert env["em_cache"] is False
    assert env["desatualizado"] is False
    assert env["fonte"].startswith("Open-Meteo")
    dados = env["dados"]
    assert dados["atual"]["temperatura_c"] == 29.4
    assert dados["atual"]["umidade_pct"] == 63.0
    assert dados["atual"]["pressao_mb"] == 979.2
    assert dados["atual"]["vento_ms"] == 1.8
    assert dados["atual"]["probabilidade_chuva_pct"] is not None
    assert dados["localidade"]["fuso_horario"] == "America/Sao_Paulo"
    assert len(dados["horaria"]) == 22 * 24
    assert len(dados["diaria"]) == 22
    assert dados["unidades"]["vento_ms"].startswith("m/s")


def test_validacao_rejeita_estrutura_invalida():
    with pytest.raises(om.DadosInvalidos):
        om.validar({"lixo": 1})
    with pytest.raises(om.DadosInvalidos):
        om.validar({"current": {}, "hourly": {}, "daily": {}})


def test_resposta_invalida_nao_expoe_erro_interno(monkeypatch):
    _mock(monkeypatch, {"hourly": {"time": [1]}, "daily": {}})
    env = om.consultar(-10.2491, -48.3243)
    assert env["disponivel"] is False
    assert env["dados"] is None
    assert env["aviso"] == om.AVISO_INDISPONIVEL
    assert "Traceback" not in str(env) and "KeyError" not in str(env)


def test_valores_ausentes_viram_null_e_nao_dados_ficticios(monkeypatch, payload_valido):
    payload_valido["current"]["temperature_2m"] = None
    payload_valido["hourly"]["precipitation"][3] = None
    _mock(monkeypatch, payload_valido)
    dados = om.consultar(-10.2491, -48.3243)["dados"]
    assert dados["atual"]["temperatura_c"] is None
    assert dados["horaria"][3]["precipitacao_mm"] is None


def test_cache_evita_requisicoes_excessivas(monkeypatch, payload_valido):
    chamadas = _mock(monkeypatch, payload_valido)
    primeiro = om.consultar(-10.2491, -48.3243)
    segundo = om.consultar(-10.2491, -48.3243)
    assert chamadas["n"] == 1
    assert primeiro["em_cache"] is False
    assert segundo["em_cache"] is True
    assert segundo["disponivel"] is True


def test_cache_e_por_localidade_e_modo(monkeypatch, payload_valido):
    chamadas = _mock(monkeypatch, payload_valido)
    om.consultar(-10.2491, -48.3243)
    om.consultar(-23.55, -46.63)
    assert chamadas["n"] == 2


def test_forcar_ignora_cache(monkeypatch, payload_valido):
    chamadas = _mock(monkeypatch, payload_valido)
    om.consultar(-10.2491, -48.3243)
    atualizado = om.consultar(-10.2491, -48.3243, forcar=True)
    assert chamadas["n"] == 2
    assert atualizado["em_cache"] is False


def test_timeout_retorna_indisponivel_sem_vazar_detalhes(monkeypatch):
    _mock(monkeypatch, None, erro=TimeoutError("conexao 192.168.0.1:9999 segredo"))
    env = om.consultar(-10.2491, -48.3243)
    assert env["disponivel"] is False
    assert env["dados"] is None
    assert "192.168" not in str(env) and "segredo" not in str(env)
    assert env["aviso"] == om.AVISO_INDISPONIVEL
    assert om.estado()["ultima_falha"] is not None


def test_falha_com_cache_retorna_dados_reais_rotulados(monkeypatch, payload_valido):
    chamadas = _mock(monkeypatch, payload_valido)
    original = om.consultar(-10.2491, -48.3243)
    _mock(monkeypatch, None, erro=OSError("rede caiu"))
    env = om.consultar(-10.2491, -48.3243, forcar=True)
    assert chamadas["n"] == 1  # primeira chamada registrada
    assert env["disponivel"] is True
    assert env["em_cache"] is True
    assert env["desatualizado"] is True
    assert env["aviso"] == om.AVISO_CACHE
    assert env["dados"] == original["dados"]  # dado real, nao ficticio


def test_ultima_atualizacao_e_registrada(monkeypatch, payload_valido):
    _mock(monkeypatch, payload_valido)
    assert om.estado()["ultima_atualizacao"] is None
    om.consultar(-10.2491, -48.3243)
    estado = om.estado()
    assert estado["ultima_atualizacao"] is not None
    assert estado["total_consultas"] == 1
    assert estado["fuso_horario"] == "America/Sao_Paulo"
    assert C.RUNTIME.is_dir()
    assert (C.RUNTIME / "estado_tempo_real.json").is_file()


def test_busca_de_cidades(monkeypatch, payload_valido, payload_geocoding):
    _mock(monkeypatch, payload_valido, payload_geo=payload_geocoding)
    doc = om.buscar_cidades("Palmas")
    assert doc["disponivel"] is True
    assert len(doc["resultados"]) == 2
    assert doc["resultados"][0]["latitude"] == -10.2491
    primeira = om.primeira_localidade("Palmas")
    assert primeira["nome"] == "Palmas"


def test_busca_de_cidades_com_nome_curto(monkeypatch, payload_valido):
    chamadas = _mock(monkeypatch, payload_valido)
    doc = om.buscar_cidades("P")
    assert doc["disponivel"] is False
    assert chamadas["n"] == 0


def test_falha_no_geocoding_nao_expoe_erro(monkeypatch, payload_valido):
    _mock(monkeypatch, payload_valido, erro=TimeoutError("timeout interno xyz"))
    doc = om.buscar_cidades("Palmas")
    assert doc["disponivel"] is False
    assert doc["resultados"] == []
    assert "xyz" not in str(doc)


# ---------------------------------------------------------------------------
# Endpoints (integracao)
# ---------------------------------------------------------------------------
@pytest.fixture
def cliente(monkeypatch, payload_valido, payload_geocoding):
    _mock(monkeypatch, payload_valido, payload_geo=payload_geocoding)
    with TestClient(app) as c:
        yield c


def test_endpoint_tempo_real(cliente):
    r = cliente.get("/api/tempo-real")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["disponivel"] is True
    assert corpo["dados"]["atual"]["temperatura_c"] == 29.4
    assert corpo["localidade_selecionada"]["nome"] == "Palmas, TO"
    assert corpo["ultima_atualizacao"] is not None


def test_endpoint_valida_latitude(cliente):
    assert cliente.get("/api/tempo-real?lat=200&lon=0").status_code == 422
    assert cliente.get("/api/tempo-real?lat=-10").status_code == 422  # falta lon


def test_endpoint_aceita_coordenadas(cliente):
    r = cliente.get("/api/tempo-real?lat=-23.55&lon=-46.63")
    assert r.status_code == 200
    assert "-23.550" in r.json()["localidade_selecionada"]["nome"]


def test_endpoint_aceita_cidade(cliente):
    r = cliente.get("/api/tempo-real?cidade=Palmas")
    assert r.status_code == 200
    assert r.json()["localidade_selecionada"]["nome"].startswith("Palmas")


def test_endpoint_cidade_inexistente(cliente, monkeypatch):
    _mock(monkeypatch, {}, payload_geo={"results": []})
    r = cliente.get("/api/tempo-real?cidade=CidadeInexistenteXYZ")
    assert r.status_code == 422


def test_endpoint_atualizar_forca_consulta(cliente):
    r = cliente.post("/api/tempo-real/atualizar")
    assert r.status_code == 200
    assert r.json()["em_cache"] is False


def test_endpoint_localidades(cliente):
    r = cliente.get("/api/tempo-real/localidades?nome=Palmas")
    assert r.status_code == 200
    assert len(r.json()["resultados"]) == 2
    assert cliente.get("/api/tempo-real/localidades?nome=P").status_code == 422


def test_endpoint_estado(cliente):
    r = cliente.get("/api/tempo-real/estado")
    assert r.status_code == 200
    assert r.json()["ttl_cache_s"] == 15 * 60


def test_endpoint_compatibilidade_nao_faz_requisicao(cliente, monkeypatch):
    chamadas = _mock(monkeypatch, {"results": []})
    r = cliente.get("/api/tempo-real/compatibilidade")
    assert r.status_code == 200
    assert r.json()["conclusao"]["veredito"] == "manter_separadas"
    assert chamadas["n"] == 0


def test_endpoint_origens_identifica_as_fontes(cliente):
    r = cliente.get("/api/previsoes-origens")
    assert r.status_code == 200
    corpo = r.json()
    fontes = {f["id"]: f for f in corpo["fontes"]}
    assert fontes["open_meteo"]["produzido_pela_ia_local"] is False
    assert fontes["ia_local"]["produzido_pela_ia_local"] is True
    assert fontes["ia_local"]["data_prevista"] == "2019-12-01"
    assert corpo["compatibilidade"]["alimentar_modelo_automaticamente"] is False
    assert "NAO" in corpo["aviso"]
    assert fontes["open_meteo"]["previsao_hoje_mm"] is not None


def test_endpoint_origens_sem_api_disponivel(monkeypatch, payload_valido):
    _mock(monkeypatch, None, erro=TimeoutError("falha"))
    with TestClient(app) as c:
        r = c.get("/api/previsoes-origens")
        assert r.status_code == 200
        fontes = {f["id"]: f for f in r.json()["fontes"]}
        assert fontes["open_meteo"]["disponivel"] is False
        assert fontes["open_meteo"]["previsao_hoje_mm"] is None
        assert fontes["ia_local"]["produzido_pela_ia_local"] is True  # IA local intacta


def test_novas_rotas_nao_contem_nan(cliente):
    for rota in ("/api/tempo-real", "/api/previsoes-origens", "/api/tempo-real/compatibilidade"):
        texto = cliente.get(rota).text
        assert "NaN" not in texto and "Infinity" not in texto, rota


def test_rotas_antigas_continuam_funcionando(cliente):
    for rota in ("/api/saude", "/api/dashboard", "/api/modelos", "/api/previsao", "/api/historico", "/api/treinamento"):
        assert cliente.get(rota).status_code == 200, rota


def test_cenario_experimental_exige_confirmacao(cliente):
    r = cliente.post("/api/previsao-local-cenario", json={})
    assert r.status_code == 200
    assert r.json()["disponivel"] is False
    assert r.json()["experimental"] is True


@pytest.mark.skipif(not C.METADATA.is_file(), reason="modelos locais nao treinados")
def test_cenario_experimental_usando_somente_passado(cliente, monkeypatch, payload_valido):
    _mock(monkeypatch, payload_valido)
    r = cliente.post(
        "/api/previsao-local-cenario", json={"confirmar": True, "janela": 7}
    )
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["disponivel"] is True
    assert corpo["oficial"] is False and corpo["experimental"] is True
    assert corpo["produzido_pela_ia_local"] is True
    assert corpo["nao_e_previsao_da_open_meteo"] is True
    assert corpo["usa_informacao_futura_como_entrada"] is False
    assert corpo["janela"] == 7
    assert corpo["estimativa_mm"] >= 0
    assert len(corpo["avisos"]) >= 3
    assert "PASSADAS" in corpo["entradas"]
