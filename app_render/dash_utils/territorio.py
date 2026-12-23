# update: 22/12/2026 - 15:47 (UTC-3)
"""Leitura seletiva e preparação da distribuição municipal da participação.

Este módulo usa exclusivamente o produto ``painel``. A leitura reaproveita as
regras ESC/PROVA e a validação territorial implementadas em ``participacao.py``.
A geometria municipal só é carregada quando o módulo territorial é aberto.
"""

from __future__ import annotations

import gc
import logging
import time
from functools import lru_cache
from pathlib import Path
from threading import RLock
from typing import Literal

from dash_utils.perf import etapa

import numpy as np
import pandas as pd

from .geografia import carregar_atributos_municipais, carregar_geojson_municipal

from .participacao import (
    CONSUMO_DIR,
    _carregar_codigos_municipais_uf,
    _ler_parquet_seletivo,
    _manifesto_otimizado_valido,
    filtrar_municipios_da_uf,
    selecionar_referencia_territorial,
)

LOG = logging.getLogger("enem.territorio")

REFERENCIAS = ("ESC", "PROVA")
METRICAS_MAPA = ("participantes", "participacao_percentual")
ANO_INICIAL_CONCENTRACAO = 2001


def _normalizar_codigo(codigos: pd.Series) -> pd.Series:
    """Normaliza códigos municipais preservando os sete dígitos do IBGE."""
    return (
        codigos.astype("string")
        .str.strip()
        .str.replace(r"\.0+$", "", regex=True)
        .str.zfill(7)
    )


def agregar_participacao_municipal(dados: pd.DataFrame) -> pd.DataFrame:
    """Agrega participantes por ano e município.

    Retorna somente ``ano``, ``codigo_municipio`` e ``participantes``. A soma
    é feita depois do recorte ESC/PROVA e da validação dos códigos na UF.
    """
    obrigatorias = {"ano", "CO_MUNICIPIO_TERRITORIO", "n_participantes"}
    faltantes = sorted(obrigatorias - set(dados.columns))
    if faltantes:
        raise ValueError(
            "Colunas necessárias ausentes para a distribuição territorial: "
            + ", ".join(faltantes)
        )

    with etapa("P1 território | projetar colunas e copiar base", linhas_entrada=len(dados)):
        base = dados.loc[:, [
            "ano", "CO_MUNICIPIO_TERRITORIO", "n_participantes"
        ]].copy()

    with etapa("P1 território | normalizar tipos e códigos", linhas=len(base)):
        base["ano"] = pd.to_numeric(base["ano"], errors="coerce")
        base["participantes"] = pd.to_numeric(
            base.pop("n_participantes"), errors="coerce"
        )
        base["codigo_municipio"] = _normalizar_codigo(
            base.pop("CO_MUNICIPIO_TERRITORIO")
        )

    with etapa("P1 território | remover registros inválidos", linhas=len(base)):
        base = base.dropna(subset=["ano", "participantes", "codigo_municipio"])
        base = base.loc[base["codigo_municipio"].ne("") & base["participantes"].ge(0)]
    if base.empty:
        raise ValueError("Não há registros válidos para a distribuição territorial.")

    with etapa("P1 território | converter ano para inteiro", linhas=len(base)):
        base["ano"] = base["ano"].astype("int64")
    with etapa("P1 território | groupby ano e município", linhas=len(base)):
        resultado = (
            base.groupby(["ano", "codigo_municipio"], as_index=False, sort=True)
            .agg(participantes=("participantes", "sum"))
            .sort_values(["ano", "codigo_municipio"])
            .reset_index(drop=True)
        )
    return resultado


def _calcular_gini(valores) -> float:
    """Calcula o coeficiente de Gini pelo mesmo estimador usado no Q1."""
    x = np.asarray(valores, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) == 0 or np.any(x < 0) or x.sum() == 0:
        return float("nan")
    x = np.sort(x)
    n = len(x)
    return float((2 * np.sum(np.arange(1, n + 1) * x) / (n * x.sum())) - (n + 1) / n)


