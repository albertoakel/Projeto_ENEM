# update: 22/12/2026 - 15:47 (UTC-3)
"""Leitura seletiva e agregação da participação no ENEM para a Página 01.

A implementação reproduz a semântica territorial de ``read_allfiles2`` para
uma única tabela: ``painel``. Ela lê somente o Parquet da referência solicitada
(ESC ou PROVA), aplica a normalização RESIDENCIA -> ESC e mantém somente os
municípios pertencentes à malha da UF selecionada.

Diferença de eficiência em relação a ``read_allfiles2``:
- lê somente a tabela painel, não as quatro bases;
- projeta somente quatro colunas;
- lê a tabela de atributos da malha, sem geometrias;
- não cria GeoDataFrame nem carrega dados de outras páginas.

Semântica territorial:
- ESC: município da escola. Escolas fora da UF selecionada não entram na
  cobertura municipal ESC dessa UF.
- PROVA: município de aplicação. Participantes vinculados a escolas de outras
  UFs podem ser contabilizados na UF selecionada quando fizeram a prova nela.
"""

from __future__ import annotations

import logging
import time
from functools import lru_cache
from pathlib import Path
from typing import Literal

import pandas as pd

from dash_utils.perf import etapa

from .config import CONSUMO_DIR, DATA_DIR
from .geografia import carregar_codigos_municipais_uf

LOG = logging.getLogger("enem.participacao")

REFERENCIAS = ("ESC", "PROVA")
BASES_OTIMIZADAS = ("painel", "faixa", "grupo", "dsp")
COLUNAS_LEITURA = (
    "ano",
    "CO_MUNICIPIO_TERRITORIO",
    "TIPO_REFERENCIA_TERRITORIAL",
    "n_participantes",
)
ANO_COBERTURA_KPI = 2025


def _normalizar_codigo_municipal(codigos: pd.Series) -> pd.Series:
    """Normaliza códigos IBGE sem perder zeros à esquerda."""
    return (
        codigos.astype("string")
        .str.strip()
        .str.replace(r"\.0+$", "", regex=True)
        .str.zfill(7)
    )


def _normalizar_tipo_referencia(valores: pd.Series) -> pd.Series:
    """Aplica a mesma normalização de referência usada no loader do projeto."""
    tipo = valores.astype("string").str.strip().str.upper()
    return tipo.replace({"RESIDENCIA": "ESC"})


def _aplicar_downcast_runtime(df: pd.DataFrame) -> pd.DataFrame:
    """Reduz tipos numéricos em memória, sem alterar os Parquets de origem."""
    for coluna in df.columns:
        serie = df[coluna]
        tipo = str(serie.dtype)
        if pd.api.types.is_integer_dtype(serie.dtype) and tipo in ("int64", "uint64"):
            df[coluna] = pd.to_numeric(serie, downcast="integer")
        elif pd.api.types.is_float_dtype(serie.dtype) and tipo == "float64":
            df[coluna] = serie.astype("float32")
    return df


