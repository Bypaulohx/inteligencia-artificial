from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.preprocessing import StandardScaler

registro = logging.getLogger("preparacao")

VARIAVEIS = ["precipitacao", "temperatura", "umidade", "pressao", "vento"]
COLUNAS_DIA = [
    "precipitacao_mm",
    "temperatura_c",
    "umidade_pct",
    "pressao_mb",
    "vento_ms",
]


def raiz_do_projeto() -> Path:
    return Path(__file__).resolve().parents[1]


def carregar_configuracao() -> dict:
    caminho = raiz_do_projeto() / "config.yaml"
    with caminho.open(encoding="utf-8") as arquivo:
        return yaml.safe_load(arquivo)


def valor_ausente(valor: str) -> bool:
    texto = valor.strip().replace(",", ".")
    return texto == "" or texto in {"-9999", "-9999.0"}


def texto_para_numero(valor: str) -> float:
    return float(valor.strip().replace(",", "."))


def data_hora(data: str, hora: str) -> datetime:
    ano, mes, dia = data.strip().replace("-", "/").split("/")
    texto = hora.strip().upper().replace("UTC", "").replace(" ", "")
    if ":" in texto:
        horas, minutos = texto.split(":", 1)
    else:
        horas, minutos = texto[:2], texto[2:4] or "00"
    return datetime(int(ano), int(mes), int(dia), int(horas), int(minutos))


def localizar_cabecalho(linhas: list[str]) -> int:
    for indice, linha in enumerate(linhas[:30]):
        if "PRECIP" in linha.upper() and linha.split(";")[0].upper().startswith("DATA"):
            return indice
    raise ValueError("Cabeçalho horário do INMET não encontrado.")


def indice_coluna(cabecalho: list[str], predicado) -> int:
    for indice, nome in enumerate(cabecalho):
        if predicado(nome.upper()):
            return indice
    raise ValueError("Coluna esperada não está no CSV do INMET.")


def ler_horarios(caminho: Path) -> pd.DataFrame:
    import csv

    linhas = caminho.read_text(encoding="latin-1").splitlines()
    inicio = localizar_cabecalho(linhas)
    leitor = csv.reader(linhas[inicio:], delimiter=";")
    cabecalho = next(leitor)
    colunas = {
        "precipitacao": indice_coluna(cabecalho, lambda nome: "PRECIP" in nome),
        "temperatura": indice_coluna(cabecalho, lambda nome: "BULBO SECO" in nome),
        "umidade": indice_coluna(cabecalho, lambda nome: "UMIDADE RELATIVA DO AR" in nome),
        "pressao": indice_coluna(cabecalho, lambda nome: "NIVEL DA ESTACAO" in nome),
        "vento": indice_coluna(cabecalho, lambda nome: "VELOCIDADE" in nome),
    }
    registros = []
    for linha in leitor:
        if len(linha) <= max(colunas.values()) or not linha[0][:1].isdigit():
            continue
        item = {"instante": data_hora(linha[0], linha[1])}
        for nome, indice in colunas.items():
            item[nome] = np.nan if valor_ausente(linha[indice]) else texto_para_numero(linha[indice])
        registros.append(item)
    dados = pd.DataFrame(registros).drop_duplicates(subset="instante")
    return dados.sort_values("instante").reset_index(drop=True)


def agregar_dias(horarios: pd.DataFrame, horas_minimas: int) -> tuple[pd.DataFrame, dict]:
    horarios = horarios.copy()
    horarios["dia"] = horarios["instante"].dt.floor("D")
    agrupado = horarios.groupby("dia")
    dias = pd.DataFrame({"data": agrupado.size().index})
    dias["horas_registradas"] = agrupado.size().to_numpy()
    for nome, coluna in zip(VARIAVEIS, COLUNAS_DIA):
        dias[f"horas_{nome}"] = agrupado[nome].apply(lambda serie: serie.notna().sum()).to_numpy()
        if nome == "precipitacao":
            dias[coluna] = agrupado[nome].sum(min_count=1).to_numpy()
        else:
            dias[coluna] = agrupado[nome].mean().to_numpy()

    cobertura = dias[[f"horas_{nome}" for nome in VARIAVEIS]].min(axis=1)
    dias["dia_util"] = cobertura >= horas_minimas
    relatorio = {
        "dias_no_periodo": int(len(dias)),
        "dias_descartados_por_cobertura": int((~dias["dia_util"]).sum()),
        "horas_minimas_no_dia": horas_minimas,
    }
    uteis = dias.loc[dias["dia_util"], ["data", *COLUNAS_DIA]].copy()
    uteis["data"] = pd.to_datetime(uteis["data"])
    return uteis.reset_index(drop=True), relatorio


