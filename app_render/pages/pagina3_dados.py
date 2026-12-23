# update: 21/12/2026 - 20:15 (UTC-3)
"""Preparação dos dados analíticos da Página 03 — Desempenho e desigualdades."""
from __future__ import annotations

import gc
import json
import logging
from functools import lru_cache
from threading import RLock
from typing import Any

import numpy as np
import pandas as pd

from dash_utils import analises_pagina3 as analises

LOG = logging.getLogger(__name__)

DISCIPLINAS = {
    "CH": "Ciências Humanas",
    "CN": "Ciências da Natureza",
    "LC": "Linguagens",
    "MT": "Matemática",
    "REDACAO": "Redação",
}
ORDEM_DISCIPLINAS = ["CH", "CN", "LC", "MT", "REDACAO"]
ANO_INICIO_PRINCIPAL = 2009
ANO_R01_INICIAL = 2009
ANO_R01_FINAL = 2025
N_MINIMO_PARTICIPANTES = 100

# Projeções explícitas da Página 03. A leitura por operação evita trazer
# estatísticas e dimensões que o respectivo cálculo não consome.
COLUNAS_P3_INICIAIS = {
    "painel": (
        "ano", "CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL",
        "n_participantes",
    ),
    "dsp": (
        "ano", "CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL",
        "disciplina", "n_participantes", "n_validos", "media",
    ),
    "grupo": (
        "ano", "TIPO_REFERENCIA_TERRITORIAL", "tipo_grupo", "grupo",
        "disciplina", "media", "n_validos",
    ),
}

COLUNAS_PAINEL_E7 = (
    "ano", "CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL",
    "media_redacao", "n_validos_redacao",
    "media_cn", "n_validos_cn",
    "media_ch", "n_validos_ch",
    "media_lc", "n_validos_lc",
    "media_mt", "n_validos_mt",
)
COLUNAS_PAINEL_R01 = COLUNAS_PAINEL_E7 + ("n_participantes",)
COLUNAS_PAINEL_R02 = COLUNAS_PAINEL_E7 + (
    "n_escola_federal", "n_escola_estadual", "n_escola_municipal",
    "n_escola_privada",
)
COLUNAS_FAIXA_R04 = (
    "ano", "CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL",
    "TP_FAIXA_ETARIA", "n_participantes",
)
COLUNAS_GRUPO_R04 = (
    "ano", "CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL",
    "tipo_grupo", "grupo", "disciplina", "media", "n_validos", "std",
)
COLUNAS_GRUPO_R05 = (
    "ano", "CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL",
    "tipo_grupo", "grupo", "disciplina", "media", "n_validos",
)
FILTROS_P3_INICIAIS = {
    "grupo": (
        ("ano", ">=", ANO_INICIO_PRINCIPAL),
        ("tipo_grupo", "in", ["SEXO", "FAIXA_ETARIA", "ESCOLA"]),
        ("disciplina", "in", ORDEM_DISCIPLINAS),
    ),
}
FILTROS_GRUPO_R04 = (
    ("ano", ">=", ANO_INICIO_PRINCIPAL),
    ("tipo_grupo", "==", "FAIXA_ETARIA"),
    ("disciplina", "in", ORDEM_DISCIPLINAS),
)
FILTROS_GRUPO_R05 = (
    ("tipo_grupo", "==", "ESCOLA"),
    ("disciplina", "in", ORDEM_DISCIPLINAS),
)

# Um único lock serializa as cargas analíticas pesadas da Página 03.
LOCK_DADOS_PAGINA3 = RLock()


def _numero(serie: pd.Series) -> pd.Series:
    return pd.to_numeric(serie, errors="coerce")


def _codigo_municipio(valor: Any) -> str:
    if pd.isna(valor):
        return ""
    texto = str(valor).strip()
    if texto.endswith(".0"):
        texto = texto[:-2]
    return texto.zfill(7)


def _geojson_municipios(shape: Any) -> dict | None:
    """Prepara GeoJSON com chave estável de código IBGE para o Plotly."""
    if shape is None or getattr(shape, "empty", True):
        return None
    if not hasattr(shape, "__geo_interface__"):
        return None
    geojson = json.loads(
        json.dumps(
            shape.__geo_interface__,
            default=lambda obj: obj.item() if isinstance(obj, np.generic) else str(obj),
        )
    )
    for feature in geojson.get("features", []):
        props = feature.setdefault("properties", {})
        codigo = props.get("CD_MUN", props.get("codigo_municipio", feature.get("id")))
        feature["id"] = _codigo_municipio(codigo)
        props["codigo_municipio"] = feature["id"]
    return geojson


def _texto_normalizado_para_filtro(serie: pd.Series, *, maiusculas: bool = False) -> pd.Series:
    """Normaliza texto sem expandir categorias repetidas em strings por linha.

    Quando a coluna já é categórica e seus rótulos já estão normalizados,
    devolve a própria série. Para categorias não normalizadas, a conversão
    convencional é mantida para preservar a semântica do processamento.
    """
    if isinstance(serie.dtype, pd.CategoricalDtype):
        categorias = pd.Series(serie.cat.categories, dtype="string")
        normalizadas = categorias.str.strip()
        if maiusculas:
            normalizadas = normalizadas.str.upper()
        valores_normalizados = normalizadas.to_numpy(dtype=object)
        valores_originais = serie.cat.categories.to_numpy(dtype=object)
        if np.array_equal(valores_normalizados, valores_originais):
            return serie

    texto = serie.astype("string")
    texto = texto.str.strip()
    if maiusculas:
        texto = texto.str.upper()
    return texto