def _ler_parquet_seletivo(caminho: Path) -> pd.DataFrame:
    """Lê quatro colunas do Parquet, sem threads e com dictionary read strings."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    with etapa("Parquet P1 | ler schema do painel", arquivo=caminho.name):
        schema = pq.read_schema(caminho)
    faltantes = sorted(set(COLUNAS_LEITURA) - set(schema.names))
    if faltantes:
        raise ValueError(
            f"Colunas ausentes em {caminho.name}: {', '.join(faltantes)}"
        )

    colunas_dictionary = [
        coluna
        for coluna in ("CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL")
        if pa.types.is_string(schema.field(coluna).type)
        or pa.types.is_large_string(schema.field(coluna).type)
    ]

    with etapa("Parquet P1 | abrir arquivo e ler colunas Arrow", arquivo=caminho.name, colunas=len(COLUNAS_LEITURA)):
        arquivo = pq.ParquetFile(caminho, read_dictionary=colunas_dictionary)
        tabela = arquivo.read(columns=list(COLUNAS_LEITURA), use_threads=False)
    with etapa("Parquet P1 | converter Arrow para Pandas", arquivo=caminho.name):
        dados = tabela.to_pandas()

    with etapa("Parquet P1 | downcast numérico runtime", arquivo=caminho.name):
        dados = _aplicar_downcast_runtime(dados)
    return dados


def _manifesto_otimizado_valido(diretorio_uf: Path, uf: str) -> bool:
    """Delega a validação do manifesto ao loader central de Parquet."""
    from .features_names import _parquets_otimizados_disponiveis

    return _parquets_otimizados_disponiveis(str(uf).strip().upper(), "ESC")


@lru_cache(maxsize=1)
def _carregar_codigos_municipais_uf(uf: str) -> frozenset[str]:
    """Lê códigos municipais dos atributos pré-processados, sem abrir shapefile."""
    codigo_uf = str(uf).strip().upper()
    if len(codigo_uf) != 2 or not codigo_uf.isalpha():
        raise ValueError(f"UF inválida: {uf!r}")
    with etapa("Geografia | carregar códigos municipais pré-processados", uf=codigo_uf):
        validos = carregar_codigos_municipais_uf(codigo_uf)
    if not validos:
        raise ValueError(f"Os artefatos geográficos não contêm códigos válidos para UF={codigo_uf}.")
    LOG.info("MALHA MUNICIPAL | UF=%s | códigos_com_nome=%s | origem=JSON preparado", codigo_uf, len(validos))
    return validos


def selecionar_referencia_territorial(
    dados: pd.DataFrame,
    referencia: Literal["ESC", "PROVA"],
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Seleciona ESC/PROVA com as mesmas regras do loader compartilhado.

    RESIDENCIA é normalizada para ESC. Depois da normalização, somente a
    referência solicitada permanece na tabela.
    """
    if referencia not in REFERENCIAS:
        raise ValueError(f"Referência inválida: {referencia!r}")
    if "TIPO_REFERENCIA_TERRITORIAL" not in dados.columns:
        raise ValueError("Coluna TIPO_REFERENCIA_TERRITORIAL ausente.")

    with etapa("Dados P1 | normalizar e filtrar referência territorial", linhas_entrada=len(dados), referencia=referencia):
        tipos = _normalizar_tipo_referencia(dados["TIPO_REFERENCIA_TERRITORIAL"])
        mascara = tipos.eq(referencia)
        saida = dados.loc[mascara].copy()
        saida["TIPO_REFERENCIA_TERRITORIAL"] = referencia

    diagnostico = {
        "registros_entrada": int(len(dados)),
        "registros_referencia": int(mascara.sum()),
        "registros_outra_referencia": int((~mascara).sum()),
    }
    return saida, diagnostico


