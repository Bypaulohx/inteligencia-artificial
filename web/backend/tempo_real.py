# web/backend/tempo_real.py
"""Rotas da integracao Open-Meteo + comparacao explicita de origens.

Todas as rotas sao ADITIVAS (APIRouter incluido em app.py). Nenhuma rota,
modelo ou resultado historico existente e alterado.

As duas previsoes (Open-Meteo x IA local) sao mantidas SEPARADAS e rotuladas:
a previsao da API externa JAMAIS e apresentada como produzida pela IA local.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from fastapi import APIRouter, Body, HTTPException, Query

from . import compatibilidade, configuracao as C, open_meteo as om, previsao
from .estado import ESTADO
from .util import limpar

registro = logging.getLogger("tempo_real")

router = APIRouter(tags=["Tempo real (Open-Meteo)"])


def _resolver_localidade(
    lat: float | None, lon: float | None, cidade: str | None
) -> dict:
    if cidade:
        achado = om.primeira_localidade(cidade)
        if achado:
            sufixo = achado.get("regiao") or achado.get("pais") or ""
            return {
                "nome": f"{achado['nome']}, {sufixo}" if sufixo else str(achado["nome"]),
                "latitude": achado["latitude"],
                "longitude": achado["longitude"],
            }
        raise HTTPException(
            status_code=422,
            detail="Nao foi possivel localizar a cidade. Tente outro nome ou informe latitude e longitude.",
        )
    if lat is not None or lon is not None:
        if lat is None or lon is None:
            raise HTTPException(status_code=422, detail="Informe latitude E longitude.")
        return {"nome": f"({lat:.3f}, {lon:.3f})", "latitude": lat, "longitude": lon}
    return {
        "nome": om.PALMAS["nome"],
        "latitude": om.PALMAS["latitude"],
        "longitude": om.PALMAS["longitude"],
    }


def _com_localidade(envelope: dict, local: dict) -> dict:
    envelope["localidade_selecionada"] = local
    return limpar(envelope)


# ---------------------------------------------------------------------------
# Condicoes atuais + previsao horaria / diaria
# ---------------------------------------------------------------------------
@router.get("/api/tempo-real")
def tempo_real(
    lat: float | None = Query(None, ge=-90, le=90, description="Latitude"),
    lon: float | None = Query(None, ge=-180, le=180, description="Longitude"),
    cidade: str | None = Query(None, max_length=80, description="Busca por nome da cidade"),
):
    local = _resolver_localidade(lat, lon, cidade)
    return _com_localidade(om.consultar(local["latitude"], local["longitude"]), local)


@router.post("/api/tempo-real/atualizar")
def atualizar_tempo_real(
    lat: float | None = Query(None, ge=-90, le=90),
    lon: float | None = Query(None, ge=-180, le=180),
    cidade: str | None = Query(None, max_length=80),
):
    """Forca nova consulta (ignora cache) para o botao 'Atualizar'."""
    local = _resolver_localidade(lat, lon, cidade)
    envelope = om.consultar(local["latitude"], local["longitude"], forcar=True)
    return _com_localidade(envelope, local)


@router.get("/api/tempo-real/localidades")
def localidades(nome: str = Query(..., min_length=2, max_length=80)):
    return limpar(om.buscar_cidades(nome))


@router.get("/api/tempo-real/estado")
def estado_tempo_real():
    """Horario da ultima atualizacao, falhas e configuracao de cache."""
    return limpar(om.estado())


@router.get("/api/tempo-real/compatibilidade")
def compatibilidade_open_meteo():
    """Auditoria calculada (sem nova requisicao de rede)."""
    return compatibilidade.avaliar(om.ultimo_em_cache())


# ---------------------------------------------------------------------------
# Origens separadas (ponto fundamental)
# ---------------------------------------------------------------------------
@router.get("/api/previsoes-origens")
def previsoes_origens(
    lat: float | None = Query(None, ge=-90, le=90),
    lon: float | None = Query(None, ge=-180, le=180),
    cidade: str | None = Query(None, max_length=80),
):
    local = _resolver_localidade(lat, lon, cidade)
    envelope = om.consultar(local["latitude"], local["longitude"])
    diaria = (envelope.get("dados") or {}).get("diaria") or []
    hoje = diaria[0] if diaria else None
    amanha = diaria[1] if len(diaria) > 1 else None

    ia = previsao.montar_previsao(ESTADO)

    fontes = [
        {
            "id": "open_meteo",
            "rotulo": "Open-Meteo",
            "origem": (
                "API externa de previsao numerica (api.open-meteo.com). "
                "NAO foi produzida pelos modelos de IA deste sistema."
            ),
            "produzido_pela_ia_local": False,
            "disponivel": bool(envelope.get("disponivel")),
            "em_cache": bool(envelope.get("em_cache")),
            "previsao_hoje_mm": hoje["precipitacao_mm"] if hoje else None,
            "previsao_amanha_mm": amanha["precipitacao_mm"] if amanha else None,
            "data_amanha": amanha["data"] if amanha else None,
            "probabilidade_amanha_pct": (
                amanha["probabilidade_chuva_pct"] if amanha else None
            ),
            "aviso": envelope.get("aviso"),
        },
        {
            "id": "ia_local",
            "rotulo": "IA local (modelos INMET)",
            "origem": (
                "Modelos treinados com observacoes REAIS do INMET (estacao A009), "
                "com a janela historica original. Nao utiliza dados da Open-Meteo."
            ),
            "produzido_pela_ia_local": True,
            "disponivel": ia.get("estimativa_mm") is not None,
            "data_prevista": ia.get("data_prevista"),
            "ultima_observacao": ia.get("ultima_observacao"),
            "estimativa_mm": ia.get("estimativa_mm"),
            "melhor_modelo_rotulo": ia.get("melhor_modelo_rotulo"),
            "aviso": (
                "Previsao relativa a ultima observacao da serie historica "
                "(2019-11-30); nao e uma previsao em tempo real."
            ),
        },
    ]

    auditoria = compatibilidade.avaliar(envelope.get("dados"))
    return limpar(
        {
            "gerado_em": envelope.get("consultado_em"),
            "localidade": local,
            "fontes": fontes,
            "compatibilidade": auditoria["conclusao"],
            "aviso": (
                "As previsoes tem origens distintas e NAO sao combinadas. "
                "A previsao da Open-Meteo nao foi produzida pela IA local, "
                "e nenhum dado recente foi usado para retreinar os modelos."
            ),
        }
    )


# ---------------------------------------------------------------------------
# Cenario EXPERIMENTAL (opt-in): inferencia local somente com dados PASSADOS
# ---------------------------------------------------------------------------
def _agregar_passado(dados: dict, janela: int) -> list[tuple[str, list[float]]]:
    """Reproduz a agregacao INMET (soma da chuva, medias das demais) SOBRE
    horas PASSADAS da Open-Meteo. Nenhuma hora futura entra aqui."""
    grupos: dict[str, list[dict]] = {}
    for hora in dados.get("horaria", []):
        dia = str(hora.get("horario", ""))[:10]
        if dia:
            grupos.setdefault(dia, []).append(hora)

    hoje = om._hoje_local()
    dias = sorted(d for d in grupos if d < hoje)  # SOMENTE PASSADO
    linhas: list[tuple[str, list[float]]] = []
    for dia in dias:
        itens = grupos[dia]

        def agregar(campo: str, tipo: str):
            valores = [i[campo] for i in itens if i.get(campo) is not None]
            if not valores:
                return None
            return sum(valores) if tipo == "soma" else sum(valores) / len(valores)

        linha = [
            agregar("precipitacao_mm", "soma"),
            agregar("temperatura_c", "media"),
            agregar("umidade_pct", "media"),
            agregar("pressao_mb", "media"),
            agregar("vento_ms", "media"),
        ]
        if all(v is not None for v in linha):
            linhas.append((dia, [float(v) for v in linha]))
    return linhas[-janela:]


def _cenario_indisponivel(aviso: str) -> dict:
    return limpar(
        {
            "disponivel": False,
            "experimental": True,
            "oficial": False,
            "origem": "ia_local_cenario_open_meteo",
            "produzido_pela_ia_local": True,
            "aviso": aviso,
        }
    )


@router.post("/api/previsao-local-cenario")
def previsao_local_cenario(corpo: dict | None = Body(default=None)):
    """Inferencia local EXPERIMENTAL, desativada por padrao.

    Exige ``confirmar: true``. Usa APENAS dias passados (``past_days``) da
    Open-Meteo, agregados no mesmo esquema do INMET. Nao retreina, nao altera
    artefatos e NAO usa previsoes futuras como entrada. Nao e previsao oficial.
    """
    corpo = corpo or {}
    if not corpo.get("confirmar"):
        return _cenario_indisponivel(
            "Cenario experimental exige confirmacao explicita (confirmar: true)."
        )
    try:
        janela = int(corpo.get("janela", C.JANELA_MAXIMA))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="Janela invalida.") from None
    if janela not in C.JANELAS:
        raise HTTPException(status_code=422, detail="A janela deve ser 7 ou 14 dias.")

    try:
        envelope = om.consultar(
            om.PALMAS["latitude"], om.PALMAS["longitude"], modo="passado"
        )
        if not envelope.get("disponivel") or not envelope.get("dados"):
            return _cenario_indisponivel(envelope.get("aviso") or om.AVISO_INDISPONIVEL)

        bundle = previsao.carregar_bundle()
        if not bundle or not bundle.get("disponivel"):
            return _cenario_indisponivel(
                "Os modelos locais ainda nao foram treinados nesta instalacao."
            )

        linhas = _agregar_passado(envelope["dados"], janela)
        if len(linhas) < janela:
            return _cenario_indisponivel(
                "Historico passado insuficiente para montar a janela solicitada."
            )

        matriz = np.asarray([linha for _dia, linha in linhas], dtype=float)
        escalada = (matriz - bundle["media"]) / bundle["desvio"]
        x = escalada[None, :, :]  # (1, janela, 5)
        alvo = pd.Timestamp(linhas[-1][0]) + pd.Timedelta(days=1)
        calendario = previsao._calendario(alvo)

        geral = (ESTADO.metricas or {}).get("geral", [])
        melhor = (
            min(geral, key=lambda item: item.get("rmse", float("inf")))["modelo"]
            if geral
            else None
        )
        if melhor not in bundle["modelos"]:
            melhor = next(iter(bundle["modelos"]))

        from src import rede_lstm, rede_mlp, regressao_linear

        modelo = bundle["modelos"][melhor]
        if melhor == "lstm":
            bruto = rede_lstm.prever(modelo, x, calendario)
        elif melhor == "regressao_linear":
            bruto = regressao_linear.prever(modelo, x, calendario)
        else:
            bruto = rede_mlp.prever(modelo, x, calendario)
        mm = float(max(np.asarray(bruto, dtype=float).reshape(-1)[0], 0.0))

        return limpar(
            {
                "disponivel": True,
                "experimental": True,
                "oficial": False,
                "origem": "ia_local_cenario_open_meteo",
                "produzido_pela_ia_local": True,
                "nao_e_previsao_da_open_meteo": True,
                "modelo": melhor,
                "janela": janela,
                "data_prevista": alvo.strftime("%Y-%m-%d"),
                "ultimo_dia_usado": linhas[-1][0],
                "estimativa_mm": mm,
                "entradas": (
                    "Agregados diarios de horas PASSADAS (past_days) da Open-Meteo, "
                    "convertidos para o esquema/unidades do INMET. Nenhuma previsao "
                    "futura foi usada como entrada do modelo."
                ),
                "usa_informacao_futura_como_entrada": False,
                "avisos": [
                    "Resultado EXPERIMENTAL e NAO calibrado: os dados de entrada vem de "
                    "modelo numerico (NWP), nao da estacao INMET usada no treino.",
                    "O StandardScaler foi ajustado apenas em 2016-2019; esta inferencia "
                    "esta fora do dominio de calibracao e NAO e comparavel as metricas de teste.",
                    "NAO e previsao oficial. A previsao oficial da IA local permanece "
                    "baseada exclusivamente em observacoes reais do INMET.",
                    "Os modelos e resultados historicos NAO foram modificados.",
                ],
            }
        )
    except Exception as erro:
        registro.warning("Falha no cenario experimental: %s", erro)
        return _cenario_indisponivel(om.AVISO_INDISPONIVEL)
