"""Preparação, harmonização e agregações de dados da Página 2.

Responsabilidade: validar os produtos de Consumo, harmonizar variáveis e escalas
históricas e calcular agregações utilizadas pelos quatro módulos.
"""
# update: 15/12/2026 - 17:46
from __future__ import annotations

import ctypes
import gc
import logging
import unicodedata
from functools import lru_cache
from threading import RLock

import numpy as np
import pandas as pd

from dash_utils.cores import CORES_SEXO
from dash_utils.config_dash import (
    MAPA_FAIXA_5, ORDEM_FAIXAS, DISCIPLINAS, DEPENDENCIAS,
    ROTULOS_DEPENDENCIA, ROTULOS_FAIXA_CURTOS,
)
from dash_utils.features_names import read_selected_tables
from dash_utils.perf import etapa, registrar_evento

LOG = logging.getLogger("enem.pagina02")

try:
    _LIBC_GLIBC = ctypes.CDLL("libc.so.6")
    _MALLOC_TRIM = _LIBC_GLIBC.malloc_trim
    _MALLOC_TRIM.argtypes = [ctypes.c_size_t]
    _MALLOC_TRIM.restype = ctypes.c_int
except (OSError, AttributeError):
    _MALLOC_TRIM = None


def _solicitar_liberacao_heap_glibc() -> int | None:
    """Solicita à glibc a devolução de páginas livres ao sistema operacional."""
    if _MALLOC_TRIM is None:
        return None
    try:
        return int(_MALLOC_TRIM(0))
    except Exception:
        LOG.exception("P2 | falha ao executar malloc_trim(0)")
        return None


def _coletar_e_reduzir_heap(contexto: str) -> None:
    """Coleta objetos sem referência e tenta devolver heap livre à glibc."""
    coletados = gc.collect()
    trim = _solicitar_liberacao_heap_glibc()
    LOG.info(
        "P2 | liberação de memória | contexto=%s | gc_coletados=%s | glibc_malloc_trim=%s",
        contexto, coletados, "indisponível" if trim is None else trim,
    )

ROTULOS_DISCIPLINA = {codigo: nome for nome, codigo in DISCIPLINAS.items()}
ROTULOS_DISCIPLINA_CURTOS = {
    codigo: nome.replace(" (1998–2008)", "")
    for codigo, nome in ROTULOS_DISCIPLINA.items()
}
SEXO_MAPA = {
    "FEMININO": ("Feminino", CORES_SEXO["Feminino"]),
    "MASCULINO": ("Masculino", CORES_SEXO["Masculino"]),
}
FAIXA_PADRAO = "17–20 anos"
ANO_CORTE_ESCALA_ANTIGA = 2008
FATOR_NORMALIZACAO_ESCALA_ANTIGA = 10
DISCIPLINAS_ESCALA_ANTIGA = frozenset({"REDACAO", "OBJETIVA"})

def _normalizar_texto(valor: object) -> str:
    if valor is None or pd.isna(valor):
        return ""
    texto = unicodedata.normalize("NFKD", str(valor))
    return "".join(ch for ch in texto if not unicodedata.combining(ch)).upper().strip()


def _normalizar_coluna_categoria(serie: pd.Series) -> pd.Series:
    """Normaliza texto sem expandir colunas dictionary em arrays de strings."""
    if isinstance(serie.dtype, pd.CategoricalDtype):
        categorias = serie.cat.categories.map(lambda valor: str(valor).upper().strip())
        if categorias.is_unique:
            return serie.cat.rename_categories(categorias)

    return (
        serie.astype("string")
        .str.upper()
        .str.strip()
        .astype("category")
    )


