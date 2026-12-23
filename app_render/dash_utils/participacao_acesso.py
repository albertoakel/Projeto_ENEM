# update: 22/12/2026 - 15:47 (UTC-3)
"""Dados anuais dos módulos de dependência administrativa e presença.

A leitura prefere a variante ESC/PROVA otimizada quando o manifesto e o schema
confirmam a presença de todos os campos necessários. Conjuntos antigos ou
incompatíveis usam o painel original com projeção de colunas.

As regras de cálculo reproduzem as utilizadas nos estudos Q1 e Q3, sem
importar o módulo EDA completo (que também carrega dependências de notebook,
visualização e estatística não necessárias no Dash).
"""

from __future__ import annotations

import logging
import time
from functools import lru_cache
from pathlib import Path
from threading import RLock

import numpy as np
import pandas as pd

from dash_utils.perf import etapa

from .participacao import (
    CONSUMO_DIR,
    _carregar_codigos_municipais_uf,
    filtrar_municipios_da_uf,
    selecionar_referencia_territorial,
    _aplicar_downcast_runtime,
    _manifesto_otimizado_valido,
)

LOG = logging.getLogger("enem.participacao_acesso")

COLUNAS_OBRIGATORIAS = (
    "ano",
    "CO_MUNICIPIO_TERRITORIO",
    "TIPO_REFERENCIA_TERRITORIAL",
    "n_participantes",
    "n_escola_federal",
    "n_escola_estadual",
    "n_escola_municipal",
    "n_escola_privada",
    "n_presentes",
    "n_ausentes",
    "n_validos_cn",
    "n_validos_redacao",
)
COLUNAS_OPCIONAIS = ("n_escola_nao_informada",)
REFERENCIAS = ("ESC", "PROVA")
ANOS_SEM_DEPENDENCIA = (1998, 1999, 2000)


def _somar_com_minimo_um(valores: pd.Series):
    """Mantém NaN quando todo o grupo está sem informação."""
    return valores.sum(min_count=1)


