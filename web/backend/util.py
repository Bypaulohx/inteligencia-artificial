# web/backend/util.py
"""Conversao segura de valores numpy/NaN para JSON estritamente valido."""
from __future__ import annotations

import math

import numpy as np


def nativo(valor):
    if isinstance(valor, (np.floating, float)):
        numero = float(valor)
        return numero if math.isfinite(numero) else None
    if isinstance(valor, (np.integer,)):
        return int(valor)
    if isinstance(valor, (np.bool_,)):
        return bool(valor)
    if isinstance(valor, (bool, int, str)) or valor is None:
        return valor
    if isinstance(valor, np.ndarray):
        return [nativo(v) for v in valor.tolist()]
    return str(valor)


def limpar(objeto):
    """Substitui NaN/Inf por None e converte escalares numpy em tipos nativos.

    Navegadores rejeitam ``NaN``/``Infinity`` em JSON; esta funcao garante que
    toda resposta da API e todo arquivo salvo sejam JSON valido.
    """
    if isinstance(objeto, dict):
        return {chave: limpar(valor) for chave, valor in objeto.items()}
    if isinstance(objeto, (list, tuple, set)):
        return [limpar(valor) for valor in objeto]
    if isinstance(objeto, (np.floating, float)):
        numero = float(objeto)
        return numero if math.isfinite(numero) else None
    if isinstance(objeto, (np.integer, np.bool_, np.ndarray)):
        return nativo(objeto)
    return objeto
