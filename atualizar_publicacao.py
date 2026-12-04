#!/usr/bin/env python3
"""Baixa o KMZ oficial do DER-SP e atualiza a publicação do GeoKM.

O script só altera a base quando o conteúdo do arquivo oficial muda. Ele usa
apenas a biblioteca padrão do Python para poder rodar gratuitamente no GitHub
Actions e também no computador do desenvolvedor.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path


RAIZ = Path(__file__).resolve().parent
MANIFESTO = RAIZ / "malha.json"
BASE = RAIZ / "malha_der.gkm"
CONVERSOR = RAIZ / "gerar_base_der_offline.py"
ATRIBUICAO = RAIZ / "ATRIBUICAO.md"
URL_ORIGEM = (
    "https://dersp.der.sp.gov.br/WebSite/Arquivos/DadosAbertos/"
    "MalhaRodoviariaEstadual/MalhaRodoviariaEstadual/"
    "Sistema%20Rodovi%C3%A1rio%20Estadual.kmz"
)
URL_PUBLICACAO = (
    "https://raw.githubusercontent.com/ThiagoF1410/"
    "geokm-data/main/malha_der.gkm"
)


def sha256(caminho: Path) -> str:
    resumo = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


def baixar(destino: Path) -> None:
    requisicao = urllib.request.Request(
        URL_ORIGEM,
        headers={"User-Agent": "GeoKM/1.0 (atualizador de dados abertos)"},
    )
    with urllib.request.urlopen(requisicao, timeout=120) as resposta:
        if resposta.status != 200:
            raise RuntimeError(f"DER-SP respondeu HTTP {resposta.status}")
        with destino.open("wb") as arquivo:
            while bloco := resposta.read(1024 * 1024):
                arquivo.write(bloco)
    if destino.stat().st_size < 1_000:
        raise RuntimeError("O arquivo recebido do DER-SP é pequeno demais")


def ler_manifesto() -> dict:
    if not MANIFESTO.exists():
        return {}
    return json.loads(MANIFESTO.read_text(encoding="utf-8"))


def atualizar_atribuicao(versao: str) -> None:
    if not ATRIBUICAO.exists():
        return
    texto = ATRIBUICAO.read_text(encoding="utf-8")
    linhas = []
    for linha in texto.splitlines():
        if linha.startswith("Versão do recurso utilizada pelo GeoKM:"):
            linha = f"Versão do recurso utilizada pelo GeoKM: `{versao}`"
        linhas.append(linha)
    ATRIBUICAO.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def main() -> int:
    hoje = dt.datetime.now(dt.timezone.utc)
    versao = hoje.strftime("%Y.%m.%d")
    data_br = hoje.strftime("%d/%m/%Y")

    with tempfile.TemporaryDirectory(prefix="geokm-der-") as pasta:
        temporario = Path(pasta)
        origem = temporario / "sistema_rodoviario_estadual.kmz"
        nova_base = temporario / "malha_der.gkm"
        baixar(origem)

        hash_origem = sha256(origem)
        atual = ler_manifesto()
        if hash_origem == atual.get("sha256_origem") and BASE.exists():
            print("O KMZ oficial não mudou; nenhuma publicação é necessária.")
            return 0

        ambiente = os.environ.copy()
        ambiente["GEOKM_BASE_VERSION"] = versao
        subprocess.run(
            [sys.executable, str(CONVERSOR), str(origem), str(nova_base)],
            check=True,
            env=ambiente,
        )
        if nova_base.read_bytes()[:4] != b"GKM1":
            raise RuntimeError("O conversor não produziu uma base GeoKM válida")

        nova_base.replace(BASE)
        manifesto = {
            "versao": versao,
            "data": data_br,
            "tamanho": BASE.stat().st_size,
            "arquivo": URL_PUBLICACAO,
            "sha256": sha256(BASE),
            "sha256_origem": hash_origem,
            "fonte": URL_ORIGEM,
            "obrigatoria": False,
            "descricao": "Malha oficial do Sistema Rodoviário Estadual do DER-SP",
        }
        MANIFESTO.write_text(
            json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        atualizar_atribuicao(versao)
        print(f"Publicação GeoKM {versao} preparada com sucesso.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