def calcular_indicadores_concentracao_municipal(
    base: pd.DataFrame,
    ano_inicial: int = ANO_INICIAL_CONCENTRACAO,
) -> pd.DataFrame:
    """Calcula HHI, Gini e participação dos 5/10 maiores por ano.

    Recebe a base municipal já preparada por
    ``carregar_base_participacao_municipal``. O cálculo preserva a metodologia
    do Q1: considera os municípios com registros em cada ano, não preenche
    ausências com zero e usa os anos a partir de 2001 por causa da cobertura
    municipal muito limitada entre 1998 e 2000.
    """
    obrigatorias = {"ano", "codigo_municipio", "participantes"}
    faltantes = sorted(obrigatorias - set(base.columns))
    if faltantes:
        raise ValueError(
            "Colunas necessárias ausentes para a concentração municipal: "
            + ", ".join(faltantes)
        )
    if not isinstance(ano_inicial, int):
        raise TypeError("'ano_inicial' deve ser um inteiro.")

    dados = base.loc[:, ["ano", "codigo_municipio", "participantes"]].copy()
    dados["ano"] = pd.to_numeric(dados["ano"], errors="coerce")
    dados["participantes"] = pd.to_numeric(dados["participantes"], errors="coerce")
    dados = dados.dropna(subset=["ano", "codigo_municipio", "participantes"])
    dados = dados.loc[
        dados["ano"].ge(ano_inicial) & dados["participantes"].ge(0)
    ]
    if dados.empty:
        return pd.DataFrame(columns=[
            "ano", "n_municipios", "participantes_total", "hhi", "gini",
            "top5_pct", "top10_pct",
        ])

    # Garante uma observação por município/ano, mesmo se a função for chamada
    # com uma base ainda não agregada.
    dados = (
        dados.groupby(["ano", "codigo_municipio"], as_index=False, sort=True)
        .agg(participantes=("participantes", "sum"))
    )

    resultados = []
    for ano, grupo in dados.groupby("ano", sort=True):
        valores = grupo["participantes"].dropna().clip(lower=0)
        total = float(valores.sum())
        ordenados = valores.sort_values(ascending=False)
        shares = valores / total if total > 0 else pd.Series(dtype=float)
        resultados.append({
            "ano": int(ano),
            "n_municipios": int(valores.size),
            "participantes_total": total,
            "hhi": float((shares ** 2).sum()) if len(shares) else float("nan"),
            "gini": _calcular_gini(valores.to_numpy()),
            "top5_pct": float(ordenados.head(5).sum() / total * 100) if total > 0 else float("nan"),
            "top10_pct": float(ordenados.head(10).sum() / total * 100) if total > 0 else float("nan"),
        })

    return pd.DataFrame(resultados).sort_values("ano").reset_index(drop=True)


_CACHE_TERRITORIO_LOCK = RLock()
_CHAVE_BASE_MUNICIPAL_ATUAL: tuple[str, str] | None = None
_UF_MALHA_ATUAL: str | None = None


@lru_cache(maxsize=1)
def _carregar_base_municipal_cache(uf: str, referencia: str) -> pd.DataFrame:
    """Carrega e agrega o painel de uma UF/referência; cache limitado a uma combinação UF/referência."""
    inicio = time.perf_counter()
    diretorio_uf = Path(CONSUMO_DIR) / f"uf={uf}"
    otimizado = diretorio_uf / "otimizado" / f"painel_{referencia}.parquet"
    original = diretorio_uf / "painel_municipal.parquet"
    with etapa("P1 território | validar variante otimizada", uf=uf):
        usar_otimizado = _manifesto_otimizado_valido(diretorio_uf, uf)
    caminho = otimizado if usar_otimizado else original
    layout = "otimizado" if usar_otimizado else "original"

    if not caminho.is_file():
        raise FileNotFoundError(f"Parquet de participação não encontrado: {caminho}")

    LOG.info(
        "DISTRIBUIÇÃO TERRITORIAL | UF=%s | ref=%s | layout=%s | arquivo=%s "
        "| colunas=%s",
        uf, referencia, layout, caminho.name,
        ["ano", "CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL", "n_participantes"],
    )
    with etapa("P1 território | ler Parquet seletivo", arquivo=caminho.name, layout=layout):
        dados = _ler_parquet_seletivo(caminho)
    with etapa("P1 território | selecionar ESC/PROVA", linhas_entrada=len(dados), referencia=referencia):
        dados, diagnostico_ref = selecionar_referencia_territorial(dados, referencia)
    LOG.info(
        "REFERÊNCIA | UF=%s | ref=%s | selecionados=%s | outras_referências=%s",
        uf, referencia, diagnostico_ref["registros_referencia"],
        diagnostico_ref["registros_outra_referencia"],
    )

    with etapa("P1 território | carregar códigos municipais pré-processados", uf=uf):
        codigos_uf = _carregar_codigos_municipais_uf(uf)
    with etapa("P1 território | filtrar registros pertencentes à UF", linhas_entrada=len(dados), codigos_uf=len(codigos_uf)):
        dados, diagnostico_uf = filtrar_municipios_da_uf(dados, codigos_uf)
    LOG.info(
        "RECORTE TERRITORIAL | UF=%s | ref=%s | códigos_na_uf=%s "
        "| registros_fora_uf=%s | participantes_fora_uf=%s",
        uf, referencia, diagnostico_uf["codigos_distintos_uf"],
        diagnostico_uf["registros_fora_uf"], diagnostico_uf["participantes_fora_uf"],
    )
    if dados.empty:
        raise ValueError(
            f"Nenhum registro da referência {referencia} corresponde à malha da UF {uf}."
        )

    with etapa("P1 território | agregar participação por município/ano", linhas_entrada=len(dados)):
        base = agregar_participacao_municipal(dados)
    LOG.info(
        "DISTRIBUIÇÃO TERRITORIAL CONCLUÍDA | UF=%s | ref=%s | anos=%s–%s "
        "| linhas_municipais=%s | tempo=%.3fs",
        uf, referencia, int(base["ano"].min()), int(base["ano"].max()),
        len(base), time.perf_counter() - inicio,
    )
    return base


