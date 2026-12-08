# web/backend/configuracao.py
"""Caminhos e constantes do sistema web.

Todos os arquivos gerados em tempo de execucao ficam em ``web/runtime``,
isolados dos artefatos originais do projeto (que nunca sao sobrescritos).
"""
from __future__ import annotations

from pathlib import Path

# web/backend/configuracao.py -> parents[2] = raiz do repositorio
RAIZ = Path(__file__).resolve().parents[2]

# Artefatos REAIS ja existentes no repositorio (somente leitura)
DADOS_PROCESSADOS = RAIZ / "dados" / "processados"
SERIE_DIARIA = DADOS_PROCESSADOS / "serie_diaria.csv"
METRICAS_COMITIDAS = RAIZ / "resultados" / "metricas" / "metricas_teste.json"
IMAGENS_COMITIDAS = RAIZ / "resultados" / "imagens"
CONFIG_YAML = RAIZ / "config.yaml"
FRONTEND_DIST = RAIZ / "web" / "frontend" / "dist"

# Artefatos gerados pelo sistema web (novos, aditivos)
RUNTIME = RAIZ / "web" / "runtime"
MODELOS_DIR = RUNTIME / "modelos"
FIGURAS_DIR = RUNTIME / "figuras"
METRICAS_RUNTIME = RUNTIME / "metricas.json"
PREVISOES_TESTE = RUNTIME / "previsoes_teste.json"
METADATA = MODELOS_DIR / "metadata.json"

# Hiperparametros (identicos a metodologia original em src/treinamento.py)
SEMENTE = 42
JANELAS = (7, 14)
JANELA_MAXIMA = 14
CAMADAS_MLP = ((32,), (64, 32))
CAMADAS_DENSE = ((16,),)
UNIDADES_LSTM = (16, 32)

VARIAVEIS = [
    "precipitacao_mm",
    "temperatura_c",
    "umidade_pct",
    "pressao_mb",
    "vento_ms",
]
ROTULOS = {
    "precipitacao_mm": "Precipitacao (mm)",
    "temperatura_c": "Temperatura (C)",
    "umidade_pct": "Umidade (%)",
    "pressao_mb": "Pressao (mb)",
    "vento_ms": "Vento (m/s)",
}
NOMES_MODELOS = {
    "persistencia": "Persistencia",
    "climatologia_mensal": "Climatologia mensal",
    "regressao_linear": "Regressao Linear",
    "dense": "Dense",
    "mlp": "MLP",
    "lstm": "LSTM",
}
