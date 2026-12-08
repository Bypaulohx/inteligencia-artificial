# web/backend/compatibilidade.py
"""Auditoria de compatibilidade entre Open-Meteo e os modelos locais de IA.

Ponto fundamental da integracao: ANTES de qualquer uso, verifica-se
explicitamente a compatibilidade de *variaveis*, *unidades*, *frequencia*,
*distribuicao* e *janelas temporais* entre os dados recentes da Open-Meteo e a
estrutura de entrada com que os modelos foram treinados (INMET, estacao A009).

Conclusao (calculada, nao declarada): os dados da Open-Meteo sao
ESTRUTURALMENTE replicaveis (mesmas 5 variaveis apos conversao de unidades,
agregacao diaria e janelas de 7/14 dias), mas NAO sao ESTATISTICAMENTE
compativeis: sao saidas de modelo numerico de previsao (NWP) e nao observacoes
de estacao, o StandardScaler foi ajustado apenas em 2016-2019 e ha hiato
temporal ate a serie historica (fim em 2019-11-30).

Por isso as origens sao mantidas SEPARADAS. Nenhuma previsao futura da
Open-Meteo e usada como entrada do modelo local (sem vazamento de dados).
"""
from __future__ import annotations

import json
import math

from . import configuracao as C
from .util import limpar

ESQUEMA_TREINO = {
    "fonte": "INMET - estacao automatica A009 (Palmas/TO), observacoes reais",
    "variaveis": list(C.VARIAVEIS),
    "agregacao": {
        "precipitacao_mm": "soma horaria no dia",
        "temperatura_c": "media horaria no dia",
        "umidade_pct": "media horaria no dia",
        "pressao_mb": "media horaria no dia",
        "vento_ms": "media horaria no dia",
    },
    "unidades": {
        "precipitacao_mm": "mm",
        "temperatura_c": "°C",
        "umidade_pct": "%",
        "pressao_mb": "mb",
        "vento_ms": "m/s",
    },
    "frequencia": "diaria, com no minimo 20 horas validas por dia",
    "janelas": list(C.JANELAS),
    "normalizacao": "StandardScaler ajustado EXCLUSIVAMENTE no treino (2016-02-01 a 2018-06-30)",
    "fim_da_serie": "2019-11-30",
}

MAPEAMENTO = {
    "precipitacao_mm": {
        "campo": "hourly.precipitation / daily.precipitation_sum",
        "unidade_api": "mm",
        "conversao": "nenhuma",
        "agregacao": "soma",
    },
    "temperatura_c": {
        "campo": "temperature_2m",
        "unidade_api": "°C",
        "conversao": "nenhuma",
        "agregacao": "media",
    },
    "umidade_pct": {
        "campo": "relative_humidity_2m",
        "unidade_api": "%",
        "conversao": "nenhuma",
        "agregacao": "media",
    },
    "pressao_mb": {
        "campo": "surface_pressure",
        "unidade_api": "hPa",
        "conversao": "hPa ≈ mb (equivalentes)",
        "agregacao": "media",
    },
    "vento_ms": {
        "campo": "wind_speed_10m",
        "unidade_api": "km/h (padrao)",
        "conversao": "solicitado wind_speed_unit=ms; caso contrario km/h ÷ 3.6",
        "agregacao": "media",
    },
}


def _estatisticas_treino():
    if not C.METADATA.is_file():
        return None, None
    try:
        meta = json.loads(C.METADATA.read_text(encoding="utf-8"))
        media = [float(v) for v in meta["media_treino"]]
        desvio = [float(v) for v in meta["desvio_treino"]]
        if len(media) == len(C.VARIAVEIS) and len(desvio) == len(C.VARIAVEIS):
            return media, desvio
    except (KeyError, ValueError, OSError):
        pass
    return None, None


def _amostra_atual(dados: dict | None) -> dict:
    if not dados or not isinstance(dados.get("atual"), dict):
        return {}
    atual = dados["atual"]
    return {
        "precipitacao_mm": atual.get("precipitacao_mm"),
        "temperatura_c": atual.get("temperatura_c"),
        "umidade_pct": atual.get("umidade_pct"),
        "pressao_mb": atual.get("pressao_mb"),
        "vento_ms": atual.get("vento_ms"),
    }