def carregar_base_participacao_municipal(
    uf: str = "PA",
    referencia: Literal["ESC", "PROVA"] = "ESC",
) -> pd.DataFrame:
    """Carrega a série municipal; devolve cópia para proteger o cache."""
    codigo_uf = str(uf).strip().upper()
    ref = str(referencia).strip().upper()
    if len(codigo_uf) != 2 or not codigo_uf.isalpha():
        raise ValueError(f"UF inválida: {uf!r}")
    if ref not in REFERENCIAS:
        raise ValueError(f"Referência territorial inválida: {referencia!r}")
    global _CHAVE_BASE_MUNICIPAL_ATUAL
    chave = (codigo_uf, ref)
    with _CACHE_TERRITORIO_LOCK:
        if _CHAVE_BASE_MUNICIPAL_ATUAL != chave:
            _carregar_base_municipal_cache.cache_clear()
            _CHAVE_BASE_MUNICIPAL_ATUAL = chave
        return _carregar_base_municipal_cache(codigo_uf, ref).copy(deep=False)


@lru_cache(maxsize=1)
def _carregar_malha_cache(uf: str) -> tuple[pd.DataFrame, dict]:
    """Carrega atributos e GeoJSON previamente preparados, sem ler shapefile."""
    inicio = time.perf_counter()
    with etapa("P1 malha | carregar atributos geográficos preparados", uf=uf):
        registros = carregar_atributos_municipais(uf)
        atributos = pd.DataFrame.from_records(
            registros, columns=["codigo_municipio", "NM_MUN"]
        )
    with etapa("P1 malha | carregar GeoJSON preparado", uf=uf):
        geojson = carregar_geojson_municipal(uf, perfil="p1")

    if atributos.empty or not isinstance(geojson, dict):
        raise ValueError(f"Artefatos geográficos vazios ou inválidos para UF={uf}.")
    codigos_atributos = set(atributos["codigo_municipio"].astype(str))
    codigos_geojson = {
        str((feature.get("properties") or {}).get("codigo_municipio", ""))
        for feature in geojson.get("features", [])
    }
    if codigos_atributos != codigos_geojson:
        raise ValueError(
            f"Divergência entre atributos e GeoJSON P1 para UF={uf}: "
            f"atributos={len(codigos_atributos)}, geometrias={len(codigos_geojson)}. "
            "Reexecute preparar_geografia_dashboard.py."
        )

    LOG.info(
        "MALHA TERRITORIAL | UF=%s | municípios=%s | origem=artefatos pré-processados | tempo=%.3fs",
        uf, len(atributos), time.perf_counter() - inicio,
    )
    return atributos, geojson