def _preparar_dsp(dsp: pd.DataFrame) -> pd.DataFrame:
    """Prepara somente as colunas utilizadas pelos módulos 01, 02 e 03."""
    colunas_obrigatorias = {
        "ano", "sexo", "faixa_etaria", "disciplina",
        "n_participantes", "n_validos", "media", "std",
    }
    faltantes = colunas_obrigatorias - set(dsp.columns)
    if faltantes:
        raise ValueError(f"DSP sem colunas necessárias: {sorted(faltantes)}")

    # Não copiar município e referência territorial: a Página 02 não os utiliza.
    # A cópia fica restrita às oito colunas analíticas necessárias.
    colunas = [
        "ano", "sexo", "disciplina",
        "n_participantes", "n_validos", "media", "std",
    ]
    df = dsp.loc[:, colunas].copy()

    df["ano"] = pd.to_numeric(df["ano"], errors="coerce")
    df["sexo"] = _normalizar_coluna_categoria(df["sexo"])
    df["disciplina"] = _normalizar_coluna_categoria(df["disciplina"])
    df["faixa"] = pd.to_numeric(dsp["faixa_etaria"], errors="coerce").map(MAPA_FAIXA_5)
    df["faixa"] = df["faixa"].astype("category")

    for coluna in ("n_participantes", "n_validos", "media", "std"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce")

    mascara_escala_antiga = (
        df["disciplina"].isin(DISCIPLINAS_ESCALA_ANTIGA)
        & df["ano"].between(1998, ANO_CORTE_ESCALA_ANTIGA, inclusive="both")
    )
    # Normaliza média e desvio-padrão antes das agregações dos módulos 02 e 03.
    df.loc[mascara_escala_antiga, "media"] *= FATOR_NORMALIZACAO_ESCALA_ANTIGA
    df.loc[mascara_escala_antiga, "std"] *= FATOR_NORMALIZACAO_ESCALA_ANTIGA

    df = df.dropna(subset=["ano", "sexo", "faixa", "disciplina"])
    return df.reset_index(drop=True)


def _mapear_dependencia(valor: object) -> str | None:
    texto = _normalizar_texto(valor)
    # Usa as categorias originais; não tenta inferir a rede a partir de outros campos.
    codigos = {"1": "FEDERAL", "2": "ESTADUAL", "3": "MUNICIPAL", "4": "PRIVADA"}
    if texto in codigos:
        return codigos[texto]
    for categoria in DEPENDENCIAS:
        if categoria in texto:
            return categoria
    if "PARTICULAR" in texto:
        return "PRIVADA"
    return None


def _preparar_grupo(grupo: pd.DataFrame) -> pd.DataFrame:
    """Filtra escolas antes de copiar e retém apenas campos do módulo 04."""
    obrigatorias = {"ano", "tipo_grupo", "grupo", "disciplina", "media", "n_validos", "std"}
    faltantes = obrigatorias - set(grupo.columns)
    if faltantes:
        raise ValueError(f"Grupo sem colunas necessárias: {sorted(faltantes)}")

    # A filtragem é feita na fonte bruta; evita copiar as 205 mil linhas e
    # descartar a maior parte delas somente depois da preparação.
    tipo_grupo = _normalizar_coluna_categoria(grupo["tipo_grupo"])
    n_validos_bruto = pd.to_numeric(grupo["n_validos"], errors="coerce")
    mascara_escolas = tipo_grupo.eq("ESCOLA") & n_validos_bruto.gt(0)
    del tipo_grupo, n_validos_bruto

    if not mascara_escolas.any():
        return pd.DataFrame(
            columns=["ano", "disciplina", "media", "n_validos", "std", "dependencia"]
        )

    colunas = ["ano", "grupo", "disciplina", "media", "n_validos", "std"]
    df = grupo.loc[mascara_escolas, colunas].copy()
    del mascara_escolas

    df["dependencia"] = df["grupo"].map(_mapear_dependencia)
    df = df.loc[df["dependencia"].isin(DEPENDENCIAS)].copy()
    if df.empty:
        return pd.DataFrame(
            columns=["ano", "disciplina", "media", "n_validos", "std", "dependencia"]
        )

    # As colunas originais grupo/tipo_grupo não são usadas após o mapeamento.
    df.drop(columns="grupo", inplace=True)
    df["ano"] = pd.to_numeric(df["ano"], errors="coerce")
    df["disciplina"] = _normalizar_coluna_categoria(df["disciplina"])
    for coluna in ("media", "n_validos", "std"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce")

    mascara_escala_antiga = (
        df["disciplina"].isin(DISCIPLINAS_ESCALA_ANTIGA)
        & df["ano"].between(1998, ANO_CORTE_ESCALA_ANTIGA, inclusive="both")
    )
    df.loc[mascara_escala_antiga, "media"] *= FATOR_NORMALIZACAO_ESCALA_ANTIGA
    df.loc[mascara_escala_antiga, "std"] *= FATOR_NORMALIZACAO_ESCALA_ANTIGA

    df = df.dropna(subset=["ano", "disciplina", "media"])
    return df.loc[:, ["ano", "disciplina", "media", "n_validos", "std", "dependencia"]].reset_index(drop=True)


def _agregar_media_ponderada(
    df: pd.DataFrame,
    chaves: list[str],
) -> pd.DataFrame:
    """Agrega médias municipais por n_validos e estima IC95% da média.

    A variância combina a dispersão intramunicipal (std) e a variabilidade
    entre médias municipais. O termo entre grupos é calculado pela identidade
    sum(n * média²) - sum(n * média)² / sum(n), evitando merges sobre a base.
    O IC é omitido quando std não está completo.
    """
    if df.empty:
        return pd.DataFrame()

    colunas_base = chaves + ["media", "n_validos", "std"]
    base = df.loc[:, colunas_base].dropna(
        subset=chaves + ["media", "n_validos"]
    ).copy()
    base = base.loc[base["n_validos"].gt(0)]
    if base.empty:
        return pd.DataFrame()

    base["soma_ponderada"] = base["media"] * base["n_validos"]
    base["soma_quadrados_ponderados"] = base["n_validos"] * base["media"].pow(2)
    base["ss_intra"] = np.where(
        base["n_validos"].gt(1) & base["std"].notna(),
        (base["n_validos"] - 1) * base["std"].pow(2),
        0.0,
    )
    base["std_disponivel"] = base["std"].notna() | base["n_validos"].le(1)

    agregado = (
        base.groupby(chaves, observed=True, as_index=False)
        .agg(
            soma_ponderada=("soma_ponderada", "sum"),
            soma_quadrados_ponderados=("soma_quadrados_ponderados", "sum"),
            n_validos=("n_validos", "sum"),
            ss_intra=("ss_intra", "sum"),
            std_completo=("std_disponivel", "all"),
        )
    )
    agregado["media"] = agregado["soma_ponderada"] / agregado["n_validos"]
    agregado["ss_entre"] = (
        agregado["soma_quadrados_ponderados"]
        - agregado["soma_ponderada"].pow(2) / agregado["n_validos"]
    ).clip(lower=0.0)
    agregado = agregado.drop(columns="soma_quadrados_ponderados")

    gl = agregado["n_validos"] - 1
    variancia = (agregado["ss_intra"] + agregado["ss_entre"]) / gl.where(gl > 0)
    erro = 1.96 * np.sqrt(variancia) / np.sqrt(agregado["n_validos"])
    erro = erro.where(agregado["std_completo"])
    agregado["erro_ic95"] = erro
    agregado["ic95_inferior"] = agregado["media"] - erro
    agregado["ic95_superior"] = agregado["media"] + erro
    return agregado


def _agregar_desempenho_sexo(dsp: pd.DataFrame, disciplina: str) -> pd.DataFrame:
    base = dsp.loc[
        dsp["disciplina"].eq(disciplina)
        & dsp["sexo"].isin(SEXO_MAPA)
    ]
    return _agregar_media_ponderada(base, ["ano", "sexo"])


def _subtitulo_desempenho_sexo(agregado: pd.DataFrame, disciplina: str) -> str:
    """Informa o período efetivamente disponível para a série por sexo."""
    rotulo = ROTULOS_DISCIPLINA_CURTOS.get(disciplina, disciplina)
    if agregado.empty or "ano" not in agregado.columns:
        return f"Evolução das médias feminina e masculina em {rotulo}; sem dados disponíveis."
    anos = pd.to_numeric(agregado["ano"], errors="coerce").dropna()
    if anos.empty:
        return f"Evolução das médias feminina e masculina em {rotulo}; sem dados disponíveis."
    return (
        f"Evolução das médias feminina e masculina em {rotulo} "
        f"({int(anos.min())}–{int(anos.max())})."
    )


def _agregar_desempenho_faixa(dsp: pd.DataFrame, disciplina: str) -> pd.DataFrame:
    """Agrega desempenho por sexo e faixa etária em todo o período disponível.

    Cada edição contribui com suas notas válidas. A média do período é ponderada
    por n_validos, após a normalização da escala histórica de Redação.
    """
    base = dsp.loc[
        dsp["disciplina"].eq(disciplina)
        & dsp["sexo"].isin(SEXO_MAPA)
    ]
    base_agregavel = base.dropna(
        subset=["sexo", "faixa", "media", "n_validos"]
    ).loc[lambda dados: dados["n_validos"].gt(0)]
    resultado = _agregar_media_ponderada(base_agregavel, ["sexo", "faixa"])
    if not resultado.empty:
        anos = pd.to_numeric(base_agregavel["ano"], errors="coerce").dropna()
        resultado["ano_inicial"] = int(anos.min())
        resultado["ano_final"] = int(anos.max())
        resultado["faixa"] = pd.Categorical(
            resultado["faixa"], categories=ORDEM_FAIXAS, ordered=True
        )
        ordem_sexo = {"FEMININO": 0, "MASCULINO": 1}
        resultado["_ordem_sexo"] = resultado["sexo"].map(ordem_sexo)
        resultado = resultado.sort_values(["faixa", "_ordem_sexo"]).drop(columns="_ordem_sexo")
    return resultado


def _subtitulo_desempenho_faixa(agregado: pd.DataFrame, disciplina: str) -> str:
    """Texto que deixa explícito que o módulo 03 resume todo o período."""
    rotulo = ROTULOS_DISCIPLINA_CURTOS.get(disciplina, disciplina)
    if agregado.empty:
        return f"Média de todo o período disponível — {rotulo}; sem dados suficientes para exibir a comparação."
    ano_inicial = int(agregado["ano_inicial"].min())
    ano_final = int(agregado["ano_final"].max())
    return (
        f"Médias ponderadas de todo o período disponível por sexo e faixa etária — "
        f"{rotulo} ({ano_inicial}–{ano_final})."
    )


def _agregar_desempenho_dependencia(grupo: pd.DataFrame, disciplina: str) -> pd.DataFrame:
    base = grupo.loc[grupo["disciplina"].eq(disciplina)]
    resultado = _agregar_media_ponderada(base, ["ano", "dependencia"])
    if not resultado.empty:
        resultado["dependencia"] = pd.Categorical(
            resultado["dependencia"], categories=DEPENDENCIAS, ordered=True
        )
        resultado = resultado.sort_values(["ano", "dependencia"])
    return resultado


def _comparacao_anual_dependencia(desempenho: pd.DataFrame) -> pd.DataFrame:
    """Calcula médias públicas/privadas e gap para cada ano disponível.

    A média pública combina Federal, Estadual e Municipal, ponderadas por
    n_validos. A média privada considera somente a categoria Privada.
    """
    colunas = [
        "ano", "media_publica", "media_privada", "gap",
        "soma_publica", "n_publica", "soma_privada", "n_privada",
    ]
    necessarias = {"ano", "dependencia", "media", "n_validos"}
    if desempenho.empty or not necessarias.issubset(desempenho.columns):
        return pd.DataFrame(columns=colunas)

    base = desempenho[list(necessarias)].copy()
    base["ano"] = pd.to_numeric(base["ano"], errors="coerce")
    base["media"] = pd.to_numeric(base["media"], errors="coerce")
    base["n_validos"] = pd.to_numeric(base["n_validos"], errors="coerce")
    base = base.dropna(subset=["ano", "dependencia", "media", "n_validos"])
    base = base.loc[base["n_validos"].gt(0)].copy()
    if base.empty:
        return pd.DataFrame(columns=colunas)

    base["soma_ponderada"] = base["media"] * base["n_validos"]
    publicos = base.loc[
        base["dependencia"].astype(str).isin(["FEDERAL", "ESTADUAL", "MUNICIPAL"])
    ]
    privados = base.loc[base["dependencia"].astype(str).eq("PRIVADA")]

    publicos_ano = (
        publicos.groupby("ano", as_index=False)
        .agg(soma_publica=("soma_ponderada", "sum"), n_publica=("n_validos", "sum"))
    )
    privados_ano = (
        privados.groupby("ano", as_index=False)
        .agg(soma_privada=("soma_ponderada", "sum"), n_privada=("n_validos", "sum"))
    )
    comparacao = publicos_ano.merge(privados_ano, on="ano", how="outer")
    comparacao["media_publica"] = comparacao["soma_publica"] / comparacao["n_publica"]
    comparacao["media_privada"] = comparacao["soma_privada"] / comparacao["n_privada"]
    comparacao["gap"] = comparacao["media_publica"] - comparacao["media_privada"]
    return comparacao[colunas].sort_values("ano").reset_index(drop=True)


def _resumo_dependencia(desempenho: pd.DataFrame) -> dict:
    """Calcula KPIs ponderados para todo o período comum público/privado.

    Para tornar a comparação temporal justa, entram somente os anos em que
    existem notas válidas tanto para a rede pública quanto para a privada.
    Dentro desse intervalo comum, as médias são ponderadas por n_validos.
    """
    vazio = {
        "media_publica": np.nan,
        "media_privada": np.nan,
        "gap": np.nan,
        "ano_inicial": None,
        "ano_final": None,
        "n_anos": 0,
    }
    comparacao = _comparacao_anual_dependencia(desempenho)
    if comparacao.empty:
        return vazio

    comum = comparacao.dropna(
        subset=["media_publica", "media_privada", "soma_publica", "n_publica", "soma_privada", "n_privada"]
    ).copy()
    comum = comum.loc[comum["n_publica"].gt(0) & comum["n_privada"].gt(0)]
    if comum.empty:
        return vazio

    n_publica = comum["n_publica"].sum()
    n_privada = comum["n_privada"].sum()
    media_publica = comum["soma_publica"].sum() / n_publica
    media_privada = comum["soma_privada"].sum() / n_privada
    return {
        "media_publica": float(media_publica),
        "media_privada": float(media_privada),
        "gap": float(media_publica - media_privada),
        "ano_inicial": int(comum["ano"].min()),
        "ano_final": int(comum["ano"].max()),
        "n_anos": int(comum["ano"].nunique()),
    }


# -----------------------------------------------------------------------------
# Leitura seletiva e preparação compartilhada da Página 2
# -----------------------------------------------------------------------------

_FONTES_LOCK = RLock()
_CHAVE_FONTES_ATUAL: tuple[str, str] | None = None


@lru_cache(maxsize=1)
def _carregar_fontes_cacheado(uf: str, referencia: str):
    """Lê/prepara GRUPO e DSP em sequência para reduzir o pico de memória."""
    LOG.info("PÁGINA 02 | leitura seletiva solicitada | UF=%s | referência=%s", uf, referencia)

    # Não manter GRUPO e DSP brutos simultaneamente. A preparação de cada base
    # termina, elimina a fonte bruta e tenta devolver o heap antes da próxima leitura.
    with etapa("P2 | leitura seletiva GRUPO", uf=uf, referencia=referencia):
        fontes_grupo = read_selected_tables(
            uf, P=referencia, bases=("grupo",), mapear_municipios=False,
        )
    grupo_bruto = fontes_grupo["grupo"]["data"]
    with etapa("P2 | preparar GRUPO uma vez", uf=uf, referencia=referencia):
        grupo_preparado = _preparar_grupo(grupo_bruto)
    del grupo_bruto, fontes_grupo
    with etapa("P2 | liberar fonte bruta GRUPO"):
        _coletar_e_reduzir_heap("após preparar GRUPO")

    with etapa("P2 | leitura seletiva DSP", uf=uf, referencia=referencia):
        fontes_dsp = read_selected_tables(
            uf, P=referencia, bases=("dsp",), mapear_municipios=False,
        )
    dsp_bruto = fontes_dsp["dsp"]["data"]
    with etapa("P2 | preparar DSP uma vez", uf=uf, referencia=referencia):
        dsp_preparado = _preparar_dsp(dsp_bruto)
    del dsp_bruto, fontes_dsp
    with etapa("P2 | liberar fonte bruta DSP"):
        _coletar_e_reduzir_heap("após preparar DSP")

    LOG.info(
        "PÁGINA 02 | fontes preparadas | grupo=%s (%s colunas) | dsp=%s (%s colunas) | ref=%s",
        len(grupo_preparado), len(grupo_preparado.columns),
        len(dsp_preparado), len(dsp_preparado.columns), referencia,
    )
    return grupo_preparado, dsp_preparado


def carregar_fontes(uf: str, referencia: str):
    """Retorna GRUPO/DSP já preparados, com cache de uma entrada.

    A chave normalizada faz com que qualquer mudança de UF/referência substitua
    a entrada anterior. Os DataFrames retornados devem ser tratados como somente
    leitura; as funções analíticas criam seus próprios recortes de trabalho.
    """
    codigo_uf = str(uf).strip().upper()
    ref = str(referencia).strip().upper()
    if len(codigo_uf) != 2 or not codigo_uf.isalpha():
        raise ValueError(f"UF inválida: {uf!r}")
    if ref not in ("ESC", "PROVA"):
        raise ValueError(f"Referência territorial inválida: {referencia!r}")

    global _CHAVE_FONTES_ATUAL
    global _CHAVE_AGREGACAO_ATUAL
    with _FONTES_LOCK:
        chave = (codigo_uf, ref)
        if _CHAVE_FONTES_ATUAL != chave:
            # Evictar antes da leitura, pois lru_cache(maxsize=1) só substitui
            # a entrada antiga depois que a nova função retorna.
            _carregar_fontes_cacheado.cache_clear()
            _desempenho_sexo_cache.cache_clear()
            _desempenho_faixa_cache.cache_clear()
            _desempenho_dependencia_cache.cache_clear()
            _CHAVE_AGREGACAO_ATUAL = None
            _coletar_e_reduzir_heap("troca de UF/referência")
            _CHAVE_FONTES_ATUAL = chave
        antes = _carregar_fontes_cacheado.cache_info()
        with etapa("P2 | consultar cache de fontes preparadas", uf=codigo_uf, referencia=ref):
            resultado = _carregar_fontes_cacheado(codigo_uf, ref)
        depois = _carregar_fontes_cacheado.cache_info()

    hits = depois.hits - antes.hits
    misses = depois.misses - antes.misses
    situacao = "MISS" if misses and not hits else "HIT" if hits and not misses else "INDETERMINADO"
    registrar_evento(
        "P2 | cache fontes grupo+dsp preparados",
        situacao=situacao,
        hits_delta=hits,
        misses_delta=misses,
        tamanho=depois.currsize,
        limite=depois.maxsize,
        uf=codigo_uf,
        referencia=ref,
    )
    return resultado


def anos_referencia(uf: str, referencia: str) -> list[int]:
    """Anos disponíveis para a composição, usando REDACAO como contagem única."""
    _, dsp = carregar_fontes(uf, referencia)
    # A disciplina já é normalizada/categórica em _preparar_dsp; não recriar
    # uma coluna string temporária com centenas de milhares de elementos.
    mascara = dsp["disciplina"].eq("REDACAO")
    if "n_participantes" in dsp.columns:
        mascara &= dsp["n_participantes"].notna()
    anos = dsp.loc[mascara, "ano"]
    return sorted(anos.dropna().astype(int).unique().tolist())


# Agregações históricas não dependem do ano selecionado. Um cache unitário por
# módulo evita refazer groupby/merge quando o usuário altera apenas o ano global.
@lru_cache(maxsize=1)
def _desempenho_sexo_cache(uf: str, referencia: str, disciplina: str) -> pd.DataFrame:
    _, dsp = carregar_fontes(uf, referencia)
    with etapa("P2 | agregar desempenho por sexo", disciplina=disciplina):
        return _agregar_desempenho_sexo(dsp, disciplina)


@lru_cache(maxsize=1)
def _desempenho_faixa_cache(uf: str, referencia: str, disciplina: str) -> pd.DataFrame:
    _, dsp = carregar_fontes(uf, referencia)
    with etapa("P2 | agregar desempenho por faixa", disciplina=disciplina):
        return _agregar_desempenho_faixa(dsp, disciplina)


@lru_cache(maxsize=1)
def _desempenho_dependencia_cache(uf: str, referencia: str, disciplina: str) -> pd.DataFrame:
    grupo, _ = carregar_fontes(uf, referencia)
    with etapa("P2 | agregar desempenho por dependência", disciplina=disciplina):
        return _agregar_desempenho_dependencia(grupo, disciplina)


_CHAVE_AGREGACAO_ATUAL: tuple[str, str, str] | None = None


def _preparar_chave_agregacao(chave: tuple[str, str, str]) -> None:
    """Mantém apenas as agregações da disciplina/UF/referência atuais.

    Os três módulos compartilham a mesma chave analítica. A limpeza é feita
    uma única vez quando essa chave muda, sem repetir cache_clear/gc.collect
    para cada callback que consulta um módulo diferente.
    """
    global _CHAVE_AGREGACAO_ATUAL
    if _CHAVE_AGREGACAO_ATUAL == chave:
        return

    caches = (
        _desempenho_sexo_cache,
        _desempenho_faixa_cache,
        _desempenho_dependencia_cache,
    )
    havia_agregacoes = any(cache.cache_info().currsize for cache in caches)
    for cache in caches:
        cache.cache_clear()

    _CHAVE_AGREGACAO_ATUAL = chave
    if havia_agregacoes:
        _coletar_e_reduzir_heap("troca de disciplina")


def obter_desempenho_sexo(uf: str, referencia: str, disciplina: str) -> pd.DataFrame:
    chave = (str(uf).strip().upper(), str(referencia).strip().upper(), str(disciplina).strip().upper())
    with _FONTES_LOCK:
        _preparar_chave_agregacao(chave)
        return _desempenho_sexo_cache(*chave)


def obter_desempenho_faixa(uf: str, referencia: str, disciplina: str) -> pd.DataFrame:
    chave = (str(uf).strip().upper(), str(referencia).strip().upper(), str(disciplina).strip().upper())
    with _FONTES_LOCK:
        _preparar_chave_agregacao(chave)
        return _desempenho_faixa_cache(*chave)


def obter_desempenho_dependencia(uf: str, referencia: str, disciplina: str) -> pd.DataFrame:
    chave = (str(uf).strip().upper(), str(referencia).strip().upper(), str(disciplina).strip().upper())
    with _FONTES_LOCK:
        _preparar_chave_agregacao(chave)
        return _desempenho_dependencia_cache(*chave)


def limpar_caches_pagina2() -> None:
    """Libera explicitamente fontes preparadas e agregações da Página 02."""
    global _CHAVE_FONTES_ATUAL
    global _CHAVE_AGREGACAO_ATUAL
    with _FONTES_LOCK:
        _carregar_fontes_cacheado.cache_clear()
        _desempenho_sexo_cache.cache_clear()
        _desempenho_faixa_cache.cache_clear()
        _desempenho_dependencia_cache.cache_clear()
        _CHAVE_FONTES_ATUAL = None
        _CHAVE_AGREGACAO_ATUAL = None
    gc.collect()
