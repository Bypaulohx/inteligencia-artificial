from __future__ import annotations

import io
import logging
import os
import subprocess
import zipfile
from pathlib import Path

import yaml

registro = logging.getLogger("coleta")
AGENTE = "Mozilla/5.0 (pesquisa-academica-ads; contato local)"
TEMPO_LIMITE = 180
TENTATIVAS = 3


def carregar_configuracao(caminho: Path) -> dict:
    if not caminho.is_file():
        raise FileNotFoundError(f"Arquivo de configuração não encontrado: {caminho}")
    with caminho.open(encoding="utf-8") as arquivo:
        configuracao = yaml.safe_load(arquivo)
    if not isinstance(configuracao, dict):
        raise ValueError("config.yaml não contém um mapeamento válido.")
    return configuracao


def raiz_do_projeto() -> Path:
    return Path(__file__).resolve().parents[1]


def baixar_arquivo(url: str, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(".parcial")
    ultimo_erro = ""
    for tentativa in range(1, TENTATIVAS + 1):
        if parcial.exists():
            parcial.unlink()
        comando = [
            "curl.exe",
            "-L",
            "--fail",
            "--show-error",
            "--max-time",
            str(TEMPO_LIMITE),
            "-A",
            AGENTE,
            "-o",
            str(parcial),
            url,
        ]
        resultado = subprocess.run(comando, capture_output=True, text=True)
        if resultado.returncode == 0 and parcial.is_file() and parcial.stat().st_size > 0:
            parcial.replace(destino)
            return
        ultimo_erro = (resultado.stderr or resultado.stdout or "curl falhou").strip()
        registro.warning("Falha na tentativa %s de %s: %s", tentativa, url, ultimo_erro[-300:])
    raise RuntimeError(f"Não foi possível baixar {url}: {ultimo_erro[-300:]}")


def membro_da_estacao(arquivo_zip: zipfile.ZipFile, codigo: str, nome: str) -> str:
    codigo = codigo.upper()
    nome = nome.upper()
    candidatos = [
        item
        for item in arquivo_zip.namelist()
        if item.upper().endswith(".CSV") and codigo in item.upper() and nome in item.upper()
    ]
    if not candidatos:
        raise FileNotFoundError(f"Nenhum CSV da estação {codigo} ({nome}) dentro do ZIP.")
    return max(candidatos, key=lambda item: arquivo_zip.getinfo(item).file_size)


def extrair_estacao(conteudo_zip: bytes, codigo: str, nome: str) -> tuple[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(conteudo_zip)) as arquivo_zip:
        membro = membro_da_estacao(arquivo_zip, codigo, nome)
        return membro, arquivo_zip.read(membro)


def coletar_anos(configuracao: dict | None = None) -> list[Path]:
    if configuracao is None:
        configuracao = carregar_configuracao(raiz_do_projeto() / "config.yaml")

    raiz = raiz_do_projeto()
    destino_dir = raiz / configuracao["diretorios"]["bruto"]
    destino_dir.mkdir(parents=True, exist_ok=True)

    fonte = configuracao["fonte"]
    estacao = configuracao["estacao"]
    salvos: list[Path] = []

    for ano in range(int(fonte["ano_inicial"]), int(fonte["ano_final"]) + 1):
        destino = destino_dir / f"INMET_{estacao['uf']}_{estacao['codigo']}_{ano}.CSV"
        if destino.is_file() and destino.stat().st_size > 0:
            registro.info("Ano %s já existente: %s", ano, destino.name)
            salvos.append(destino)
            continue

        url = fonte["url_zip"].format(ano=ano)
        cache = Path(os.environ.get("TEMP", ".")) / f"inmet_{ano}.zip"
        try:
            if not (cache.is_file() and zipfile.is_zipfile(cache)):
                if cache.exists():
                    cache.unlink()
                registro.info("Baixando %s", url)
                baixar_arquivo(url, cache)
            else:
                registro.info("Reutilizando pacote local %s", cache.name)
            with cache.open("rb") as arquivo_zip:
                membro, csv_bytes = extrair_estacao(arquivo_zip.read(), estacao["codigo"], estacao["nome"])
        except (RuntimeError, FileNotFoundError, zipfile.BadZipFile, OSError) as erro:
            registro.error("Ano %s não coletado: %s", ano, erro)
            continue

        destino.write_bytes(csv_bytes)
        registro.info("Ano %s extraído de %s (%s bytes)", ano, membro, len(csv_bytes))
        salvos.append(destino)

    if not salvos:
        raise RuntimeError("Nenhum arquivo da estação foi obtido.")
    return salvos


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    arquivos = coletar_anos()
    print(f"Arquivos da estação disponíveis: {len(arquivos)}")
    for arquivo in arquivos:
        print(arquivo)


if __name__ == "__main__":
    main()