def _preparar_medias_categorias_grupos(grupo: pd.DataFrame, referencia: str) -> pd.DataFrame:
    """Média estadual ponderada por categoria, ano e disciplina.

    Preserva os filtros e a agregação anteriores. Reduz alocações ao evitar
    materializar seis colunas brutas e sobrescrevê-las depois, aproveitando
    colunas categóricas já normalizadas e liberando séries temporárias antes
    da normalização final e do groupby.
    """
    from dash_utils.perf import etapa

    colunas_necessarias = [
        "ano", "tipo_grupo", "grupo", "disciplina", "media", "n_validos",
    ]
    if "TIPO_REFERENCIA_TERRITORIAL" in grupo.columns:
        colunas_necessarias.append("TIPO_REFERENCIA_TERRITORIAL")
    faltantes = set(colunas_necessarias) - set(grupo.columns)
    if faltantes:
        LOG.warning(
            "Q6 | não foi possível preparar médias por categoria; faltam %s",
            sorted(faltantes),
        )
        return pd.DataFrame(
            columns=["ano", "disciplina", "dimensao", "grupo", "media", "n_validos"]
        )

    # A máscara é construída sobre a fonte original. As colunas de texto
    # categóricas canônicas não são expandidas para uma string por registro.
    with etapa("P3 | GRUPO construir máscara"):
        ano = _numero(grupo["ano"])
        media = _numero(grupo["media"])
        n_validos = _numero(grupo["n_validos"])
        tipo_grupo = _texto_normalizado_para_filtro(
            grupo["tipo_grupo"], maiusculas=True
        )
        disciplina = _texto_normalizado_para_filtro(
            grupo["disciplina"], maiusculas=True
        )

        mascara = (
            ano.ge(ANO_INICIO_PRINCIPAL)
            & tipo_grupo.isin(["SEXO", "FAIXA_ETARIA", "ESCOLA"])
            & disciplina.isin(ORDEM_DISCIPLINAS)
            & n_validos.gt(0)
            & media.notna()
            & grupo["grupo"].notna()
        )

        referencia_linha = None
        if "TIPO_REFERENCIA_TERRITORIAL" in grupo.columns:
            referencia_linha = _texto_normalizado_para_filtro(
                grupo["TIPO_REFERENCIA_TERRITORIAL"], maiusculas=True
            )
            mascara &= referencia_linha.eq(referencia.upper())

        possui_registros = bool(mascara.any())

    if not possui_registros:
        del ano, media, n_validos, tipo_grupo, disciplina, referencia_linha, mascara
        return pd.DataFrame(
            columns=["ano", "disciplina", "dimensao", "grupo", "media", "n_validos"]
        )

    # Materializa diretamente as seis colunas já convertidas e apenas nas
    # linhas selecionadas. O uso de to_numpy preserva os dtypes de saída
    # (object para texto) da implementação anterior.
    with etapa("P3 | GRUPO materializar recorte"):
        d = pd.DataFrame(
            {
                "ano": ano.loc[mascara].to_numpy(),
                "tipo_grupo": tipo_grupo.loc[mascara].to_numpy(),
                "grupo": grupo.loc[mascara, "grupo"].to_numpy(),
                "disciplina": disciplina.loc[mascara].to_numpy(),
                "media": media.loc[mascara].to_numpy(),
                "n_validos": n_validos.loc[mascara].to_numpy(),
            },
            copy=False,
        )

    # Não manter referências às séries completas durante a normalização e a
    # agregação; o recorte d contém tudo que as próximas etapas consomem.
    del ano, media, n_validos, tipo_grupo, disciplina, referencia_linha, mascara

    with etapa("P3 | GRUPO normalizar categorias"):
        d["grupo"] = (
            d["grupo"].astype("string").str.strip().to_numpy()
        )
        mascara_faixa = d["tipo_grupo"].eq("FAIXA_ETARIA")
        if mascara_faixa.any():
            d.loc[mascara_faixa, "grupo"] = analises._normalizar_faixa_etaria_eixo6(
                d.loc[mascara_faixa, "grupo"]
            ).astype("string")

    with etapa("P3 | GRUPO agregar médias"):
        d["_soma"] = d["media"] * d["n_validos"]
        resumo = d.groupby(
            ["ano", "disciplina", "tipo_grupo", "grupo"],
            as_index=False,
            observed=True,
        ).agg(
            soma_ponderada=("_soma", "sum"),
            n_validos=("n_validos", "sum"),
        )

    # O DataFrame filtrado é maior que o produto agregado; descartá-lo antes
    # das operações finais reduz a memória retida durante sort/reset_index.
    del d, mascara_faixa

    with etapa("P3 | GRUPO finalizar médias"):
        resumo["media"] = resumo["soma_ponderada"] / resumo["n_validos"].where(
            resumo["n_validos"].gt(0)
        )
        rotulos = {
            "SEXO": "Sexo",
            "FAIXA_ETARIA": "Faixa etária",
            "ESCOLA": "Dependência administrativa",
        }
        resumo["dimensao"] = resumo["tipo_grupo"].map(rotulos)
        resultado = resumo.dropna(subset=["media"]).sort_values(
            ["disciplina", "dimensao", "ano", "grupo"]
        ).reset_index(drop=True)

    del resumo
    return resultado


def _normalizar_escala_historica(desempenho: pd.DataFrame) -> pd.DataFrame:
    """Harmoniza automaticamente a escala pré-2009 quando ainda estiver em 0–100.

    Se a etapa anterior já tiver multiplicado as notas por 10, os valores antigos
    estarão na mesma ordem de grandeza do período posterior e não serão alterados.
    """
    d = desempenho.copy(deep=False) if pd.options.mode.copy_on_write else desempenho.copy(deep=True)
    if d.empty or not {"ano", "disciplina", "media_ponderada"}.issubset(d.columns):
        return d
    d["ano"] = _numero(d["ano"])
    d["media_ponderada"] = _numero(d["media_ponderada"])
    for disciplina in ORDEM_DISCIPLINAS:
        antigo = d.loc[
            d["disciplina"].eq(disciplina) & d["ano"].lt(2009), "media_ponderada"
        ].dropna()
        novo = d.loc[
            d["disciplina"].eq(disciplina) & d["ano"].ge(2009), "media_ponderada"
        ].dropna()
        if antigo.empty or novo.empty:
            continue
        mediana_antiga = float(antigo.median())
        mediana_nova = float(novo.median())
        if 0 < mediana_antiga <= 100 and mediana_nova > 100:
            mascara = d["disciplina"].eq(disciplina) & d["ano"].lt(2009)
            d.loc[mascara, "media_ponderada"] = d.loc[mascara, "media_ponderada"] * 10
            LOG.info(
                "PÁGINA 03 | escala histórica harmonizada | disciplina=%s | fator=10",
                disciplina,
            )
    return d