def filtrar_municipios_da_uf(
    dados: pd.DataFrame,
    codigos_municipais_uf: set[str] | frozenset[str],
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Mantém municípios da UF na referência ESC ou PROVA selecionada.

    Registros cuja localização da referência fica em outra UF são excluídos
    desta visão municipal. Isso não elimina a distinção ESC/PROVA: um
    participante com escola fora da UF pode aparecer na visão PROVA da UF onde
    realizou o exame.
    """
    obrigatorias = {"CO_MUNICIPIO_TERRITORIO", "n_participantes"}
    faltantes = sorted(obrigatorias - set(dados.columns))
    if faltantes:
        raise ValueError(f"Colunas necessárias ausentes: {', '.join(faltantes)}")

    with etapa("Dados P1 | normalizar códigos e criar máscara da UF", linhas_entrada=len(dados), codigos_municipais=len(codigos_municipais_uf)):
        codigos = _normalizar_codigo_municipal(dados["CO_MUNICIPIO_TERRITORIO"])
        mascara = codigos.isin(codigos_municipais_uf)
        participantes = pd.to_numeric(dados["n_participantes"], errors="coerce")
        excluidos = participantes.loc[~mascara].sum(min_count=1)

    diagnostico = {
        "codigos_distintos_entrada": int(codigos.nunique(dropna=True)),
        "codigos_distintos_uf": int(codigos.loc[mascara].nunique(dropna=True)),
        "registros_fora_uf": int((~mascara).sum()),
        "participantes_fora_uf": int(excluidos) if pd.notna(excluidos) else 0,
    }

    with etapa("Dados P1 | materializar recorte territorial da UF", linhas_entrada=len(dados), registros_saida=int(mascara.sum())):
        saida = dados.loc[mascara].copy()
        saida["CO_MUNICIPIO_TERRITORIO"] = codigos.loc[mascara]
    return saida, diagnostico


def calcular_serie_participacao(dados: pd.DataFrame) -> pd.DataFrame:
    """Agrega participantes por ano e calcula variações entre anos consecutivos."""
    obrigatorias = {"ano", "CO_MUNICIPIO_TERRITORIO", "n_participantes"}
    faltantes = sorted(obrigatorias - set(dados.columns))
    if faltantes:
        raise ValueError(f"Colunas necessárias ausentes: {', '.join(faltantes)}")

    with etapa("Dados P1 | projetar dados para série de participação", linhas_entrada=len(dados)):
        base = dados.loc[:, [
            "ano", "CO_MUNICIPIO_TERRITORIO", "n_participantes"
        ]].copy()
    with etapa("Dados P1 | normalizar colunas da série de participação", linhas=len(base)):
        base["ano"] = pd.to_numeric(base["ano"], errors="coerce")
        base["n_participantes"] = pd.to_numeric(
            base["n_participantes"], errors="coerce"
        )
        base["CO_MUNICIPIO_TERRITORIO"] = _normalizar_codigo_municipal(
            base["CO_MUNICIPIO_TERRITORIO"]
        )
    with etapa("Dados P1 | remover linhas inválidas da série", linhas=len(base)):
        base = base.dropna(
            subset=["ano", "CO_MUNICIPIO_TERRITORIO", "n_participantes"]
        )
        base = base.loc[base["CO_MUNICIPIO_TERRITORIO"].ne("")]

    if base.empty:
        raise ValueError("Não há registros válidos para calcular a participação.")

    with etapa("Dados P1 | converter ano para inteiro", linhas=len(base)):
        base["ano"] = base["ano"].astype("int64")
    with etapa("Dados P1 | agregar série anual de participação", linhas=len(base)):
        serie = (
            base.groupby("ano", as_index=False)
            .agg(
                participantes=("n_participantes", "sum"),
                municipios=("CO_MUNICIPIO_TERRITORIO", "nunique"),
                n_registros=("n_participantes", "size"),
            )
            .sort_values("ano")
            .reset_index(drop=True)
        )

    anos_consecutivos = serie["ano"].diff().eq(1)
    serie["variacao_absoluta"] = serie["participantes"].diff().where(
        anos_consecutivos
    )
    serie["variacao_percentual"] = (
        serie["participantes"].pct_change(fill_method=None) * 100
    ).where(anos_consecutivos)
    return serie


def calcular_indicadores_participacao(
    serie: pd.DataFrame,
    ano_cobertura: int = ANO_COBERTURA_KPI,
) -> dict[str, int | float | None]:
    """Calcula os quatro indicadores de síntese do Módulo 1."""
    if serie.empty:
        raise ValueError("A série de participação está vazia.")

    ordenada = serie.sort_values("ano").reset_index(drop=True)
    ultimo = ordenada.iloc[-1]
    cobertura = ordenada.loc[ordenada["ano"].eq(ano_cobertura)]
    total = ordenada["participantes"].sum(min_count=1)

    return {
        "ano_inicio": int(ordenada["ano"].min()),
        "ano_fim": int(ultimo["ano"]),
        "total_participacoes": int(total) if pd.notna(total) else None,
        "ano_ultimo": int(ultimo["ano"]),
        "participantes_ultimo_ano": (
            int(ultimo["participantes"])
            if pd.notna(ultimo["participantes"]) else None
        ),
        "variacao_percentual_ultimo_ano": (
            float(ultimo["variacao_percentual"])
            if pd.notna(ultimo["variacao_percentual"]) else None
        ),
        "ano_variacao_anterior": (
            int(ultimo["ano"]) - 1
            if pd.notna(ultimo["variacao_percentual"]) else None
        ),
        "ano_cobertura": int(ano_cobertura),
        "municipios_cobertura": (
            int(cobertura.iloc[0]["municipios"])
            if not cobertura.empty else None
        ),
    }


def carregar_serie_participacao(
    uf: str = "PA",
    referencia: Literal["ESC", "PROVA"] = "ESC",
    consumo_dir: Path | None = None,
    data_dir: Path | None = None,
) -> pd.DataFrame:
    """Carrega somente painel + colunas necessárias e aplica semântica ESC/PROVA.

    A leitura seletiva preserva o comportamento territorial de ``read_allfiles2``
    sem carregar ``faixa``, ``grupo``, ``dsp`` ou geometrias:
      1. seleciona o arquivo físico da referência, quando otimizado;
      2. normaliza RESIDENCIA -> ESC e filtra a referência;
      3. mantém códigos presentes na malha municipal da UF;
      4. agrega os participantes por ano.
    """
    codigo_uf = str(uf).strip().upper()
    ref = str(referencia).strip().upper()
    if len(codigo_uf) != 2 or not codigo_uf.isalpha():
        raise ValueError(f"UF inválida: {uf!r}")
    if ref not in REFERENCIAS:
        raise ValueError(f"Referência inválida: {referencia!r}")

    raiz_consumo = Path(consumo_dir) if consumo_dir is not None else Path(CONSUMO_DIR)
    raiz_dados = Path(data_dir) if data_dir is not None else Path(DATA_DIR)
    diretorio_uf = raiz_consumo / f"uf={codigo_uf}"
    arquivo_otimizado = diretorio_uf / "otimizado" / f"painel_{ref}.parquet"
    arquivo_original = diretorio_uf / "painel_municipal.parquet"

    inicio = time.perf_counter()
    usar_otimizado = _manifesto_otimizado_valido(diretorio_uf, codigo_uf)
    caminho = arquivo_otimizado if usar_otimizado else arquivo_original
    layout = "otimizado" if usar_otimizado else "original"

    if not caminho.is_file():
        raise FileNotFoundError(f"Parquet de participação não encontrado: {caminho}")

    LOG.info(
        "PARTICIPAÇÃO | UF=%s | referência=%s | layout=%s | arquivo=%s | colunas=%s",
        codigo_uf, ref, layout, caminho.name, list(COLUNAS_LEITURA),
    )

    dados = _ler_parquet_seletivo(caminho)
    dados, diagnostico_ref = selecionar_referencia_territorial(dados, ref)
    LOG.info(
        "REFERÊNCIA TERRITORIAL | UF=%s | ref=%s | entrada=%s | selecionados=%s "
        "| outras_referências=%s",
        codigo_uf, ref, diagnostico_ref["registros_entrada"],
        diagnostico_ref["registros_referencia"],
        diagnostico_ref["registros_outra_referencia"],
    )

    codigos_municipais_uf = _carregar_codigos_municipais_uf(codigo_uf)
    dados, diagnostico_uf = filtrar_municipios_da_uf(
        dados, codigos_municipais_uf
    )
    LOG.info(
        "RECORTE MUNICIPAL DA REFERÊNCIA | UF=%s | ref=%s | códigos_entrada=%s "
        "| códigos_na_uf=%s | registros_fora_uf=%s | participantes_fora_uf=%s",
        codigo_uf, ref,
        diagnostico_uf["codigos_distintos_entrada"],
        diagnostico_uf["codigos_distintos_uf"],
        diagnostico_uf["registros_fora_uf"],
        diagnostico_uf["participantes_fora_uf"],
    )

    if dados.empty:
        raise ValueError(
            f"Nenhum registro da referência {ref} corresponde à malha municipal "
            f"da UF {codigo_uf}."
        )

    serie = calcular_serie_participacao(dados)
    serie.attrs["uf"] = codigo_uf
    serie.attrs["referencia"] = ref
    serie.attrs["semantica_referencia"] = (
        "município da escola" if ref == "ESC" else "município de aplicação"
    )

    LOG.info(
        "PARTICIPAÇÃO CONCLUÍDA | UF=%s | ref=%s | anos=%s–%s | linhas_painel=%s "
        "| tempo=%.3fs",
        codigo_uf, ref, int(serie["ano"].min()), int(serie["ano"].max()),
        len(dados), time.perf_counter() - inicio,
    )
    return serie
