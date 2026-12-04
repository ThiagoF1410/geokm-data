#!/usr/bin/env python3
"""Converte o KMZ público do DER-SP para a base binária compacta do GeoKM.

Uso:
  python tools/gerar_base_der_offline.py origem.kmz app/src/main/assets/malha_der.gkm

O conversor usa apenas a biblioteca padrão do Python. A origem oficial é o
conjunto "Sistema Rodoviário Estadual", publicado sob CC BY 4.0.
"""

from __future__ import annotations

import html
import math
import os
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path


KML = "{http://www.opengis.net/kml/2.2}"
CODIGO = re.compile(r"\b(SPA|SPI|SP)[-\s]?(\d{3})(?:[/\s-]?(\d{3}))?\b", re.I)
CAMPO_HTML = re.compile(r"<td[^>]*>\s*([^<]+?)\s*</td>\s*<td[^>]*>\s*([^<]*?)\s*</td>", re.I)
TOLERANCIA_METROS = 2.5
FONTE = (
    "DER-SP - Sistema Rodoviario Estadual - "
    "https://dadosabertos.sp.gov.br/dataset/sistema-rodoviario-estadual"
)
VERSAO = os.environ.get("GEOKM_BASE_VERSION", "2026.11.30")


@dataclass
class Trecho:
    codigo: str
    denominacao: str
    municipio: str
    km_inicial: float
    km_final: float
    pontos: list[tuple[float, float]]


def normalizar_codigo(valor: str) -> str:
    encontrado = CODIGO.search(valor or "")
    if not encontrado:
        return ""
    prefixo = encontrado.group(1).upper()
    codigo = f"{prefixo}-{encontrado.group(2)}"
    if encontrado.group(3) and prefixo in {"SPA", "SPI"}:
        codigo += f"/{encontrado.group(3)}"
    return codigo


def numero(valor: str) -> float:
    try:
        return float((valor or "").strip().replace(".", "").replace(",", "."))
    except ValueError:
        return math.nan


def campos_descricao(texto: str) -> dict[str, str]:
    resultado: dict[str, str] = {}
    for chave, valor in CAMPO_HTML.findall(texto or ""):
        resultado[html.unescape(chave).strip().lower()] = html.unescape(valor).strip()
    return resultado


def distancia_quadrada_ponto_segmento(ponto, inicio, fim) -> float:
    latitude_referencia = math.radians(ponto[0])
    escala_x = 111_320.0 * math.cos(latitude_referencia)
    escala_y = 111_320.0
    ax = (inicio[1] - ponto[1]) * escala_x
    ay = (inicio[0] - ponto[0]) * escala_y
    bx = (fim[1] - ponto[1]) * escala_x
    by = (fim[0] - ponto[0]) * escala_y
    dx, dy = bx - ax, by - ay
    tamanho = dx * dx + dy * dy
    if tamanho == 0:
        return ax * ax + ay * ay
    t = max(0.0, min(1.0, -(ax * dx + ay * dy) / tamanho))
    x, y = ax + t * dx, ay + t * dy
    return x * x + y * y


def simplificar(pontos: list[tuple[float, float]], tolerancia: float) -> list[tuple[float, float]]:
    if len(pontos) <= 2:
        return pontos
    maior = -1.0
    indice = 0
    for atual in range(1, len(pontos) - 1):
        distancia = distancia_quadrada_ponto_segmento(pontos[atual], pontos[0], pontos[-1])
        if distancia > maior:
            maior, indice = distancia, atual
    if maior <= tolerancia * tolerancia:
        return [pontos[0], pontos[-1]]
    esquerda = simplificar(pontos[: indice + 1], tolerancia)
    direita = simplificar(pontos[indice:], tolerancia)
    return esquerda[:-1] + direita


def ler_trechos(kmz: Path) -> list[Trecho]:
    trechos: list[Trecho] = []
    with zipfile.ZipFile(kmz) as arquivo:
        nome_kml = next(nome for nome in arquivo.namelist() if nome.lower().endswith(".kml"))
        with arquivo.open(nome_kml) as kml:
            for _, elemento in ET.iterparse(kml, events=("end",)):
                if elemento.tag != KML + "Placemark":
                    continue
                nome = elemento.findtext(KML + "name", default="")
                codigo = normalizar_codigo(nome)
                if not codigo:
                    elemento.clear()
                    continue
                descricao = elemento.findtext(KML + "description", default="")
                campos = campos_descricao(descricao)
                denominacao = campos.get("denominaca", "")
                municipio = campos.get("municipio", "")
                km_inicial = numero(campos.get("kminicial", ""))
                km_final = numero(campos.get("kmfinal", ""))
                for coordenadas in elemento.findall(f".//{KML}LineString/{KML}coordinates"):
                    pontos: list[tuple[float, float]] = []
                    for item in (coordenadas.text or "").split():
                        valores = item.split(",")
                        if len(valores) >= 2:
                            pontos.append((float(valores[1]), float(valores[0])))
                    if len(pontos) >= 2:
                        trechos.append(Trecho(codigo, denominacao, municipio,
                                              km_inicial, km_final,
                                              simplificar(pontos, TOLERANCIA_METROS)))
                elemento.clear()
    return trechos


def escrever_utf(saida, texto: str) -> None:
    dados = texto.encode("utf-8")
    if len(dados) > 65_535:
        raise ValueError("Texto grande demais para o formato GeoKM")
    saida.write(struct.pack(">H", len(dados)))
    saida.write(dados)


def escrever_base(destino: Path, trechos: list[Trecho]) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("wb") as saida:
        saida.write(b"GKM1")
        escrever_utf(saida, VERSAO)
        escrever_utf(saida, FONTE)
        saida.write(struct.pack(">I", len(trechos)))
        for trecho in trechos:
            escrever_utf(saida, trecho.codigo)
            escrever_utf(saida, trecho.denominacao)
            escrever_utf(saida, trecho.municipio)
            saida.write(struct.pack(">ff", trecho.km_inicial, trecho.km_final))
            latitudes = [ponto[0] for ponto in trecho.pontos]
            longitudes = [ponto[1] for ponto in trecho.pontos]
            saida.write(struct.pack(">ffff", min(latitudes), max(latitudes),
                                     min(longitudes), max(longitudes)))
            saida.write(struct.pack(">I", len(trecho.pontos)))
            for latitude, longitude in trecho.pontos:
                saida.write(struct.pack(">ii", round(latitude * 1_000_000),
                                         round(longitude * 1_000_000)))


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("Uso: gerar_base_der_offline.py origem.kmz destino.gkm")
    origem, destino = Path(sys.argv[1]), Path(sys.argv[2])
    trechos = ler_trechos(origem)
    if not trechos:
        raise SystemExit("Nenhum eixo rodoviario foi encontrado no KMZ")
    escrever_base(destino, trechos)
    pontos = sum(len(trecho.pontos) for trecho in trechos)
    print(f"Base criada: {len(trechos)} trechos, {pontos} pontos, {destino.stat().st_size} bytes")


if __name__ == "__main__":
    main()