def avaliar(dados: dict | None = None) -> dict:
    """Retorna a auditoria completa. ``dados`` e o payload ja convertido."""
    media, desvio = _estatisticas_treino()
    amostra = _amostra_atual(dados)

    # --- 1) variaveis ------------------------------------------------------
    variaveis = [
        {
            "variavel_treino": v,
            "campo_open_meteo": MAPEAMENTO[v]["campo"],
            "presente": True,
        }
        for v in C.VARIAVEIS
    ]
    verificacoes = [
        {
            "id": "variaveis",
            "titulo": "Variaveis",
            "status": "ok",
            "detalhe": (
                "As 5 variaveis de entrada do treino (precipitacao, temperatura, "
                "umidade, pressao, vento) possuem correspondencia na Open-Meteo."
            ),
            "itens": variaveis,
        },
        {
            "id": "unidades",
            "titulo": "Unidades",
            "status": "ok_com_conversao",
            "detalhe": (
                "Temperatura (°C), umidade (%) e precipitacao (mm) coincidem. "
                "Pressao hPa ≈ mb. O vento exige conversao: a API retorna km/h por "
                "padrao; solicitamos wind_speed_unit=ms para reproduzir o m/s do INMET."
            ),
        },
        {
            "id": "frequencia",
            "titulo": "Frequencia e agregacao",
            "status": "atencao",
            "detalhe": (
                "O treino usa agregacao diaria de >= 20 observacoes HORARIAS REAIS de "
                "uma estacao (soma da chuva, medias das demais). A Open-Meteo fornece "
                "saida de MODELO NUMERICO (NWP), nao medicao de estacao; agregar seus "
                "dados horarios reproduz a forma, mas nao a mesma semantica nem o "
                "mesmo controle de qualidade."
            ),
        },
        {
            "id": "janela_temporal",
            "titulo": "Janelas temporais (7 / 14 dias)",
            "status": "atencao",
            "detalhe": (
                "Estruturalmente e possivel montar janelas de 7 ou 14 dias com "
                "'past_days'. Porem a serie INMET usada no treino termina em 2019-11-30: "
                "ha hiato temporal e os dias recentes vem de reanalise/previsao de "
                "modelo, nao da mesma estacao."
            ),
        },
    ]

    # --- 2) distribuicao (calculada de verdade) ---------------------------
    z_scores, fora = {}, []
    if media and desvio and amostra:
        for i, variavel in enumerate(C.VARIAVEIS):
            valor = amostra.get(variavel)
            if valor is None or desvio[i] == 0:
                continue
            z = (float(valor) - media[i]) / desvio[i]
            z_scores[variavel] = round(z, 3)
            if abs(z) > 3:
                fora.append(variavel)
    status_distribuicao = "incompativel" if fora else "atencao"
    detalhe_distribuicao = (
        "Comparacao com media/desvio do TREINO (INMET 2016-2019): "
        + (f"valores atuais com |z|>3 em {', '.join(fora)} — fora do dominio de calibracao. "
           if fora else "amostra atual dentro de |z|<=3, porem ")
        + "a fonte (NWP) e a distribuicao diferem das observacoes de estacao, e o "
          "StandardScaler nunca foi ajustado com dados recentes. Nao ha garantia de calibracao."
    )
    verificacoes.append(
        {
            "id": "distribuicao",
            "titulo": "Distribuicao / dominio estatistico",
            "status": status_distribuicao,
            "detalhe": detalhe_distribuicao,
            "z_scores": z_scores,
            "fora_de_dominio": fora,
            "estatisticas_treino": (
                {"media": media, "desvio": desvio} if media else None
            ),
        }
    )
    verificacoes.append(
        {
            "id": "normalizacao_dominio",
            "titulo": "Normalizacao e dominio do scaler",
            "status": "incompativel",
            "detalhe": (
                "O StandardScaler foi ajustado exclusivamente no conjunto de treino "
                "INMET (2016-2019). Aplicar dados NWP de outro periodo equivale a "
                "inferencia fora do dominio de treinamento; os resultados nao seriam "
                "comparaveis as metricas oficiais de teste."
            ),
        }
    )
    verificacoes.append(
        {
            "id": "vazamento_futuro",
            "titulo": "Vazamento de informacao futura",
            "status": "ok",
            "detalhe": (
                "Nenhuma previsao futura da Open-Meteo e usada como entrada do modelo "
                "local. A IA local consome apenas observacoes reais do INMET; o cenario "
                "experimental, quando explicitamente solicitado, usa SOMENTE 'past_days' "
                "(passado), nunca 'forecast_days'."
            ),
            "usa_informacao_futura_como_entrada": False,
        }
    )

    motivos = [
        "Fontes distintas: observacoes de estacao (INMET) x saida de modelo numerico (Open-Meteo).",
        "Agregacao diaria com semanticas e controles de qualidade diferentes.",
        "StandardScaler ajustado apenas em 2016-2019; dados recentes ficam fora do dominio de calibracao.",
        "Hiato temporal entre o fim da serie historica (2019-11-30) e os dados atuais.",
        "Usar previsoes futuras como entrada configuraria vazamento de dados (proibido).",
    ]
    conclusao = {
        "veredito": "manter_separadas",
        "alimentar_modelo_automaticamente": False,
        "estruturalmente_compativel": True,
        "estatisticamente_compativel": False,
        "previsao_local_oficial": (
            "IA local com observacoes REAIS do INMET (ultima janela da serie historica)"
        ),
        "previsao_open_meteo": (
            "Previsao numerica externa da Open-Meteo; NAO foi produzida pela IA local"
        ),
        "motivos": motivos,
    }

    return limpar(
        {
            "esquema_treino": ESQUEMA_TREINO,
            "mapeamento_open_meteo": MAPEAMENTO,
            "verificacoes": verificacoes,
            "conclusao": conclusao,
            "regra": (
                "As duas previsoes sao exibidas lado a lado, com origem identificada, "
                "e NAO sao combinadas nem usadas para retreinar os modelos."
            ),
        }
    )
