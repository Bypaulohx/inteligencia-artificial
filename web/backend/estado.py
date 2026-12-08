# web/backend/estado.py
"""Estado em memoria do servidor: metricas, modelos carregados e controle
de treinamento (impede execucoes simultaneas).
"""
from __future__ import annotations

import json
import threading
from datetime import datetime

from . import configuracao as C
from .util import limpar


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _ler_json(caminho):
    return json.loads(caminho.read_text(encoding="utf-8"))


class Estado:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.treinamento: dict = {
            "status": "ocioso",  # ocioso | em_execucao | concluido | erro
            "mensagem": "Nenhum treinamento executado nesta sessao.",
            "iniciado_em": None,
            "finalizado_em": None,
            "resultados": None,
            "erro": None,
        }
        self.metricas: dict | None = None
        self.bundle: dict | None = None
        self.previsoes_teste: dict | None = None
        self.fonte_metricas: str = "nenhuma"

    # ---- controle de concorrencia -------------------------------------
    def iniciar(self) -> bool:
        """Reserva o treinamento. Retorna False se ja houver um em execucao."""
        with self._lock:
            if self.treinamento["status"] == "em_execucao":
                return False
            self.treinamento = {
                "status": "em_execucao",
                "mensagem": "Treinamento em execucao.",
                "iniciado_em": _agora(),
                "finalizado_em": None,
                "resultados": None,
                "erro": None,
            }
            return True

    def concluir(self, resultados: list[dict]) -> None:
        with self._lock:
            self.treinamento = {
                "status": "concluido",
                "mensagem": "Treinamento concluido com sucesso.",
                "iniciado_em": self.treinamento["iniciado_em"],
                "finalizado_em": _agora(),
                "resultados": limpar(resultados),
                "erro": None,
            }

    def falhar(self, erro: str) -> None:
        with self._lock:
            self.treinamento = {
                "status": "erro",
                "mensagem": "O treinamento falhou.",
                "iniciado_em": self.treinamento["iniciado_em"],
                "finalizado_em": _agora(),
                "resultados": None,
                "erro": str(erro),
            }

    def status(self) -> dict:
        with self._lock:
            return dict(self.treinamento)

    # ---- carregamento dos artefatos reais ------------------------------
    def recarregar(self) -> None:
        from . import previsao  # import tardio evita ciclo

        if C.METRICAS_RUNTIME.is_file():
            self.metricas = limpar(_ler_json(C.METRICAS_RUNTIME))
            self.fonte_metricas = "treinamento_executado"
        elif C.METRICAS_COMITIDAS.is_file():
            self.metricas = limpar(_ler_json(C.METRICAS_COMITIDAS))
            self.fonte_metricas = "resultados_originais_do_projeto"
        else:
            self.metricas = None
            self.fonte_metricas = "nenhuma"

        if C.PREVISOES_TESTE.is_file():
            self.previsoes_teste = limpar(_ler_json(C.PREVISOES_TESTE))
        else:
            self.previsoes_teste = None

        self.bundle = previsao.carregar_bundle()


ESTADO = Estado()
