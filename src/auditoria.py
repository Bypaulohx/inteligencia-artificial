from __future__ import annotations

import csv
import logging
from pathlib import Path

import yaml

registro = logging.getLogger("auditoria")


def raiz_do_projeto() -> Path:
    return Path(__file__).resolve().parents[1]


def carregar_configuracao(caminho: Path) -> dict:
    with caminho.open(encoding="utf-8") as arquivo:
        return yaml.safe_load(arquivo)


def valor_ausente(valor: str) -> bool:
    texto = valor.strip().replace(",", ".")
    return texto == "" or texto in {"-9999", "-9999.0"}


def texto_para_numero(valor: str) -> float:
    return float(valor.strip().replace(",", "."))


def localizar_cabecalho(linhas: list[str]) -> int:
    for indice, linha in enumerate(linhas[:30]):
        if "PRECIP" in linha.upper() and linha.upper().split(";")[0].startswith("DATA"):
            return indice
    raise ValueError("Cabeçalho de dados não encontrado no CSV do INMET.")


def indice_coluna(cabecalho: list[str], predicado) -> int:
    for indice, nome in enumerate(cabecalho):
        if predicado(nome.upper()):
            return indice
    raise ValueError(f"Coluna não encontrada em: {cabecalho}")


def ler_estacao(caminho: Path) -> tuple[dict[str, str], list[dict]]:
    texto = caminho.read_text(encoding="latin-1")
    linhas = texto.splitlines()
    metadados: dict[str, str] = {}
    indice_cabecalho = localizar_cabecalho(linhas)
    for linha in linhas[:indice_cabecalho]:
        if ";" not in linha:
            continue
        chave, valor = linha.split(";", 1)
        metadados[chave.strip()] = valor.strip()

    leitor = csv.reader(linhas[indice_cabecalho:], delimiter=";")
    cabecalho = next(leitor)
    colunas = {
        "precipitacao": indice_coluna(cabecalho, lambda nome: "PRECIP" in nome),
        "temperatura": indice_coluna(cabecalho, lambda nome: "BULBO SECO" in nome),
        "umidade": indice_coluna(cabecalho, lambda nome: "UMIDADE RELATIVA DO AR" in nome),
        "pressao": indice_coluna(cabecalho, lambda nome: "NIVEL DA ESTACAO" in nome or "NÍVEL DA ESTA" in nome),
        "vento": indice_coluna(cabecalho, lambda nome: "VELOCIDADE" in nome),
        "radiacao": indice_coluna(cabecalho, lambda nome: "RADIAC" in nome),
    }

    registros: list[dict] = []
    for linha in leitor:
        if len(linha) <= max(colunas.values()) or not linha[0].strip()[:1].isdigit():
            continue
        data = linha[0].strip().replace("-", "/")
        item = {"ano_mes": data[:7]}
        for nome, indice in colunas.items():
            bruto = linha[indice]
            item[f"{nome}_ausente"] = valor_ausente(bruto)
            if nome == "precipitacao" and not item["precipitacao_ausente"]:
                item["precipitacao_mm"] = texto_para_numero(bruto)
            else:
                item.setdefault("precipitacao_mm", None)
        registros.append(item)
    return metadados, registros


def resumir_meses(registros: list[dict], limite: float) -> list[dict]:
    ordem = ["precipitacao", "temperatura", "umidade", "pressao", "vento", "radiacao"]
    grupos: dict[str, list[dict]] = {}
    for registro in registros:
        grupos.setdefault(registro["ano_mes"], []).append(registro)

    resumo = []
    for ano_mes in sorted(grupos):
        amostra = grupos[ano_mes]
        total = len(amostra)
        linha = {"ano_mes": ano_mes, "horas": total}
        essenciais_ok = True
        for nome in ordem:
            ausentes = sum(1 for item in amostra if item[f"{nome}_ausente"])
            fracao = ausentes / total if total else 1.0
            linha[f"ausencia_{nome}"] = round(fracao, 4)
            if nome != "radiacao" and fracao > limite:
                essenciais_ok = False
        chuva = [item["precipitacao_mm"] for item in amostra if item["precipitacao_mm"] is not None]
        linha["precipitacao_mm"] = round(sum(chuva), 1) if chuva else None
        linha["horas_com_chuva"] = sum(1 for valor in chuva if valor > 0)
        linha["utilizavel"] = essenciais_ok
        resumo.append(linha)
    return resumo


