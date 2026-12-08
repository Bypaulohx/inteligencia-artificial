# web/backend/app.py
"""API FastAPI do sistema de previsao de chuva.

Expoe dados reais, metricas reais, previsao do proximo dia e treinamento sob
demanda (com controle para evitar execucoes simultaneas). Nenhuma previsao ou
metrica e inventada: quando nao ha dados/modelos, a API informa isso.
"""
from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import configuracao as C, dados, estado, previsao, schemas, tempo_real
from .estado import ESTADO
from .util import limpar


@asynccontextmanager
async def lifespan(app: FastAPI):
    ESTADO.recarregar()
    yield


app = FastAPI(
    title="Sistema de Previsao de Chuva com IA - Palmas/TO (INMET)",
    version="1.0.0",
    description=(
        "Analise meteorologica e previsao de precipitacao diaria com series "
        "temporais e redes neurais. Metodologia: Augusto Carvalho Soares (2022) "
        "e relatorio 'Previsao da Precipitacao Diaria em Palmas-TO'."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_ERROS = {400: {"model": schemas.Erro}, 409: {"model": schemas.Erro}, 503: {"model": schemas.Erro}}
_PADRAO_DATA = r"^\d{4}-\d{2}-\d{2}$"


@app.exception_handler(dados.ErroPeriodo)
async def _erro_periodo(request, exc: dados.ErroPeriodo):
    return JSONResponse(status_code=400, content={"erro": str(exc)})


@app.exception_handler(FileNotFoundError)
async def _sem_dados(request, exc: FileNotFoundError):
    return JSONResponse(status_code=503, content={"erro": str(exc)})


# --------------------------------------------------------------------------
# Saude / disponibilidade
# --------------------------------------------------------------------------
@app.get("/api/saude", responses=_ERROS)
def saude():
    quadro = dados.serie()  # levanta FileNotFoundError -> 503 se ausente
    ini, fim = dados.limites()
    return limpar(
        {
            "status": "ok",
            "dados_disponiveis": True,
            "registros": int(len(quadro)),
            "periodo": {"inicio": ini, "fim": fim},
            "modelos_treinados": bool(ESTADO.bundle and ESTADO.bundle.get("disponivel")),
            "fonte_metricas": ESTADO.fonte_metricas,
            "status_treinamento": ESTADO.status()["status"],
            "estacao": "A009 - PALMAS/TO (INMET)",
        }
    )


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
@app.get("/api/dashboard", responses=_ERROS)
def dashboard(
    inicio: str | None = Query(None, pattern=_PADRAO_DATA, description="Inicio AAAA-MM-DD"),
    fim: str | None = Query(None, pattern=_PADRAO_DATA, description="Fim AAAA-MM-DD"),
):
    resumo = dados.resumo(inicio, fim)
    prev = previsao.montar_previsao(ESTADO)
    return limpar(
        {
            "resumo": resumo,
            "previsao_proximo_dia": {
                "data_prevista": prev["data_prevista"],
                "estimativa_mm": prev["estimativa_mm"],
                "melhor_modelo": prev["melhor_modelo"],
                "melhor_modelo_rotulo": prev["melhor_modelo_rotulo"],
            },
            "melhor_modelo": {
                "nome": prev["melhor_modelo"],
                "rotulo": prev["melhor_modelo_rotulo"],
                "rmse": prev["melhor_rmse"],
            },
            "modelos_treinados": prev["modelos_treinados"],
            "avisos": prev["avisos"],
        }
    )


# --------------------------------------------------------------------------
# Analise historica
# --------------------------------------------------------------------------
@app.get("/api/historico", responses=_ERROS)
def historico(
    inicio: str | None = Query(None, pattern=_PADRAO_DATA, description="Inicio AAAA-MM-DD"),
    fim: str | None = Query(None, pattern=_PADRAO_DATA, description="Fim AAAA-MM-DD"),
):
    return dados.historico(inicio, fim)


# --------------------------------------------------------------------------
# Comparacao dos modelos
# --------------------------------------------------------------------------
@app.get("/api/modelos")
def modelos():
    metricas = ESTADO.metricas
    if not metricas or not metricas.get("geral"):
        return limpar(
            {
                "disponivel": False,
                "aviso": "Nenhuma metrica disponivel. Execute um treinamento.",
                "geral": [],
                "por_recorte": [],
            }
        )
    geral = metricas["geral"]
    melhor = min(geral, key=lambda item: item.get("rmse", float("inf")))
    return limpar(
        {
            "disponivel": True,
            "geral": geral,
            "por_recorte": metricas.get("por_recorte", []),
            "melhor_modelo": melhor["modelo"],
            "melhor_rmse": melhor.get("rmse"),
            "fonte": ESTADO.fonte_metricas,
            "rotulos": C.NOMES_MODELOS,
        }
    )


# --------------------------------------------------------------------------
# Previsao
# --------------------------------------------------------------------------
@app.get("/api/previsao", responses=_ERROS)
def previsao_proximo_dia():
    return previsao.montar_previsao(ESTADO)


# --------------------------------------------------------------------------
# Treinamento (com trava contra execucoes simultaneas)
# --------------------------------------------------------------------------
def _rodar_treinamento() -> None:
    try:
        from . import treinamento_web

        resultado = treinamento_web.executar()
        ESTADO.concluir(resultado["metricas"]["geral"])
        ESTADO.recarregar()
    except Exception as erro:  # falha e registrada, nunca derruba o servidor
        ESTADO.falhar(str(erro))


@app.get("/api/treinamento", response_model=schemas.StatusTreinamento)
def status_treinamento():
    atual = ESTADO.status()
    return {**atual, "mensagem": atual["mensagem"]}


@app.post(
    "/api/treinamento",
    status_code=202,
    response_model=schemas.StatusTreinamento,
    responses={**_ERROS, 202: {"model": schemas.StatusTreinamento}},
)
def iniciar_treinamento():
    if not ESTADO.iniciar():
        raise HTTPException(
            status_code=409,
            detail="Ja existe um treinamento em execucao. Aguarde a conclusao.",
        )
    faltantes = []
    for nome in ("numpy", "pandas", "sklearn", "torch", "joblib"):
        try:
            __import__(nome)
        except ImportError:
            faltantes.append(nome)
    if faltantes:
        mensagem = f"Dependencias de ML ausentes: {', '.join(faltantes)}."
        ESTADO.falhar(mensagem)
        raise HTTPException(status_code=503, detail=mensagem)
    threading.Thread(target=_rodar_treinamento, daemon=True).start()
    return ESTADO.status()


# --------------------------------------------------------------------------
# Figuras reais (PNG) - lista branca evita path traversal
# --------------------------------------------------------------------------
IMAGENS_PERMITIDAS = {
    "precipitacao_mensal.png",
    "correlacao_diaria.png",
    "previsao_teste.png",
    "rmse_teste.png",
}


def _caminho_imagem(nome: str):
    if nome not in IMAGENS_PERMITIDAS:
        return None
    for pasta in (C.FIGURAS_DIR, C.IMAGENS_COMITIDAS):
        candidato = pasta / nome
        if candidato.is_file():
            return candidato
    return None


@app.get("/api/imagens")
def listar_imagens():
    return {"imagens": [n for n in sorted(IMAGENS_PERMITIDAS) if _caminho_imagem(n)]}


@app.get("/api/imagens/{nome}")
def obter_imagem(nome: str):
    caminho = _caminho_imagem(nome)
    if caminho is None:
        raise HTTPException(status_code=404, detail="Imagem nao encontrada.")
    return FileResponse(str(caminho), media_type="image/png")


# --------------------------------------------------------------------------
# Integracao meteorologica em tempo real (Open-Meteo) - rotas ADITIVAS.
# Registradas antes do mount do frontend para nao serem sombreadas.
# --------------------------------------------------------------------------
app.include_router(tempo_real.router)


# --------------------------------------------------------------------------
# Frontend compilado (integracao). Deve ser a ultima rota/montagem.
# --------------------------------------------------------------------------
if C.FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(C.FRONTEND_DIST), html=True), name="frontend")
else:

    @app.get("/", include_in_schema=False)
    def _raiz():
        return {
            "mensagem": (
                "Frontend ainda nao compilado. Em web/frontend execute "
                "'npm install' e 'npm run build' (ou 'npm run dev' para desenvolvimento). "
                "A API esta disponivel em /api e a documentacao em /docs."
            )
        }