def construir_exemplos(dias: pd.DataFrame, janela: int) -> dict[str, np.ndarray]:
    datas = dias["data"].to_numpy()
    matriz = dias[COLUNAS_DIA].to_numpy(dtype=float)
    ordenado = np.arange(janela, len(dias))
    continuos = []
    for indice in ordenado:
        intervalo = datas[indice - janela : indice + 1]
        diferencas = np.diff(intervalo).astype("timedelta64[D]").astype(int)
        if np.all(diferencas == 1):
            continuos.append(indice)
    indices = np.asarray(continuos, dtype=int)
    if len(indices) == 0:
        raise ValueError(f"A janela de {janela} dias não produziu exemplos contínuos.")

    entradas = np.stack([matriz[indice - janela : indice] for indice in indices])
    alvos = matriz[indices, 0]
    dias_alvo = pd.to_datetime(datas[indices])
    dia_do_ano = dias_alvo.day_of_year.to_numpy(dtype=float)
    calendario = np.column_stack(
        [
            np.sin(2 * np.pi * dia_do_ano / 366.0),
            np.cos(2 * np.pi * dia_do_ano / 366.0),
        ]
    )
    return {
        "entradas": entradas,
        "calendario": calendario,
        "alvos": alvos,
        "datas": np.asarray(dias_alvo.strftime("%Y-%m-%d"), dtype="U10"),
    }


def dividir_cronologicamente(exemplos: dict[str, np.ndarray], configuracao: dict) -> dict[str, dict]:
    datas = np.asarray(exemplos["datas"])
    treino_fim = configuracao["periodo"]["treino_fim"]
    validacao_fim = configuracao["periodo"]["validacao_fim"]
    if not (datas[0] <= treino_fim < validacao_fim <= datas[-1]):
        raise ValueError("As datas de corte ficaram fora da série de exemplos.")
    cortes = {
        "treino": datas <= treino_fim,
        "validacao": (datas > treino_fim) & (datas <= validacao_fim),
        "teste": datas > validacao_fim,
    }
    partes = {}
    for nome, mascara in cortes.items():
        if int(mascara.sum()) < 30:
            raise ValueError(f"O conjunto {nome} ficou com menos de 30 dias.")
        partes[nome] = {chave: valor[mascara] for chave, valor in exemplos.items()}
    return partes


def ajustar_escala(partes: dict[str, dict]) -> tuple[dict[str, dict], StandardScaler]:
    escala = StandardScaler()
    treino = partes["treino"]["entradas"]
    escala.fit(treino.reshape(-1, treino.shape[-1]))
    ajustadas = {}
    for nome, parte in partes.items():
        forma = parte["entradas"].shape
        plano = escala.transform(parte["entradas"].reshape(-1, forma[-1]))
        nova = dict(parte)
        nova["entradas"] = plano.reshape(forma)
        ajustadas[nome] = nova
    return ajustadas, escala


def preparar(janela: int = 7) -> dict:
    configuracao = carregar_configuracao()
    raiz = raiz_do_projeto()
    bruto = raiz / configuracao["diretorios"]["bruto"]
    arquivos = sorted(bruto.glob("INMET_*.CSV"))
    if not arquivos:
        raise FileNotFoundError("A pasta dados/cru está vazia.")

    horarios = pd.concat([ler_horarios(arquivo) for arquivo in arquivos], ignore_index=True)
    horarios = horarios.drop_duplicates(subset="instante").sort_values("instante")
    inicio = pd.Timestamp(configuracao["periodo"]["inicio"])
    fim = pd.Timestamp(configuracao["periodo"]["fim"]) + pd.Timedelta(hours=23)
    recorte = horarios[(horarios["instante"] >= inicio) & (horarios["instante"] <= fim)]
    dias, relatorio = agregar_dias(recorte, int(configuracao["periodo"]["horas_minimas_no_dia"]))
    exemplos = construir_exemplos(dias, janela)
    exemplos["precipitacao_anterior"] = exemplos["entradas"][:, -1, 0].copy()
    partes = dividir_cronologicamente(exemplos, configuracao)
    partes, escala = ajustar_escala(partes)

    processado = raiz / configuracao["diretorios"]["processado"]
    processado.mkdir(parents=True, exist_ok=True)
    dias.to_csv(processado / "serie_diaria.csv", index=False)
    np.savez_compressed(
        processado / f"exemplos_janela_{janela}.npz",
        **{f"{parte}_{chave}": valor for parte, conteudo in partes.items() for chave, valor in conteudo.items()},
        media_treino=escala.mean_,
        desvio_treino=escala.scale_,
    )
    relatorio.update(
        {
            "inicio": str(dias["data"].min().date()),
            "fim": str(dias["data"].max().date()),
            "dias_uteis": int(len(dias)),
            "janela": janela,
            "exemplos": int(len(exemplos["alvos"])),
            "treino": int(len(partes["treino"]["alvos"])),
            "validacao": int(len(partes["validacao"]["alvos"])),
            "teste": int(len(partes["teste"]["alvos"])),
            "teste_inicio": str(partes["teste"]["datas"][0]),
            "teste_fim": str(partes["teste"]["datas"][-1]),
        }
    )
    destino = processado / f"relatorio_janela_{janela}.json"
    destino.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    registro.info("Série diária preparada: %s", relatorio)
    return relatorio


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    print(preparar(7))
