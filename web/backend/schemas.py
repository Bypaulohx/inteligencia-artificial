# web/backend/schemas.py
"""Modelos Pydantic usados na validacao/documentacao da API."""
from __future__ import annotations

from pydantic import BaseModel


class Erro(BaseModel):
    erro: str
    detalhe: str | None = None


class StatusTreinamento(BaseModel):
    status: str
    mensagem: str
    iniciado_em: str | None = None
    finalizado_em: str | None = None
    erro: str | None = None
    resultados: list | None = None