def _ler_painel_acesso(caminho: Path) -> pd.DataFrame:
    """Lê somente as colunas necessárias do painel original, sem geometria."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    with etapa("P1 acesso | ler schema do painel", arquivo=caminho.name):
        schema = pq.read_schema(caminho)
    nomes_schema = set(schema.names)
    faltantes = sorted(set(COLUNAS_OBRIGATORIAS) - nomes_schema)
    if faltantes:
        raise ValueError(
            "O painel original não contém as colunas necessárias aos módulos "
            "de dependência e presença: " + ", ".join(faltantes)
        )

    colunas = list(COLUNAS_OBRIGATORIAS)
    colunas.extend(c for c in COLUNAS_OPCIONAIS if c in nomes_schema)

    colunas_dictionary = [
        nome
        for nome in ("CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL")
        if pa.types.is_string(schema.field(nome).type)
        or pa.types.is_large_string(schema.field(nome).type)
    ]
    with etapa("P1 acesso | abrir arquivo e ler colunas Arrow", arquivo=caminho.name, colunas=len(colunas)):
        arquivo = pq.ParquetFile(caminho, read_dictionary=colunas_dictionary)
        tabela = arquivo.read(columns=colunas, use_threads=False)
    with etapa("P1 acesso | converter Arrow para Pandas", arquivo=caminho.name):
        dados = tabela.to_pandas()

    with etapa("P1 acesso | downcast numérico runtime", arquivo=caminho.name):
        dados = _aplicar_downcast_runtime(dados)
    return dados


def padronizar_presenca_ausencia(dados: pd.DataFrame) -> pd.DataFrame:
    """Padroniza presença/ausência conforme o período histórico do ENEM.

    1998–2008: contagens diretas;
    2009–2016: notas válidas em Ciências da Natureza como referência;
    2017–2025: notas válidas em Redação como referência.
    """
    obrigatorias = {
        "ano", "n_participantes", "n_presentes", "n_ausentes",
        "n_validos_cn", "n_validos_redacao",
    }
    faltantes = sorted(obrigatorias - set(dados.columns))
    if faltantes:
        raise ValueError(
            "Colunas ausentes para padronizar presença: " + ", ".join(faltantes)
        )

    saida = dados.copy()
    for coluna in obrigatorias:
        saida[coluna] = pd.to_numeric(saida[coluna], errors="coerce")

    presentes_originais = saida["n_presentes"].copy()
    ausentes_originais = saida["n_ausentes"].copy()
    ano = saida["ano"]

    saida["n_presentes"] = np.nan
    saida["n_ausentes"] = np.nan
    saida["metodo_presenca"] = pd.NA

    direto = ano.between(1998, 2008)
    referencia_cn = ano.between(2009, 2016)
    referencia_redacao = ano.between(2017, 2025)

    saida.loc[direto, "n_presentes"] = presentes_originais.loc[direto]
    saida.loc[direto, "n_ausentes"] = ausentes_originais.loc[direto]
    saida.loc[direto, "metodo_presenca"] = "DIRETO"

    saida.loc[referencia_cn, "n_presentes"] = saida.loc[
        referencia_cn, "n_validos_cn"
    ]
    saida.loc[referencia_cn, "n_ausentes"] = (
        saida.loc[referencia_cn, "n_participantes"]
        - saida.loc[referencia_cn, "n_validos_cn"]
    )
    saida.loc[referencia_cn, "metodo_presenca"] = "VALIDOS_CN"

    saida.loc[referencia_redacao, "n_presentes"] = saida.loc[
        referencia_redacao, "n_validos_redacao"
    ]
    saida.loc[referencia_redacao, "n_ausentes"] = (
        saida.loc[referencia_redacao, "n_participantes"]
        - saida.loc[referencia_redacao, "n_validos_redacao"]
    )
    saida.loc[referencia_redacao, "metodo_presenca"] = "VALIDOS_REDACAO"

    saida["n_presenca_informada"] = (
        saida["n_presentes"] + saida["n_ausentes"]
    )
    return saida


def calcular_presenca_anual(dados: pd.DataFrame) -> pd.DataFrame:
    """Agrega presentes e ausentes e calcula taxas sobre o total informado."""
    padronizados = padronizar_presenca_ausencia(dados)
    anual = (
        padronizados.groupby("ano", as_index=False, sort=True)
        .agg(
            n_participantes=("n_participantes", _somar_com_minimo_um),
            presentes=("n_presentes", _somar_com_minimo_um),
            ausentes=("n_ausentes", _somar_com_minimo_um),
            informados=("n_presenca_informada", _somar_com_minimo_um),
            metodo_presenca=("metodo_presenca", "first"),
        )
        .sort_values("ano")
        .reset_index(drop=True)
    )
    denominador = anual["informados"].where(anual["informados"].gt(0))
    anual["pct_presenca"] = anual["presentes"].div(denominador) * 100
    anual["pct_ausencia"] = anual["ausentes"].div(denominador) * 100
    return anual


def calcular_dependencia_anual(dados: pd.DataFrame) -> pd.DataFrame:
    """Agrega participantes por dependência, preservando não informados.

    Os percentuais das quatro categorias classificadas usam como denominador
    a soma de federal, estadual, municipal e privada. A categoria não
    informada permanece separada e usa o total de participantes como base
    para seu percentual. Não é estimada como resíduo.
    """
    colunas = {
        "federal": "n_escola_federal",
        "estadual": "n_escola_estadual",
        "municipal": "n_escola_municipal",
        "privada": "n_escola_privada",
    }
    obrigatorias = {"ano", "n_participantes", *colunas.values()}
    faltantes = sorted(obrigatorias - set(dados.columns))
    if faltantes:
        raise ValueError(
            "Colunas ausentes para dependência administrativa: "
            + ", ".join(faltantes)
        )

    base = dados.copy()
    base["ano"] = pd.to_numeric(base["ano"], errors="coerce")
    base["n_participantes"] = pd.to_numeric(
        base["n_participantes"], errors="coerce"
    )
    colunas_agregacao = dict(colunas)
    if "n_escola_nao_informada" in base.columns:
        colunas_agregacao["nao_informada"] = "n_escola_nao_informada"
    else:
        base["n_escola_nao_informada"] = np.nan
        colunas_agregacao["nao_informada"] = "n_escola_nao_informada"

    for coluna in colunas_agregacao.values():
        base[coluna] = pd.to_numeric(base[coluna], errors="coerce")

    agregacoes = {
        nome: (coluna, _somar_com_minimo_um)
        for nome, coluna in colunas_agregacao.items()
    }
    agregacoes["n_participantes"] = ("n_participantes", _somar_com_minimo_um)

    anual = (
        base.groupby("ano", as_index=False, sort=True)
        .agg(**agregacoes)
        .sort_values("ano")
        .reset_index(drop=True)
    )

    sem_informacao = anual["ano"].isin(ANOS_SEM_DEPENDENCIA)
    anual.loc[sem_informacao, list(colunas_agregacao)] = np.nan

    categorias = ["federal", "estadual", "municipal", "privada"]
    anual["n_dependencia_classificada"] = anual[categorias].sum(
        axis=1, min_count=1
    )
    anual["n_publica"] = anual[["federal", "estadual", "municipal"]].sum(
        axis=1, min_count=3
    )
    anual["n_privada"] = anual["privada"]
    anual["n_dependencia_nao_informada"] = anual["nao_informada"]

    denominador_classificado = anual["n_dependencia_classificada"].where(
        anual["n_dependencia_classificada"].gt(0)
    )
    for categoria in categorias:
        anual[f"pct_{categoria}"] = (
            anual[categoria].div(denominador_classificado) * 100
        )
    anual["pct_publica"] = (
        anual["n_publica"].div(denominador_classificado) * 100
    )
    anual["pct_privada"] = (
        anual["n_privada"].div(denominador_classificado) * 100
    )

    denominador_total = anual["n_participantes"].where(
        anual["n_participantes"].gt(0)
    )
    anual["pct_nao_informada_sobre_participantes"] = (
        anual["n_dependencia_nao_informada"].div(denominador_total) * 100
    )
    return anual


_ACESSO_CACHE_LOCK = RLock()
_CHAVE_ACESSO_ATUAL: tuple[str, str] | None = None


@lru_cache(maxsize=1)
def _carregar_base_acesso_cache(uf: str, referencia: str) -> pd.DataFrame:
    """Lê o painel da referência solicitada, preferindo a variante otimizada."""
    inicio = time.perf_counter()
    diretorio_uf = Path(CONSUMO_DIR) / f"uf={uf}"
    caminho_original = diretorio_uf / "painel_municipal.parquet"
    caminho_otimizado = diretorio_uf / "otimizado" / f"painel_{referencia}.parquet"

    usar_otimizado = False
    caminho = caminho_original
    with etapa("P1 acesso | validar variante otimizada", uf=uf, referencia=referencia):
        if _manifesto_otimizado_valido(diretorio_uf, uf) and caminho_otimizado.is_file():
            try:
                import pyarrow.parquet as pq
                schema_otimizado = pq.read_schema(caminho_otimizado)
                faltantes_otimizados = sorted(
                    set(COLUNAS_OBRIGATORIAS) - set(schema_otimizado.names)
                )
                if not faltantes_otimizados:
                    usar_otimizado = True
                    caminho = caminho_otimizado
                else:
                    LOG.warning(
                        "PARTICIPAÇÃO E ACESSO | painel otimizado sem colunas %s; usando original",
                        faltantes_otimizados,
                    )
            except Exception as exc:
                LOG.warning(
                    "PARTICIPAÇÃO E ACESSO | não foi possível validar painel otimizado; "
                    "usando original | detalhe=%s",
                    exc,
                )

    if not caminho.is_file():
        raise FileNotFoundError(
            "Não foi encontrado painel compatível para presença/dependência. "
            f"Origem consultada: {caminho}"
        )

    LOG.info(
        "PARTICIPAÇÃO E ACESSO | iniciando | UF=%s | ref=%s | layout=%s "
        "| arquivo=%s | projeção=%s",
        uf,
        referencia,
        "otimizado" if usar_otimizado else "original",
        caminho.name,
        list(COLUNAS_OBRIGATORIAS) + list(COLUNAS_OPCIONAIS),
    )
    with etapa("P1 acesso | ler painel Parquet", arquivo=caminho.name, layout="otimizado" if usar_otimizado else "original"):
        dados = _ler_painel_acesso(caminho)
    with etapa("P1 acesso | selecionar referência ESC/PROVA", linhas_entrada=len(dados), referencia=referencia):
        dados, diagnostico_ref = selecionar_referencia_territorial(dados, referencia)
    LOG.info(
        "PARTICIPAÇÃO E ACESSO | referência selecionada=%s | outros=%s",
        diagnostico_ref["registros_referencia"],
        diagnostico_ref["registros_outra_referencia"],
    )

    with etapa("P1 acesso | carregar códigos municipais pré-processados", uf=uf):
        codigos_uf = _carregar_codigos_municipais_uf(uf)
    with etapa("P1 acesso | filtrar municípios pertencentes à UF", linhas_entrada=len(dados), codigos_uf=len(codigos_uf)):
        dados, diagnostico_uf = filtrar_municipios_da_uf(dados, codigos_uf)
    LOG.info(
        "PARTICIPAÇÃO E ACESSO | códigos_na_uf=%s | registros_fora_uf=%s",
        diagnostico_uf["codigos_distintos_uf"],
        diagnostico_uf["registros_fora_uf"],
    )
    if dados.empty:
        raise ValueError(
            f"Nenhum registro da referência {referencia} corresponde à UF {uf}."
        )

    with etapa("P1 acesso | calcular dependência administrativa", linhas_entrada=len(dados)):
        dependencia = calcular_dependencia_anual(dados)
    with etapa("P1 acesso | calcular presença e ausência", linhas_entrada=len(dados)):
        presenca = calcular_presenca_anual(dados)
    with etapa("P1 acesso | combinar séries anuais", anos_dependencia=len(dependencia), anos_presenca=len(presenca)):
        anual = dependencia.merge(
            presenca.drop(columns=["n_participantes"]),
            on="ano",
            how="outer",
            validate="one_to_one",
        ).sort_values("ano").reset_index(drop=True)

    LOG.info(
        "PARTICIPAÇÃO E ACESSO | concluído | UF=%s | ref=%s | anos=%s–%s "
        "| linhas_anuais=%s | tempo=%.3fs",
        uf,
        referencia,
        int(anual["ano"].min()),
        int(anual["ano"].max()),
        len(anual),
        time.perf_counter() - inicio,
    )
    return anual


def carregar_base_acesso_anual(
    uf: str = "PA",
    referencia: str = "ESC",
) -> pd.DataFrame:
    """Retorna a base anual agregada, protegendo o DataFrame em cache."""
    codigo_uf = str(uf).strip().upper()
    ref = str(referencia).strip().upper()
    if len(codigo_uf) != 2 or not codigo_uf.isalpha():
        raise ValueError(f"UF inválida: {uf!r}")
    if ref not in REFERENCIAS:
        raise ValueError(f"Referência territorial inválida: {referencia!r}")
    global _CHAVE_ACESSO_ATUAL
    chave = (codigo_uf, ref)
    with _ACESSO_CACHE_LOCK:
        if _CHAVE_ACESSO_ATUAL != chave:
            _carregar_base_acesso_cache.cache_clear()
            _CHAVE_ACESSO_ATUAL = chave
        return _carregar_base_acesso_cache(codigo_uf, ref).copy(deep=False)


def limpar_cache_acesso() -> None:
    """Limpa o cache da base anual complementar."""
    global _CHAVE_ACESSO_ATUAL
    with _ACESSO_CACHE_LOCK:
        _carregar_base_acesso_cache.cache_clear()
        _CHAVE_ACESSO_ATUAL = None
