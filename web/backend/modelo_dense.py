# web/backend/modelo_dense.py
"""Modelo 'Dense': rede feed-forward rasa (uma camada densa oculta).

Reaproveita o treinamento/early-stopping de ``src/rede_mlp.py`` (sklearn),
variando apenas a arquitetura: uma unica camada oculta. Assim o sistema
oferece, de forma distinta, 'Dense' (1 camada) e 'MLP' (2 camadas), conforme
a metodologia do artigo.
"""
from __future__ import annotations

from src import rede_mlp


def treinar(*args, camadas: tuple[int, ...] = (16,), semente: int = 42, **kwargs):
    return rede_mlp.treinar(*args, camadas=camadas, semente=semente, **kwargs)


def prever(modelo, entradas, calendario):
    return rede_mlp.prever(modelo, entradas, calendario)