def _preparar_serie_evolucao(desempenho: pd.DataFrame) -> pd.DataFrame:
    base = desempenho.loc[
        desempenho["elegivel_analise_principal"]
        & desempenho["disciplina"].isin(ORDEM_DISCIPLINAS)
    ]
    if pd.options.mode.copy_on_write:
        base = base.copy(deep=False)
    else:
        base = base.copy(deep=True)
    if base.empty:
        return pd.DataFrame()
    base["_soma"] = base["media_ponderada"] * base["n_validos"]
    resumo = base.groupby(["ano", "disciplina"], as_index=False, observed=True).agg(
        soma_ponderada=("_soma", "sum"),
        n_validos=("n_validos", "sum"),
        mediana_municipal=("media_ponderada", "median"),
        n_municipios=("CO_MUNICIPIO_TERRITORIO", "nunique"),
    )
    resumo["media_ponderada_estadual"] = (
        resumo["soma_ponderada"] / resumo["n_validos"].where(resumo["n_validos"].gt(0))
    )
    return resumo.sort_values(["disciplina", "ano"]).reset_index(drop=True)


def preparar_desempenho_pagina3(
    painel: pd.DataFrame,
    dsp: pd.DataFrame,
    referencia: str = "ESC",
    *,
    referencia_ja_filtrada: bool = False,
    incluir_colunas_auxiliares: bool = True,
) -> pd.DataFrame:
    """Consolida DSP e painel no produto municipal compacto da Página 3.

    Esta etapa reproduz a preparação original do Eixo 5 e permite liberar as
    duas tabelas brutas antes de iniciar a leitura de grupo.
    """
    desempenho = analises.preparar_desempenho_territorial_dsp(
        dsp,
        referencia=referencia,
        n_minimo_participantes=N_MINIMO_PARTICIPANTES,
        anos_inicio_comparavel=2002,
        painel=painel,
        referencia_ja_filtrada=referencia_ja_filtrada,
        incluir_colunas_auxiliares=incluir_colunas_auxiliares,
    )
    return desempenho.loc[
        desempenho["disciplina"].isin(ORDEM_DISCIPLINAS)
    ].copy()


def preparar_produtos_grupos_pagina3(
    grupo: pd.DataFrame,
    referencia: str = "ESC",
) -> pd.DataFrame:
    """Gera o único produto da base grupo retido na preparação inicial da P3."""
    return _preparar_medias_categorias_grupos(grupo, referencia)