def maior_bloco(meses: list[dict]) -> list[dict]:
    melhor: list[dict] = []
    atual: list[dict] = []
    anterior: tuple[int, int] | None = None

    def continuo(ano_mes: str, referencia: tuple[int, int] | None) -> bool:
        ano, mes = (int(parte) for parte in ano_mes.split("/"))
        if referencia is None:
            return True
        ano_ref, mes_ref = referencia
        return (ano, mes) == (ano_ref + 1, 1) if mes_ref == 12 else (ano, mes) == (ano_ref, mes_ref + 1)

    for linha in meses:
        ano_mes = linha["ano_mes"]
        if linha["utilizavel"] and continuo(ano_mes, anterior):
            atual.append(linha)
        elif linha["utilizavel"]:
            atual = [linha]
        else:
            atual = []
            anterior = None
            continue
        anterior = tuple(int(parte) for parte in ano_mes.split("/"))
        if len(atual) >= len(melhor):
            melhor = list(atual)
    return melhor


def escrever_csv(caminho: Path, linhas: list[dict]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if not linhas:
        raise ValueError(f"Não há linhas para gravar em {caminho}.")
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=list(linhas[0].keys()))
        escritor.writeheader()
        escritor.writerows(linhas)


def auditar(configuracao: dict | None = None) -> dict:
    raiz = raiz_do_projeto()
    if configuracao is None:
        configuracao = carregar_configuracao(raiz / "config.yaml")
    limite = float(configuracao["auditoria"]["limite_ausencia_mes"])
    bruto = raiz / configuracao["diretorios"]["bruto"]
    arquivos = sorted(bruto.glob("INMET_*.CSV"))
    if not arquivos:
        raise FileNotFoundError(f"Nenhum CSV em {bruto}. Execute a coleta antes.")

    meses: list[dict] = []
    anuais: list[dict] = []
    for arquivo in arquivos:
        metadados, registros = ler_estacao(arquivo)
        resumo = resumir_meses(registros, limite)
        meses.extend(resumo)
        horas = sum(item["horas"] for item in resumo)
        utilizaveis = sum(1 for item in resumo if item["utilizavel"])
        anuais.append(
            {
                "arquivo": arquivo.name,
                "horas": horas,
                "meses": len(resumo),
                "meses_utilizaveis": utilizaveis,
                "latitude": metadados.get("LATITUDE:", ""),
                "longitude": metadados.get("LONGITUDE:", ""),
                "altitude": metadados.get("ALTITUDE:", ""),
                "fundacao": metadados.get(
                    "DATA DE FUNDACAO:",
                    metadados.get("DATA DE FUNDAÇÃO (YYYY-MM-DD):", ""),
                ),
            }
        )
        registro.info("%s: %s horas, %s/%s meses utilizáveis", arquivo.name, horas, utilizaveis, len(resumo))

    bloco = maior_bloco(meses)
    tabelas = raiz / configuracao["diretorios"]["tabelas"]
    escrever_csv(tabelas / "auditoria_mensal.csv", meses)
    escrever_csv(tabelas / "auditoria_anual.csv", anuais)
    if bloco:
        escrever_csv(tabelas / "bloco_utilizavel.csv", bloco)
    return {"meses": meses, "anuais": anuais, "bloco": bloco}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    resultado = auditar()
    bloco = resultado["bloco"]
    if not bloco:
        print("Nenhum mês atingiu o critério de completude.")
        return
    print(f"Maior bloco utilizável: {bloco[0]['ano_mes']} a {bloco[-1]['ano_mes']} ({len(bloco)} meses)")


if __name__ == "__main__":
    main()
