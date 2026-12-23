# update: 22/12/2026 - 15:47 (UTC-3)
"""Leitura de artefatos geográficos preparados fora do runtime do dashboard.

Os arquivos são produzidos por ``preparar_geografia_dashboard.py`` e ficam em
``data/geografia/uf=<UF>/``. Este módulo não importa GeoPandas, Pyogrio ou
Shapely, evitando inicializar a pilha geoespacial durante a execução do Dash.
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from threading import RLock

from .config import DATA_DIR

LOG = logging.getLogger("enem.geografia")
VERSAO_LAYOUT = 1
_LOCK = RLock()
_UF_ATUAL: str | None = None


def _normalizar_uf(uf: str) -> str:
    codigo = str(uf).strip().upper()
    if len(codigo) != 2 or not codigo.isalpha():
        raise ValueError(f"UF inválida: {uf!r}")
    return codigo


def _diretorio_uf(uf: str) -> Path:
    return Path(DATA_DIR) / "geografia" / f"uf={uf}"


def _validar_artefatos(uf: str) -> dict:
    diretorio = _diretorio_uf(uf)
    caminho_manifesto = diretorio / "manifest.json"
    caminhos = {
        "atributos": diretorio / "municipios_atributos.json",
        "geojson": diretorio / "municipios.geojson",
        "geojson_p1": diretorio / "municipios_p1.geojson",
    }
    ausentes = [str(p) for p in (caminho_manifesto, *caminhos.values()) if not p.is_file()]
    if ausentes:
        raise FileNotFoundError(
            f"Artefatos geográficos ausentes para UF={uf}: {', '.join(ausentes)}. "
            "Gere-os executando `python preparar_geografia_dashboard.py --uf "
            f"{uf}` a partir do diretório app_render."
        )

    try:
        manifesto = json.loads(caminho_manifesto.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Manifesto geográfico inválido para UF={uf}: {caminho_manifesto}") from exc

    if manifesto.get("schema_version") != VERSAO_LAYOUT:
        raise ValueError(
            f"Versão incompatível do manifesto geográfico para UF={uf}: "
            f"{manifesto.get('schema_version')!r}; esperada={VERSAO_LAYOUT}."
        )
    if manifesto.get("uf") != uf or manifesto.get("crs") != "EPSG:4326":
        raise ValueError(
            f"Manifesto geográfico não corresponde à UF/CRS solicitados: "
            f"UF={manifesto.get('uf')!r}, CRS={manifesto.get('crs')!r}."
        )
    arquivos_manifesto = manifesto.get("arquivos", {})
    esperados = {
        "atributos": "municipios_atributos.json",
        "geojson": "municipios.geojson",
        "geojson_p1": "municipios_p1.geojson",
    }
    for chave, nome in esperados.items():
        if arquivos_manifesto.get(chave) != nome:
            raise ValueError(
                f"Manifesto geográfico incompleto para UF={uf}: arquivo {chave!r}."
            )
    return manifesto


@lru_cache(maxsize=1)
def _carregar_registros_atributos(uf: str) -> tuple[tuple[str, str], ...]:
    manifesto = _validar_artefatos(uf)
    caminho = _diretorio_uf(uf) / "municipios_atributos.json"
    try:
        registros = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Arquivo de atributos municipais inválido: {caminho}") from exc

    if not isinstance(registros, list) or len(registros) != manifesto.get("attribute_count"):
        raise ValueError(f"Quantidade/formato de atributos municipais inválido: {caminho}")

    saida: list[tuple[str, str]] = []
    codigos: set[str] = set()
    for registro in registros:
        if not isinstance(registro, dict):
            raise ValueError(f"Registro de atributo municipal inválido: {caminho}")
        codigo = str(registro.get("codigo_municipio", "")).strip()
        nome = str(registro.get("NM_MUN", "")).strip()
        if len(codigo) != 7 or not codigo.isdigit() or not nome:
            raise ValueError(f"Código/nome municipal inválido no arquivo: {caminho}")
        if codigo in codigos:
            raise ValueError(f"Código municipal duplicado no arquivo: {codigo}")
        codigos.add(codigo)
        saida.append((codigo, nome))
    return tuple(saida)


@lru_cache(maxsize=2)
def _carregar_geojson(uf: str, perfil: str) -> dict:
    manifesto = _validar_artefatos(uf)
    if perfil == "p1":
        nome_arquivo = "municipios_p1.geojson"
        quantidade_esperada = manifesto.get("feature_count_p1")
    elif perfil == "p3":
        nome_arquivo = "municipios.geojson"
        quantidade_esperada = manifesto.get("feature_count_p3")
    else:
        raise ValueError(f"Perfil de GeoJSON inválido: {perfil!r}")

    caminho = _diretorio_uf(uf) / nome_arquivo
    try:
        geojson = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"GeoJSON municipal inválido: {caminho}") from exc

    if not isinstance(geojson, dict):
        raise ValueError(f"A raiz do GeoJSON não é um objeto: {caminho}")
    features = geojson.get("features")
    if (
        geojson.get("type") != "FeatureCollection"
        or not isinstance(features, list)
        or len(features) != quantidade_esperada
    ):
        raise ValueError(f"Estrutura/quantidade de feições inválida: {caminho}")

    for feature in features:
        if not isinstance(feature, dict):
            raise ValueError(f"Feição GeoJSON inválida: {caminho}")
        propriedades = feature.get("properties") or {}
        codigo = str(propriedades.get("codigo_municipio", ""))
        if len(codigo) != 7 or not codigo.isdigit() or feature.get("id") != codigo:
            raise ValueError(f"Feição sem código municipal estável: {caminho}")
        if not isinstance(feature.get("geometry"), dict):
            raise ValueError(f"Feição sem geometria válida: {caminho}")

    return geojson


def _preparar_uf(uf: str) -> str:
    global _UF_ATUAL
    codigo = _normalizar_uf(uf)
    if _UF_ATUAL != codigo:
        _carregar_registros_atributos.cache_clear()
        _carregar_geojson.cache_clear()
        _UF_ATUAL = codigo
    return codigo


def carregar_atributos_municipais(uf: str) -> tuple[tuple[str, str], ...]:
    """Retorna tuplas (codigo_municipio, NM_MUN) sem carregar geometrias."""
    with _LOCK:
        codigo = _preparar_uf(uf)
        return _carregar_registros_atributos(codigo)


def carregar_codigos_municipais_uf(uf: str) -> frozenset[str]:
    """Retorna os códigos municipais com nome válido para a UF."""
    return frozenset(codigo for codigo, _ in carregar_atributos_municipais(uf))


def carregar_geojson_municipal(uf: str, *, perfil: str = "p3") -> dict:
    """Carrega GeoJSON previamente simplificado para o perfil P1 ou P3."""
    with _LOCK:
        codigo = _preparar_uf(uf)
        return _carregar_geojson(codigo, perfil)


def limpar_cache_geografia() -> None:
    """Limpa os artefatos geográficos retidos em memória."""
    global _UF_ATUAL
    with _LOCK:
        _carregar_registros_atributos.cache_clear()
        _carregar_geojson.cache_clear()
        _UF_ATUAL = None