def preparar_dados_pagina3(
    painel: pd.DataFrame | None = None,
    faixa: pd.DataFrame | None = None,
    grupo: pd.DataFrame | None = None,
    dsp: pd.DataFrame | None = None,
    shape: Any = None,
    referencia: str = "ESC",
    geojson: dict | None = None,
    *,
    desempenho_preparado: pd.DataFrame | None = None,
    medias_grupos_preparadas: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Prepara os produtos da P3 a partir das fontes brutas ou reduzidas.

    A forma com fontes brutas mantém compatibilidade com chamadas anteriores.
    O carregador principal usa desempenho_preparado e medias_grupos_preparadas,
    permitindo descartar painel, DSP e grupo logo após suas agregações.
    """
    LOG.info("PÁGINA 03 | preparando produtos analíticos | ref=%s", referencia)

    if desempenho_preparado is None:
        if painel is None or dsp is None:
            raise ValueError(
                "Informe painel e dsp brutos ou forneça desempenho_preparado."
            )
        desempenho = preparar_desempenho_pagina3(painel, dsp, referencia)
    else:
        desempenho = desempenho_preparado
    desempenho = _normalizar_escala_historica(desempenho)
    serie = _preparar_serie_evolucao(desempenho)
    desigualdade = analises.calcular_indicadores_desigualdade_territorial(
        desempenho, usar_elegiveis=True
    )
    desigualdade = desigualdade.loc[
        desigualdade["ano"].ge(ANO_INICIO_PRINCIPAL)
        & desigualdade["disciplina"].isin(ORDEM_DISCIPLINAS)
    ].copy()
    relacao_participacao = analises.calcular_relacao_participacao_desempenho(desempenho)
    relacao_participacao = relacao_participacao.loc[
        relacao_participacao["ano"].ge(ANO_INICIO_PRINCIPAL)
        & relacao_participacao["disciplina"].isin(ORDEM_DISCIPLINAS)
    ].copy()

    LOG.info("PÁGINA 03 | preparando médias por categoria")
    if medias_grupos_preparadas is not None:
        medias_grupos = medias_grupos_preparadas
    else:
        if grupo is None:
            raise ValueError(
                "Informe grupo bruto ou forneça medias_grupos_preparadas."
            )
        medias_grupos = preparar_produtos_grupos_pagina3(grupo, referencia)

    # As relações R01/R02/R04/R05 são calculadas sob demanda somente quando
    # o usuário seleciona uma delas no Módulo 4. A relação Q5_N usa produtos
    # já preparados acima e não exige leitura analítica adicional.
    relacoes: dict[str, Any] = {}
    geojson = geojson if geojson is not None else _geojson_municipios(shape)

    # O filtro global de ano continua servindo aos Módulos 2–4 (recorte 2009+).
    # O Módulo 1 usa, independentemente dele, toda a série histórica disponível.
    anos_base_filtro = desempenho.loc[
        desempenho["ano"].ge(ANO_INICIO_PRINCIPAL), "ano"
    ].dropna() if not desempenho.empty else pd.Series(dtype=float)
    anos = sorted(anos_base_filtro.astype(int).unique().tolist())
    disciplinas_disponiveis = [
        d for d in ORDEM_DISCIPLINAS
        if not serie.empty and serie["disciplina"].eq(d).any()
    ]
    municipios = (
        desempenho[["CO_MUNICIPIO_TERRITORIO", "NO_MUNICIPIO_TERRITORIO"]]
        .dropna().drop_duplicates().sort_values("NO_MUNICIPIO_TERRITORIO")
        if not desempenho.empty else pd.DataFrame(columns=["CO_MUNICIPIO_TERRITORIO", "NO_MUNICIPIO_TERRITORIO"])
    )
    municipios_opcoes = [
        {"label": str(row.NO_MUNICIPIO_TERRITORIO).title(), "value": str(row.CO_MUNICIPIO_TERRITORIO)}
        for row in municipios.itertuples(index=False)
    ]

    LOG.info(
        "PÁGINA 03 | pronto | desempenho=%s | desigualdade=%s | geojson=%s | anos=%s",
        len(desempenho), len(desigualdade), bool(geojson), len(anos),
    )
    return {
        "desempenho": desempenho,
        "serie": serie,
        "desigualdade": desigualdade,
        "relacao_participacao": relacao_participacao,
        "medias_grupos": medias_grupos,
        "relacoes": relacoes,
        "geojson": geojson,
        "anos": anos,
        "disciplinas": disciplinas_disponiveis,
        "municipios_opcoes": municipios_opcoes,
        "referencia": referencia,
    }


# -----------------------------------------------------------------------------
# R04 — diversidade etária × dispersão intramunicipal das notas.
# -----------------------------------------------------------------------------
def _calcular_shannon_etario(faixa: pd.DataFrame, referencia: str) -> pd.DataFrame:
    """Calcula Shannon normalizado a partir das contagens municipais por idade.

    A normalização usa ln(K), em que K é o número de categorias etárias
    disponíveis na base filtrada para a UF/referência. Assim, o denominador é
    comum entre municípios e anos, permitindo comparação temporal/territorial.
    """
    obrigatorias = {
        "ano", "CO_MUNICIPIO_TERRITORIO", "TP_FAIXA_ETARIA", "n_participantes"
    }
    faltantes = obrigatorias - set(faixa.columns)
    if faltantes:
        LOG.warning("R04 | contagens etárias sem colunas: %s", sorted(faltantes))
        return pd.DataFrame()

    d = faixa[[
        "ano", "CO_MUNICIPIO_TERRITORIO", "TP_FAIXA_ETARIA", "n_participantes"
    ]].copy(deep=False)
    if "TIPO_REFERENCIA_TERRITORIAL" in faixa.columns:
        ref = faixa["TIPO_REFERENCIA_TERRITORIAL"].astype("string").str.upper().str.strip()
        d = d.loc[ref.eq(referencia.upper())].copy()

    d["ano"] = pd.to_numeric(d["ano"], errors="coerce")
    d["n_participantes"] = pd.to_numeric(d["n_participantes"], errors="coerce")
    d["CO_MUNICIPIO_TERRITORIO"] = (
        d["CO_MUNICIPIO_TERRITORIO"].astype("string").str.replace(r"\.0$", "", regex=True).str.zfill(7)
    )
    # TP_FAIXA_ETARIA normalmente é codificada numericamente. A conversão
    # evita tratar 1 e 1.0 como categorias distintas.
    codigo = pd.to_numeric(d["TP_FAIXA_ETARIA"], errors="coerce")
    if codigo.notna().all():
        d["_categoria_etaria"] = codigo.map(lambda v: str(int(v)) if float(v).is_integer() else str(v))
    else:
        d["_categoria_etaria"] = d["TP_FAIXA_ETARIA"].astype("string").str.strip()

    d = d.loc[
        d["ano"].notna()
        & d["CO_MUNICIPIO_TERRITORIO"].notna()
        & d["_categoria_etaria"].notna()
        & d["n_participantes"].gt(0)
    ].copy()
    if d.empty:
        return pd.DataFrame()

    d["ano"] = d["ano"].astype("int16")
    chaves_categoria = ["ano", "CO_MUNICIPIO_TERRITORIO", "_categoria_etaria"]
    contagens = d.groupby(chaves_categoria, as_index=False, observed=True)[
        "n_participantes"
    ].sum()
    n_categorias_possiveis = int(contagens["_categoria_etaria"].nunique())
    if n_categorias_possiveis < 1:
        return pd.DataFrame()

    chaves_municipio = ["ano", "CO_MUNICIPIO_TERRITORIO"]
    contagens["n_total_idade"] = contagens.groupby(chaves_municipio, observed=True)[
        "n_participantes"
    ].transform("sum")
    contagens["p"] = contagens["n_participantes"] / contagens["n_total_idade"]
    contagens["termo_shannon"] = -contagens["p"] * np.log(contagens["p"])
    diversidade = contagens.groupby(chaves_municipio, as_index=False, observed=True).agg(
        shannon_bruto=("termo_shannon", "sum"),
        n_participantes=("n_total_idade", "first"),
        n_faixas_etarias=("_categoria_etaria", "nunique"),
    )
    denominador = float(np.log(n_categorias_possiveis)) if n_categorias_possiveis > 1 else np.nan
    if np.isfinite(denominador) and denominador > 0:
        diversidade["shannon_normalizado"] = (
            diversidade["shannon_bruto"] / denominador
        ).clip(0.0, 1.0)
    else:
        diversidade["shannon_normalizado"] = 0.0
    return diversidade.drop(columns="shannon_bruto")


def _combinar_estatisticas_amostrais(grupo: pd.DataFrame) -> tuple[float, float, float, bool]:
    """Combina n, média e DP amostral de estratos mutuamente exclusivos.

    Usa a decomposição da soma de quadrados total:
      SS_total = Σ[(n_i - 1) s_i²] + Σ[n_i (m_i - m)²].
    Não tenta reconstruir quartis/IQR a partir de estatísticas agregadas.
    """
    n = pd.to_numeric(grupo["n_validos"], errors="coerce").to_numpy(dtype=float)
    medias = pd.to_numeric(grupo["media"], errors="coerce").to_numpy(dtype=float)
    desvios = pd.to_numeric(grupo["std"], errors="coerce").to_numpy(dtype=float)
    validos = np.isfinite(n) & np.isfinite(medias) & (n > 0)
    if not validos.all():
        return float(np.nansum(n[validos])), np.nan, np.nan, False

    # Quando n_i=1, a contribuição intragrupo é exatamente zero mesmo que
    # o Parquet registre std como nulo. Para n_i>1, DP ausente invalida o par.
    dp_invalido = (n > 1) & (~np.isfinite(desvios) | (desvios < 0))
    if dp_invalido.any():
        total = float(n.sum())
        media_total = float(np.sum(n * medias) / total) if total > 0 else np.nan
        return total, media_total, np.nan, False

    n_total = float(n.sum())
    if n_total <= 1:
        return n_total, float(np.sum(n * medias) / n_total), np.nan, False

    media_total = float(np.sum(n * medias) / n_total)
    ss_intra = np.sum(np.where(n > 1, (n - 1) * np.nan_to_num(desvios, nan=0.0) ** 2, 0.0))
    ss_entre = np.sum(n * (medias - media_total) ** 2)
    variancia = (ss_intra + ss_entre) / (n_total - 1.0)
    dp_total = float(np.sqrt(max(variancia, 0.0)))
    return n_total, media_total, dp_total, True


def _combinar_estratos_vetorizado(
    dados: pd.DataFrame,
    chaves: list[str],
    coluna_n: str,
    coluna_media: str,
    coluna_std: str,
) -> pd.DataFrame:
    """Combina n, média e DP amostral sem transformações por linha.

    Como a R04 começa em 2009, as notas estão na escala de 0 a 1000. O
    centramento em 500 reduz o cancelamento numérico na soma de quadrados
    entre estratos. A agregação direta evita criar colunas transformadas do
    tamanho integral da tabela para obter a média de cada grupo.
    """
    centro = 500.0

    # Mantém no DataFrame temporário somente as chaves de agrupamento.
    d = dados.loc[:, chaves].copy(deep=False)
    n = pd.to_numeric(dados[coluna_n], errors="coerce").to_numpy(
        dtype="float64", na_value=np.nan
    )
    medias = pd.to_numeric(dados[coluna_media], errors="coerce").to_numpy(
        dtype="float64", na_value=np.nan
    )
    desvios = pd.to_numeric(dados[coluna_std], errors="coerce").to_numpy(
        dtype="float64", na_value=np.nan
    )

    base_valida = np.isfinite(n) & (n > 0) & np.isfinite(medias)
    dp_valido = base_valida & (
        (n <= 1) | (np.isfinite(desvios) & (desvios >= 0))
    )
    n_seguro = np.where(base_valida, n, 0.0)

    # Σ[n(m-centro)] e Σ[n(m-centro)²] permitem recuperar a soma
    # de quadrados entre estratos sem materializar a média em cada linha.
    deslocamento = np.zeros(len(dados), dtype="float64")
    deslocamento[base_valida] = medias[base_valida] - centro
    soma_nm_centrada = n_seguro * deslocamento
    soma_m2_centrada = n_seguro * np.square(deslocamento)

    ss_intra = np.zeros(len(dados), dtype="float64")
    possui_dp_interno = dp_valido & (n > 1)
    ss_intra[possui_dp_interno] = (
        (n[possui_dp_interno] - 1.0)
        * np.square(desvios[possui_dp_interno])
    )

    d["_n_seguro"] = n_seguro
    d["_nm_centrado"] = soma_nm_centrada
    d["_m2_centrado"] = soma_m2_centrada
    d["_ss_intra"] = ss_intra
    d["_base_valida"] = base_valida
    d["_dp_valido"] = dp_valido

    resumo = d.groupby(
        chaves, as_index=False, sort=False, observed=True
    ).agg(
        n_validos=("_n_seguro", "sum"),
        soma_nm=("_nm_centrado", "sum"),
        soma_m2=("_m2_centrado", "sum"),
        ss_intra=("_ss_intra", "sum"),
        base_valida=("_base_valida", "all"),
        dp_valido=("_dp_valido", "all"),
    )

    # As matrizes do tamanho da fonte deixam de ser necessárias antes da
    # finalização do pequeno DataFrame agregado.
    del d, n, medias, desvios, base_valida, dp_valido, n_seguro
    del deslocamento, soma_nm_centrada, soma_m2_centrada
    del ss_intra, possui_dp_interno

    total = resumo["n_validos"].to_numpy(dtype="float64")
    soma_nm = resumo["soma_nm"].to_numpy(dtype="float64")
    soma_m2 = resumo["soma_m2"].to_numpy(dtype="float64")
    ss_intra_total = resumo["ss_intra"].to_numpy(dtype="float64")
    denominador = total - 1.0

    media_total = np.divide(
        soma_nm,
        total,
        out=np.full(len(resumo), np.nan, dtype="float64"),
        where=total > 0,
    ) + centro
    ss_entre = soma_m2 - np.divide(
        np.square(soma_nm),
        total,
        out=np.zeros(len(resumo), dtype="float64"),
        where=total > 0,
    )
    ss_entre = np.maximum(ss_entre, 0.0)

    variancia = np.divide(
        ss_intra_total + ss_entre,
        denominador,
        out=np.full(len(resumo), np.nan, dtype="float64"),
        where=denominador > 0,
    )
    dp_total = np.sqrt(np.maximum(variancia, 0.0))

    base_ok = resumo["base_valida"].to_numpy(dtype=bool)
    dp_ok = (
        resumo["dp_valido"].to_numpy(dtype=bool)
        & (denominador > 0)
    )
    resumo["media"] = np.where(base_ok, media_total, np.nan)
    resumo["std"] = np.where(base_ok & dp_ok, dp_total, np.nan)

    return resumo[chaves + ["n_validos", "media", "std"]]


def _calcular_dp_municipal_por_faixa(grupo: pd.DataFrame, referencia: str) -> pd.DataFrame:
    """Reconstrói o DP municipal por faixa etária após filtrar os registros úteis.

    Mantém categorias e códigos municipais nos tipos originais durante as
    agregações. A conversão textual das chaves é feita somente no resultado
    agregado, evitando expandir colunas categóricas em dezenas de milhares de
    strings temporárias.
    """
    obrigatorias = {
        "ano", "CO_MUNICIPIO_TERRITORIO", "tipo_grupo", "grupo",
        "disciplina", "media", "n_validos", "std",
    }
    faltantes = obrigatorias - set(grupo.columns)
    if faltantes:
        LOG.warning("R04 | estatísticas por faixa etária sem colunas: %s", sorted(faltantes))
        return pd.DataFrame()

    # Normaliza categorias sem expandir colunas dictionary-encoded por registro.
    ano = pd.to_numeric(grupo["ano"], errors="coerce")
    mascara = ano.ge(ANO_INICIO_PRINCIPAL)
    del ano

    tipo_grupo = _texto_normalizado_para_filtro(
        grupo["tipo_grupo"], maiusculas=True
    )
    mascara &= tipo_grupo.eq("FAIXA_ETARIA")
    del tipo_grupo

    disciplina = _texto_normalizado_para_filtro(
        grupo["disciplina"], maiusculas=True
    )
    mascara &= disciplina.isin(ORDEM_DISCIPLINAS)

    categoria = _texto_normalizado_para_filtro(grupo["grupo"])
    mascara &= categoria.notna()
    mascara &= grupo["CO_MUNICIPIO_TERRITORIO"].notna()

    n_validos = pd.to_numeric(grupo["n_validos"], errors="coerce")
    mascara &= n_validos.gt(0)

    media = pd.to_numeric(grupo["media"], errors="coerce")
    mascara &= media.notna()

    referencia_serie = None
    if "TIPO_REFERENCIA_TERRITORIAL" in grupo.columns:
        referencia_serie = _texto_normalizado_para_filtro(
            grupo["TIPO_REFERENCIA_TERRITORIAL"], maiusculas=True
        )
        mascara &= referencia_serie.eq(referencia.upper())

    if not mascara.any():
        return pd.DataFrame()

    # tipo_grupo já foi usado no filtro; não participa da agregação seguinte.
    colunas = ["CO_MUNICIPIO_TERRITORIO"]
    if "NO_MUNICIPIO_TERRITORIO" in grupo.columns:
        colunas.append("NO_MUNICIPIO_TERRITORIO")
    d = grupo.loc[mascara, colunas].copy(deep=False)

    d["ano"] = pd.to_numeric(
        grupo.loc[mascara, "ano"], errors="coerce"
    ).to_numpy(dtype="float64").astype("int16")
    d["grupo"] = categoria.loc[mascara]
    d["disciplina"] = disciplina.loc[mascara]
    d["media"] = media.loc[mascara]
    d["n_validos"] = n_validos.loc[mascara]
    d["std"] = pd.to_numeric(
        grupo.loc[mascara, "std"], errors="coerce"
    )

    del mascara, categoria, disciplina, n_validos, media, referencia_serie

    # O Parquet de consumo armazena o código municipal como número. Para
    # fontes textuais externas, preserva a equivalência por código canônico.
    coluna_codigo = "CO_MUNICIPIO_TERRITORIO"
    if not pd.api.types.is_numeric_dtype(d[coluna_codigo].dtype):
        d[coluna_codigo] = (
            d[coluna_codigo].astype("string")
            .str.replace(r"\.0$", "", regex=True)
            .str.zfill(7)
        )

    chaves_faixa = [
        "ano", "CO_MUNICIPIO_TERRITORIO", "disciplina", "grupo"
    ]
    por_faixa = _combinar_estratos_vetorizado(
        d, chaves_faixa, "n_validos", "media", "std"
    )
    if por_faixa.empty:
        return pd.DataFrame()

    chaves_municipio = [
        "ano", "CO_MUNICIPIO_TERRITORIO", "disciplina"
    ]
    resumo = _combinar_estratos_vetorizado(
        por_faixa, chaves_municipio, "n_validos", "media", "std"
    ).rename(columns={
        "n_validos": "n_validos_notas",
        "media": "media_notas_faixas",
    })

    n_faixas = por_faixa.groupby(
        chaves_municipio, as_index=False, sort=False, observed=True
    ).agg(n_faixas_notas=("grupo", "nunique"))
    resumo = resumo.merge(
        n_faixas,
        on=chaves_municipio,
        how="left",
        validate="one_to_one",
    )

    if "NO_MUNICIPIO_TERRITORIO" in d.columns:
        nomes = (
            d[["CO_MUNICIPIO_TERRITORIO", "NO_MUNICIPIO_TERRITORIO"]]
            .dropna()
            .drop_duplicates(subset=["CO_MUNICIPIO_TERRITORIO"])
        )
        resumo = resumo.merge(
            nomes,
            on="CO_MUNICIPIO_TERRITORIO",
            how="left",
            validate="many_to_one",
        )

    # Compatibiliza as chaves com diversidade etária e demais produtos da R04.
    resumo["CO_MUNICIPIO_TERRITORIO"] = (
        resumo["CO_MUNICIPIO_TERRITORIO"].astype("string")
        .str.replace(r"\.0$", "", regex=True)
        .str.zfill(7)
    )
    resumo["disciplina"] = _texto_normalizado_para_filtro(
        resumo["disciplina"], maiusculas=True
    )
    return resumo


def _combinar_r04_preparados(
    diversidade: pd.DataFrame,
    dispersao: pd.DataFrame,
    desempenho_e7: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Combina os dois produtos compactos da R04 sem reter as fontes brutas."""
    if diversidade.empty or dispersao.empty:
        LOG.warning(
            "R04 | sem pares | diversidade=%s | dispersão=%s",
            len(diversidade), len(dispersao),
        )
        return pd.DataFrame(), pd.DataFrame()

    base = dispersao.merge(
        diversidade,
        on=["ano", "CO_MUNICIPIO_TERRITORIO"],
        how="inner",
        validate="many_to_one",
    )
    # Mantém a mesma população elegível usada pelo Eixo 7, evitando comparar
    # universos territoriais distintos.
    chaves_elegibilidade = {"ano", "disciplina", "CO_MUNICIPIO_TERRITORIO"}
    if desempenho_e7 is not None and chaves_elegibilidade.issubset(desempenho_e7.columns):
        elegiveis = desempenho_e7
        if "elegivel_analise_principal" in elegiveis.columns:
            elegiveis = elegiveis.loc[elegiveis["elegivel_analise_principal"].fillna(False)]
        chaves = elegiveis[list(chaves_elegibilidade)].drop_duplicates().copy()
        chaves["ano"] = pd.to_numeric(chaves["ano"], errors="coerce")
        chaves["CO_MUNICIPIO_TERRITORIO"] = (
            chaves["CO_MUNICIPIO_TERRITORIO"].astype("string").str.replace(r"\.0$", "", regex=True).str.zfill(7)
        )
        chaves["disciplina"] = chaves["disciplina"].astype("string").str.upper().str.strip()
        base = base.merge(
            chaves,
            on=["ano", "disciplina", "CO_MUNICIPIO_TERRITORIO"],
            how="inner",
            validate="one_to_one",
        )

    base = base.loc[
        base["ano"].ge(ANO_INICIO_PRINCIPAL)
        & base["disciplina"].isin(ORDEM_DISCIPLINAS)
        & base["n_validos_notas"].ge(N_MINIMO_PARTICIPANTES)
        & base["n_participantes"].ge(N_MINIMO_PARTICIPANTES)
        & base["std"].notna()
        & base["shannon_normalizado"].notna()
    ].replace([np.inf, -np.inf], np.nan).dropna(
        subset=["shannon_normalizado", "std"]
    ).copy()

    if base.empty:
        LOG.warning("R04 | nenhum município atende aos critérios de pareamento/amostra")
        return base, pd.DataFrame()

    # Os nomes vêm do pequeno Eixo 7. Assim, as tabelas faixa/grupo não precisam
    # carregar NO_MUNICIPIO_TERRITORIO em cada registro bruto.
    if (
        "NO_MUNICIPIO_TERRITORIO" not in base.columns
        and desempenho_e7 is not None
        and {"CO_MUNICIPIO_TERRITORIO", "NO_MUNICIPIO_TERRITORIO"}.issubset(desempenho_e7.columns)
    ):
        nomes = (
            desempenho_e7[["CO_MUNICIPIO_TERRITORIO", "NO_MUNICIPIO_TERRITORIO"]]
            .dropna()
            .drop_duplicates("CO_MUNICIPIO_TERRITORIO")
        )
        base = base.merge(
            nomes, on="CO_MUNICIPIO_TERRITORIO", how="left", validate="many_to_one"
        )

    # Correlação somente quando R04 é selecionada (execução sob demanda).
    from scipy import stats

    resumos = []
    for (ano, disciplina), parte in base.groupby(["ano", "disciplina"], sort=False, observed=True):
        pares = parte[["shannon_normalizado", "std"]].dropna()
        correlacao = np.nan
        p_valor = np.nan
        if len(pares) >= 3 and pares["shannon_normalizado"].nunique() > 1 and pares["std"].nunique() > 1:
            resultado = stats.spearmanr(
                pares["shannon_normalizado"].to_numpy(dtype=float),
                pares["std"].to_numpy(dtype=float),
                nan_policy="omit",
            )
            correlacao = float(resultado.statistic)
            p_valor = float(resultado.pvalue)
        resumos.append({
            "ano": int(ano),
            "disciplina": str(disciplina),
            "indicador_dispersao": "std",
            "spearman": correlacao,
            "p_valor": p_valor,
            "n_municipios": int(len(pares)),
        })
    resumo = pd.DataFrame(resumos)
    LOG.info(
        "R04 | pareamento concluído | municípios-ano-disciplina=%s | registros=%s",
        base["CO_MUNICIPIO_TERRITORIO"].nunique(), len(base),
    )
    return base.reset_index(drop=True), resumo


def _analisar_r04_diversidade_etaria_dispersao(
    faixa: pd.DataFrame,
    grupo: pd.DataFrame,
    desempenho_e7: pd.DataFrame,
    referencia: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compatibilidade: prepara diversidade/dispersão e combina seus produtos."""
    diversidade = _calcular_shannon_etario(faixa, referencia)
    dispersao = _calcular_dp_municipal_por_faixa(grupo, referencia)
    return _combinar_r04_preparados(diversidade, dispersao, desempenho_e7)


# -----------------------------------------------------------------------------
# Relações do Módulo 4: cálculo sob demanda e caches limitados.
# O Eixo 7 é compartilhado entre relações da mesma UF/referência, evitando
# reconstrução repetida a cada troca no seletor do Módulo 4.
# -----------------------------------------------------------------------------
_RELACAO_LOCK = LOCK_DADOS_PAGINA3
_CHAVE_RELACAO_ATUAL: tuple[str, str, str] | None = None
_CHAVE_E7_ATUAL: tuple[str, str] | None = None
_DESEMPENHO_E7_CACHE: pd.DataFrame | None = None


def _obter_desempenho_e7(
    uf: str,
    referencia: str,
    painel: pd.DataFrame | None = None,
    colunas_painel: tuple[str, ...] = COLUNAS_PAINEL_E7,
) -> pd.DataFrame:
    """Retorna o painel analítico Eixo 7, mantendo apenas um contexto em cache."""
    global _CHAVE_E7_ATUAL, _DESEMPENHO_E7_CACHE

    chave = (str(uf).strip().upper(), str(referencia).strip().upper())
    from dash_utils.perf import registrar_evento
    if _CHAVE_E7_ATUAL == chave and _DESEMPENHO_E7_CACHE is not None:
        registrar_evento(
            "P3 | cache painel Eixo 7",
            situacao="HIT",
            tamanho=1,
            limite=1,
            uf=chave[0],
            referencia=chave[1],
            linhas=len(_DESEMPENHO_E7_CACHE),
        )
        return _DESEMPENHO_E7_CACHE

    from dash_utils.features_names import read_selected_tables
    from dash_utils.perf import etapa

    fontes_e7 = None
    if painel is None:
        with etapa("P3 | leitura seletiva painel para Eixo 7", uf=chave[0], referencia=chave[1]):
            fontes_e7 = read_selected_tables(
                chave[0],
                P=chave[1],
                bases=("painel",),
                mapear_municipios=True,
                filtrar_uf=True,
                colunas_por_base={"painel": colunas_painel},
            )
        painel = fontes_e7["painel"]["data"]

    with etapa("P3 | preparar painel Eixo 7", uf=chave[0], referencia=chave[1]):
        desempenho = analises.preparar_painel_eixo7(painel, chave[1])
        desempenho = desempenho.loc[
            desempenho["disciplina"].isin(ORDEM_DISCIPLINAS)
        ].copy()

    _DESEMPENHO_E7_CACHE = desempenho
    _CHAVE_E7_ATUAL = chave
    registrar_evento(
        "P3 | cache painel Eixo 7",
        situacao="MISS",
        tamanho=1,
        limite=1,
        uf=chave[0],
        referencia=chave[1],
        linhas=len(desempenho),
    )
    del painel, fontes_e7
    return _DESEMPENHO_E7_CACHE


def _ler_base_relacao_p3(
    uf: str,
    referencia: str,
    base: str,
    colunas: tuple[str, ...],
    *,
    mapear_municipios: bool = False,
    filtros: tuple[tuple, ...] = (),
) -> pd.DataFrame:
    """Lê uma única fonte da relação, recortada à UF e com projeção explícita."""
    from dash_utils.features_names import read_selected_tables

    fontes = read_selected_tables(
        uf,
        P=referencia,
        bases=(base,),
        mapear_municipios=mapear_municipios,
        filtrar_uf=True,
        colunas_por_base={base: colunas},
        filtros_por_base={base: filtros} if filtros else None,
    )
    resultado = fontes[base]["data"]
    del fontes
    return resultado


@lru_cache(maxsize=1)
def _calcular_relacao_cacheada(uf: str, referencia: str, relacao: str):
    """Executa cada relação com uma fonte bruta por vez sempre que possível."""
    from dash_utils.perf import etapa

    if relacao not in {"R01", "R02", "R04", "R05"}:
        raise ValueError(f"Relação analítica não reconhecida: {relacao!r}")

    desempenho_e7 = None
    painel = None
    grupo = None
    faixa = None
    diversidade = None
    dispersao = None

    try:
        if relacao in {"R01", "R02"}:
            colunas_painel = COLUNAS_PAINEL_R01 if relacao == "R01" else COLUNAS_PAINEL_R02
            with etapa(f"P3 | leitura seletiva painel para {relacao}", uf=uf, referencia=referencia):
                painel = _ler_base_relacao_p3(
                    uf, referencia, "painel", colunas_painel, mapear_municipios=True
                )
            desempenho_e7 = _obter_desempenho_e7(
                uf, referencia, painel=painel, colunas_painel=colunas_painel
            ).copy(deep=False)

            with etapa(f"P3 | calcular {relacao}", uf=uf, referencia=referencia):
                if relacao == "R01":
                    resultado = analises.analisar_r01_crescimento_participacao_desempenho(
                        painel,
                        desempenho_e7,
                        ano_inicial=ANO_R01_INICIAL,
                        ano_final=ANO_R01_FINAL,
                        referencia=referencia,
                    )
                else:
                    resultado = analises.analisar_r02_rede_publica_desempenho(
                        painel, desempenho_e7, referencia=referencia
                    )
            return resultado

        # R04/R05 compartilham o Eixo 7, mas a fonte painel é liberada antes de
        # ler faixa/grupo. O cache contém apenas o produto compacto derivado.
        desempenho_e7 = _obter_desempenho_e7(
            uf,
            referencia,
            colunas_painel=COLUNAS_PAINEL_E7,
        ).copy(deep=False)

        if relacao == "R04":
            with etapa("P3 | leitura seletiva faixa para R04", uf=uf, referencia=referencia):
                faixa = _ler_base_relacao_p3(
                    uf, referencia, "faixa", COLUNAS_FAIXA_R04
                )
            with etapa("P3 | calcular diversidade etária R04", uf=uf, referencia=referencia):
                diversidade = _calcular_shannon_etario(faixa, referencia)
            del faixa
            faixa = None
            gc.collect()

            with etapa("P3 | leitura seletiva grupo para R04", uf=uf, referencia=referencia):
                grupo = _ler_base_relacao_p3(
                    uf,
                    referencia,
                    "grupo",
                    COLUNAS_GRUPO_R04,
                    filtros=FILTROS_GRUPO_R04,
                )
            with etapa("P3 | calcular dispersão por faixa R04", uf=uf, referencia=referencia):
                dispersao = _calcular_dp_municipal_por_faixa(grupo, referencia)
            del grupo
            grupo = None
            gc.collect()

            with etapa("P3 | combinar produtos R04", uf=uf, referencia=referencia):
                resultado = _combinar_r04_preparados(
                    diversidade, dispersao, desempenho_e7
                )
            return resultado

        # R05: painel já foi transformado em Eixo 7 e liberado. A função
        # analítica não consome o argumento legado `painel`; recebe None.
        with etapa("P3 | leitura seletiva grupo para R05", uf=uf, referencia=referencia):
            grupo = _ler_base_relacao_p3(
                uf,
                referencia,
                "grupo",
                COLUNAS_GRUPO_R05,
                filtros=FILTROS_GRUPO_R05,
            )
        with etapa("P3 | calcular R05", uf=uf, referencia=referencia):
            resultado = analises.analisar_r05_gap_redes_desigualdade(
                None, grupo, desempenho_e7, referencia=referencia
            )
        return resultado

    except Exception as exc:
        LOG.warning("PÁGINA 03 | %s indisponível: %s", relacao, exc)
        return pd.DataFrame(), pd.DataFrame()
    finally:
        del painel, grupo, faixa, diversidade, dispersao, desempenho_e7
        gc.collect()


def calcular_relacao_selecionada(uf: str, referencia: str, relacao: str):
    """Obtém a relação selecionada e invalida caches ao mudar o contexto."""
    codigo_uf = str(uf).strip().upper()
    ref = str(referencia).strip().upper()
    codigo_relacao = str(relacao).strip().upper()
    global _CHAVE_RELACAO_ATUAL, _CHAVE_E7_ATUAL, _DESEMPENHO_E7_CACHE
    chave = (codigo_uf, ref, codigo_relacao)
    contexto = (codigo_uf, ref)
    with _RELACAO_LOCK:
        if _CHAVE_RELACAO_ATUAL != chave:
            _calcular_relacao_cacheada.cache_clear()
            _CHAVE_RELACAO_ATUAL = chave
        if _CHAVE_E7_ATUAL != contexto:
            _DESEMPENHO_E7_CACHE = None
            _CHAVE_E7_ATUAL = None
            gc.collect()
        antes = _calcular_relacao_cacheada.cache_info()
        resultado = _calcular_relacao_cacheada(*chave)
        depois = _calcular_relacao_cacheada.cache_info()

    from dash_utils.perf import registrar_evento
    hits = depois.hits - antes.hits
    misses = depois.misses - antes.misses
    registrar_evento(
        "P3 | cache relação sob demanda",
        situacao="MISS" if misses else "HIT" if hits else "INDETERMINADO",
        hits_delta=hits,
        misses_delta=misses,
        tamanho=depois.currsize,
        limite=depois.maxsize,
        uf=codigo_uf,
        referencia=ref,
        relacao=codigo_relacao,
    )
    return resultado


def limpar_cache_relacoes_pagina3() -> None:
    """Libera os resultados de relação e o único contexto Eixo 7 armazenado."""
    global _CHAVE_RELACAO_ATUAL, _CHAVE_E7_ATUAL, _DESEMPENHO_E7_CACHE
    with _RELACAO_LOCK:
        _calcular_relacao_cacheada.cache_clear()
        _CHAVE_RELACAO_ATUAL = None
        _CHAVE_E7_ATUAL = None
        _DESEMPENHO_E7_CACHE = None
    gc.collect()