def carregar_malha_municipal(uf: str) -> tuple[pd.DataFrame, dict]:
    """Retorna atributos municipais e GeoJSON, protegendo o cache de atributos."""
    codigo_uf = str(uf).strip().upper()
    if len(codigo_uf) != 2 or not codigo_uf.isalpha():
        raise ValueError(f"UF inválida: {uf!r}")
    global _UF_MALHA_ATUAL
    with _CACHE_TERRITORIO_LOCK:
        if _UF_MALHA_ATUAL != codigo_uf:
            _carregar_malha_cache.cache_clear()
            _UF_MALHA_ATUAL = codigo_uf
        atributos, geojson = _carregar_malha_cache(codigo_uf)
        return atributos.copy(deep=False), geojson


def preparar_mapa_municipal(
    base: pd.DataFrame,
    malha: pd.DataFrame,
    ano: int,
) -> pd.DataFrame:
    """Junta a participação anual à malha sem transformar ausência em zero."""
    obrigatorias_base = {"ano", "codigo_municipio", "participantes"}
    obrigatorias_malha = {"codigo_municipio", "NM_MUN"}
    faltantes_base = obrigatorias_base - set(base.columns)
    faltantes_malha = obrigatorias_malha - set(malha.columns)
    if faltantes_base or faltantes_malha:
        raise ValueError(
            f"Colunas ausentes — base: {sorted(faltantes_base)}; "
            f"malha: {sorted(faltantes_malha)}"
        )

    ano_ref = int(ano)
    anual = base.loc[pd.to_numeric(base["ano"], errors="coerce").eq(ano_ref)].copy()
    anual["participantes"] = pd.to_numeric(anual["participantes"], errors="coerce")
    anual = anual.groupby("codigo_municipio", as_index=False).agg(
        participantes=("participantes", "sum")
    )
    if anual["codigo_municipio"].duplicated().any():
        raise ValueError(f"Há códigos municipais duplicados em {ano_ref}.")

    mapa = malha[["codigo_municipio", "NM_MUN"]].copy()
    mapa = mapa.merge(
        anual,
        on="codigo_municipio",
        how="left",
        validate="one_to_one",
    )
    total = float(mapa["participantes"].sum(min_count=1))
    if pd.notna(total) and total > 0:
        mapa["participacao_percentual"] = mapa["participantes"] / total * 100
    else:
        mapa["participacao_percentual"] = float("nan")
    mapa["ano"] = ano_ref
    return mapa


def calcular_resumo_territorial(mapa: pd.DataFrame) -> dict[str, int | float | str | None]:
    """Calcula cobertura, maior participação e parcela dos 10 maiores municípios."""
    obrigatorias = {"NM_MUN", "participantes", "participacao_percentual"}
    faltantes = obrigatorias - set(mapa.columns)
    if faltantes:
        raise ValueError(f"Colunas ausentes para o resumo territorial: {sorted(faltantes)}")

    validos = mapa.dropna(subset=["participantes"]).copy()
    total_malha = int(len(mapa))
    n_municipios = int(len(validos))
    total = float(validos["participantes"].sum()) if n_municipios else 0.0
    ordenados = validos.sort_values("participantes", ascending=False)

    if total > 0 and not ordenados.empty:
        primeiro = ordenados.iloc[0]
        top10 = ordenados.head(10)["participantes"].sum() / total * 100
        nome_top1 = str(primeiro["NM_MUN"])
        percentual_top1 = float(primeiro["participacao_percentual"])
    else:
        nome_top1 = None
        percentual_top1 = None
        top10 = None

    return {
        "total_municipios_malha": total_malha,
        "municipios_com_registro": n_municipios,
        "cobertura_percentual": (n_municipios / total_malha * 100) if total_malha else None,
        "total_participantes": int(round(total)),
        "municipio_maior_participacao": nome_top1,
        "percentual_maior_municipio": percentual_top1,
        "percentual_top10": float(top10) if top10 is not None else None,
    }


def limpar_cache_territorial() -> None:
    """Limpa os caches limitados de dados municipais e geometrias."""
    global _CHAVE_BASE_MUNICIPAL_ATUAL, _UF_MALHA_ATUAL
    with _CACHE_TERRITORIO_LOCK:
        _carregar_base_municipal_cache.cache_clear()
        _carregar_malha_cache.cache_clear()
        _carregar_codigos_municipais_uf.cache_clear()
        _CHAVE_BASE_MUNICIPAL_ATUAL = None
        _UF_MALHA_ATUAL = None
    gc.collect()
