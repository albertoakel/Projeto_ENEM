# update: 22/12/2026 - 16:30 (UTC-3)
# Instrumentação interna da consolidação DSP; cálculos preservados.
"""Funções analíticas efetivamente utilizadas pelo Dashboard ENEM.

Este módulo mantém apenas as rotinas chamadas pelas páginas da aplicação,
separando o dashboard do módulo exploratório ``src/utils/eda2.py``.
As fórmulas, filtros, regras de elegibilidade e agregações foram preservados.

"""
from __future__ import annotations

import numpy as np
import pandas as pd

def validar_colunas(df: pd.DataFrame, colunas: list[str], nome: str = "DataFrame") -> None:
    """Verifica se as colunas necessárias estão presentes."""
    ausentes = [col for col in colunas if col not in df.columns]
    if ausentes:
        raise ValueError(f"{nome}: colunas ausentes: {ausentes}")


def filtrar_referencia(
    df: pd.DataFrame,
    referencia: str = "ESC",
) -> pd.DataFrame:
    """Retorna somente a referência territorial solicitada, quando aplicável."""
    if "TIPO_REFERENCIA_TERRITORIAL" not in df.columns:
        return df.copy()
    return df.loc[
        df["TIPO_REFERENCIA_TERRITORIAL"].astype("string").str.upper().eq(referencia.upper())
    ].copy()


def _gini(valores: np.ndarray) -> float:
    """Calcula o coeficiente de Gini para valores não negativos."""
    x = np.asarray(valores, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) == 0 or np.any(x < 0) or x.sum() == 0:
        return np.nan
    x = np.sort(x)
    n = len(x)
    return float((2 * np.sum(np.arange(1, n + 1) * x) / (n * x.sum())) - (n + 1) / n)


MAPA_DEPENDENCIA_ESCOLAR = {
    "1": "FEDERAL", "FEDERAL": "FEDERAL",
    "2": "ESTADUAL", "ESTADUAL": "ESTADUAL",
    "3": "MUNICIPAL", "MUNICIPAL": "MUNICIPAL",
    "4": "PRIVADA", "PRIVADA": "PRIVADA",
    "NAO_INFORMADA": "NAO_INFORMADA",
    "NÃO INFORMADA": "NAO_INFORMADA",
    "NÃO_INFORMADO": "NAO_INFORMADA",
    "NAN": "NAO_INFORMADA",
    "<NA>": "NAO_INFORMADA",
}


def normalizar_dependencia_escolar(serie: pd.Series) -> pd.Series:
    """Padroniza categorias de dependência administrativa escolar."""
    valores = serie.astype("string").str.strip().str.upper()
    valores = valores.str.replace(r"\s+", " ", regex=True)
    return valores.map(MAPA_DEPENDENCIA_ESCOLAR).fillna(valores)


MAPA_FAIXA_5 = {
    1: "<17",
    2: "17–20", 3: "17–20", 4: "17–20", 5: "17–20",
    6: "21–25", 7: "21–25", 8: "21–25", 9: "21–25", 10: "21–25",
    11: "26–40", 12: "26–40", 13: "26–40",
    14: ">40", 15: ">40", 16: ">40", 17: ">40", 18: ">40",
    19: ">40", 20: ">40",
}


ORDEM_FAIXAS = ["<17", "17–20", "21–25", "26–40", ">40"]


def _normalizar_faixa_etaria_eixo6(serie: pd.Series) -> pd.Series:
    """Aplica MAPA_FAIXA_5 e preserva rótulos já normalizados/especiais."""
    valores = serie.astype("string").str.strip().str.replace(r"\.0$", "", regex=True)
    mapa = {str(k): v for k, v in MAPA_FAIXA_5.items()}
    mapa.update({rotulo: rotulo for rotulo in ORDEM_FAIXAS})
    normalizados = valores.map(mapa)
    # Categorias não numéricas como NAO_INFORMADO são preservadas.
    # Códigos numéricos fora de 1–20 são sinalizados para evitar classificação incorreta.
    numericos = valores.str.fullmatch(r"\d+").fillna(False)
    desconhecidos = numericos & normalizados.isna()
    if desconhecidos.any():
        codigos = sorted(valores.loc[desconhecidos].unique().tolist())
        raise ValueError(f"Códigos de faixa etária sem mapeamento em MAPA_FAIXA_5: {codigos}")
    return normalizados.fillna(valores)

def preparar_desempenho_territorial_dsp(
    dsp: pd.DataFrame,
    referencia: str = "ESC",
    n_minimo_participantes: int = 100,
    anos_inicio_comparavel: int = 2002,
    painel: pd.DataFrame | None = None,
    *,
    referencia_ja_filtrada: bool = False,
    incluir_colunas_auxiliares: bool = True,
) -> pd.DataFrame:
    """Consolida DSP em município/ano/disciplina.

    ``referencia_ja_filtrada`` deve ser usado somente quando a origem já
    garantiu o recorte ESC/PROVA (como ``read_selected_tables``). O padrão
    mantém o comportamento anterior para chamadas com fontes brutas.

    ``incluir_colunas_auxiliares=False`` produz a versão compacta usada pela
    Página 3, omitindo ``n_participantes_dsp`` e ``n_estratos``. O padrão
    preserva essas colunas para compatibilidade com chamadas existentes.
    """
    from dash_utils.perf import etapa

    obrigatorias = [
        "ano",
        "disciplina",
        "n_validos",
        "media",
        "CO_MUNICIPIO_TERRITORIO",
    ]
    validar_colunas(dsp, obrigatorias, "dsp para Eixo 5")

    # Etapa 1: projetar somente as colunas usadas e selecionar a referência
    # quando o chamador ainda não garantiu esse recorte.
    with etapa(
        "P3 | DSP projetar e selecionar colunas",
        linhas=len(dsp),
        colunas=len(dsp.columns),
        referencia_ja_filtrada=referencia_ja_filtrada,
    ):
        colunas_dsp = [
            "ano", "disciplina", "n_validos", "media",
            "CO_MUNICIPIO_TERRITORIO",
        ]
        possui_n_participantes_dsp = "n_participantes" in dsp.columns
        precisa_n_participantes_dsp = painel is None or incluir_colunas_auxiliares
        if possui_n_participantes_dsp and precisa_n_participantes_dsp:
            colunas_dsp.append("n_participantes")

        if (
            not referencia_ja_filtrada
            and "TIPO_REFERENCIA_TERRITORIAL" in dsp.columns
        ):
            mascara_referencia = (
                dsp["TIPO_REFERENCIA_TERRITORIAL"]
                .astype("string")
                .str.upper()
                .eq(referencia.upper())
            )
            dados = dsp.loc[mascara_referencia, colunas_dsp].copy(deep=False)
            del mascara_referencia
        else:
            dados = dsp.loc[:, colunas_dsp].copy(deep=False)

    # Etapa 2: conversões e preparação das colunas auxiliares.
    with etapa("P3 | DSP converter tipos", linhas=len(dados)):
        for col in ("ano", "n_validos", "media"):
            dados[col] = pd.to_numeric(dados[col], errors="coerce")

        # O total do painel é a fonte canônica quando disponível. A soma dos
        # participantes estratificados só é necessária no caminho sem painel ou
        # para preservar explicitamente o contrato legado de colunas auxiliares.
        if precisa_n_participantes_dsp:
            if possui_n_participantes_dsp:
                dados["n_participantes_dsp"] = pd.to_numeric(
                    dados["n_participantes"], errors="coerce"
                )
            else:
                dados["n_participantes_dsp"] = np.nan

    # Etapa 3: combinar os critérios de validade em uma única máscara.
    # Evita materializar dois DataFrames consecutivos (dropna + loc).
    with etapa("P3 | DSP filtrar registros válidos", linhas=len(dados)):
        mascara_validos = dados["ano"].notna()
        mascara_validos &= dados["disciplina"].notna()
        mascara_validos &= dados["CO_MUNICIPIO_TERRITORIO"].notna()
        mascara_validos &= dados["n_validos"].notna()
        mascara_validos &= dados["media"].notna()
        mascara_validos &= dados["n_validos"].gt(0)
        dados = dados.loc[mascara_validos]
        del mascara_validos

    # Etapa 4: criar o termo ponderado usado pela agregação municipal.
    chaves = ["ano", "CO_MUNICIPIO_TERRITORIO", "disciplina"]
    with etapa("P3 | DSP calcular soma ponderada", linhas=len(dados)):
        dados["_soma_ponderada"] = dados["media"] * dados["n_validos"]

    # Etapa 5: agregação por município, ano e disciplina.
    agregacoes = {
        "soma_ponderada": ("_soma_ponderada", "sum"),
        "n_validos": ("n_validos", "sum"),
    }
    if precisa_n_participantes_dsp:
        agregacoes["n_participantes_dsp"] = ("n_participantes_dsp", "sum")
    if incluir_colunas_auxiliares:
        agregacoes["n_estratos"] = ("n_validos", "size")

    with etapa("P3 | DSP groupby municipal", linhas=len(dados), chaves=len(chaves)):
        municipal = (
            dados.groupby(
                chaves,
                as_index=False,
                dropna=False,
                observed=True,
            )
            .agg(**agregacoes)
        )
    del dados

    with etapa("P3 | DSP finalizar média ponderada", linhas=len(municipal)):
        municipal["media_ponderada"] = (
            municipal["soma_ponderada"] / municipal["n_validos"]
        )
        municipal = municipal.drop(columns="soma_ponderada")

    if painel is not None:
        validar_colunas(
            painel,
            ["ano", "CO_MUNICIPIO_TERRITORIO", "n_participantes"],
            "painel para Eixo 5",
        )
        colunas_painel = [
            "ano", "CO_MUNICIPIO_TERRITORIO", "n_participantes"
        ]
        with etapa("P3 | painel projetar participantes", linhas=len(painel)):
            if (
                not referencia_ja_filtrada
                and "TIPO_REFERENCIA_TERRITORIAL" in painel.columns
            ):
                mascara_painel = (
                    painel["TIPO_REFERENCIA_TERRITORIAL"]
                    .astype("string")
                    .str.upper()
                    .eq(referencia.upper())
                )
                p = painel.loc[mascara_painel, colunas_painel].copy()
                del mascara_painel
            else:
                p = painel.loc[:, colunas_painel].copy()

            p["ano"] = pd.to_numeric(p["ano"], errors="coerce")
            p["n_participantes"] = pd.to_numeric(
                p["n_participantes"], errors="coerce"
            )

        with etapa("P3 | painel groupby participantes", linhas=len(p)):
            p = (
                p.groupby(
                    ["ano", "CO_MUNICIPIO_TERRITORIO"],
                    as_index=False,
                    dropna=False,
                    observed=True,
                )
                .agg(n_participantes=("n_participantes", "sum"))
            )
        with etapa("P3 | DSP merge participantes", linhas=len(municipal), linhas_painel=len(p)):
            municipal = municipal.merge(
                p,
                on=["ano", "CO_MUNICIPIO_TERRITORIO"],
                how="left",
                validate="many_to_one",
            )
        del p
    else:
        with etapa("P3 | DSP recuperar participantes dos estratos"):
            municipal["n_participantes"] = municipal["n_participantes_dsp"]
            if not incluir_colunas_auxiliares:
                municipal = municipal.drop(columns="n_participantes_dsp")

    # O nome municipal é anexado somente depois da agregação do DSP.
    fonte_nomes = None
    if painel is not None and "NO_MUNICIPIO_TERRITORIO" in painel.columns:
        fonte_nomes = painel
    elif "NO_MUNICIPIO_TERRITORIO" in dsp.columns:
        fonte_nomes = dsp

    if fonte_nomes is not None:
        with etapa("P3 | nomes preparar tabela única", linhas=len(fonte_nomes)):
            colunas_nomes = ["CO_MUNICIPIO_TERRITORIO", "NO_MUNICIPIO_TERRITORIO"]
            if "ano" in fonte_nomes.columns:
                colunas_nomes.insert(0, "ano")
            nomes = (
                fonte_nomes.loc[:, colunas_nomes]
                .dropna(subset=["CO_MUNICIPIO_TERRITORIO", "NO_MUNICIPIO_TERRITORIO"])
                .drop_duplicates(
                    subset=[c for c in ("ano", "CO_MUNICIPIO_TERRITORIO") if c in colunas_nomes]
                )
            )
            chaves_nomes = [c for c in ("ano", "CO_MUNICIPIO_TERRITORIO") if c in nomes.columns]
        with etapa("P3 | DSP merge nomes municipais", linhas=len(municipal), linhas_nomes=len(nomes)):
            municipal = municipal.merge(
                nomes,
                on=chaves_nomes,
                how="left",
                validate="many_to_one",
            )
        del nomes
    else:
        with etapa("P3 | DSP criar rótulo municipal fallback"):
            municipal["NO_MUNICIPIO_TERRITORIO"] = municipal[
                "CO_MUNICIPIO_TERRITORIO"
            ].astype("string")

    with etapa("P3 | DSP elegibilidade e ordenação", linhas=len(municipal)):
        municipal["n_minimo_participantes"] = n_minimo_participantes
        municipal["elegivel_n100"] = (
            municipal["n_participantes"] > n_minimo_participantes
        )
        municipal["periodo_inicial_baixa_adesao"] = (
            municipal["ano"] < anos_inicio_comparavel
        )
        municipal["elegivel_analise_principal"] = (
            municipal["elegivel_n100"]
            & municipal["ano"].ge(anos_inicio_comparavel)
        )
        resultado = municipal.sort_values(chaves).reset_index(drop=True)

    return resultado


def calcular_indicadores_desigualdade_territorial(
    desempenho_municipal: pd.DataFrame,
    usar_elegiveis: bool = True,
) -> pd.DataFrame:
    """Calcula dispersão das médias municipais por ano e disciplina."""
    validar_colunas(
        desempenho_municipal,
        ["ano", "disciplina", "CO_MUNICIPIO_TERRITORIO", "media_ponderada",
         "n_participantes"],
        "desempenho municipal",
    )
    base = desempenho_municipal
    if usar_elegiveis and "elegivel_analise_principal" in base:
        base = base.loc[base["elegivel_analise_principal"]]
    resultados = []
    for (ano, disciplina), g in base.groupby(
        ["ano", "disciplina"], dropna=False, observed=False
    ):
        x = pd.to_numeric(g["media_ponderada"], errors="coerce").dropna()
        x = x[np.isfinite(x)]
        if x.empty:
            continue
        q10, q25, mediana, q75, q90 = x.quantile([.10, .25, .50, .75, .90])
        media = x.mean()
        std = x.std(ddof=1) if len(x) > 1 else np.nan
        resultados.append({
            "ano": ano, "disciplina": disciplina,
            "n_municipios": int(x.size),
            "media_municipal_media": float(media),
            "mediana_municipal": float(mediana),
            "std_municipal": float(std),
            "cv_municipal_pct": float(std / media * 100) if media != 0 and pd.notna(std) else np.nan,
            "q10": float(q10), "q25": float(q25), "q75": float(q75), "q90": float(q90),
            "iqr": float(q75 - q25),
            "p90_p10": float(q90 - q10),
            "gini_medias_municipais": _gini(x.to_numpy()),
            "minimo": float(x.min()), "maximo": float(x.max()),
        })
    return pd.DataFrame(resultados).sort_values(
        ["disciplina", "ano"]
    ).reset_index(drop=True)


def calcular_relacao_participacao_desempenho(
    desempenho_municipal: pd.DataFrame,
) -> pd.DataFrame:
    """Correlaciona número de participantes e média municipal por ano/disciplina."""
    validar_colunas(
        desempenho_municipal,
        ["ano", "disciplina", "n_participantes", "media_ponderada",
         "elegivel_analise_principal"],
        "desempenho municipal",
    )
    base = desempenho_municipal.loc[
        desempenho_municipal["elegivel_analise_principal"]
    ]
    linhas = []
    for (ano, disciplina), g in base.groupby(
        ["ano", "disciplina"], dropna=False, observed=False
    ):
        g = g[["n_participantes", "media_ponderada"]].dropna()
        if len(g) < 3:
            continue
        n = g["n_participantes"]
        media = g["media_ponderada"]
        pearson = n.corr(media, method="pearson") if n.nunique() > 1 and media.nunique() > 1 else np.nan
        spearman = n.corr(media, method="spearman") if n.nunique() > 1 and media.nunique() > 1 else np.nan
        log_n = np.log1p(n)
        log_pearson = log_n.corr(media) if log_n.nunique() > 1 and media.nunique() > 1 else np.nan
        linhas.append({
            "ano": ano, "disciplina": disciplina,
            "n_municipios": len(g),
            "pearson_n_media": pearson,
            "spearman_n_media": spearman,
            "pearson_log_n_media": log_pearson,
        })
    return pd.DataFrame(linhas).sort_values(
        ["disciplina", "ano"]
    ).reset_index(drop=True)


_DISCIPLINAS_PAINEL_EIXO6 = {
    "redacao": "REDACAO", "objetiva": "OBJETIVA", "cn": "CN",
    "ch": "CH", "lc": "LC", "mt": "MT",
}


def preparar_painel_eixo7(painel: pd.DataFrame, referencia: str = "ESC") -> pd.DataFrame:
    """Converte as estatísticas disciplinares do painel para município-ano-disciplina.

    Preserva a escala recebida da fonte: não multiplica notas históricas.
    """
    validar_colunas(painel, ["ano", "CO_MUNICIPIO_TERRITORIO", "NO_MUNICIPIO_TERRITORIO"], "painel")
    base = filtrar_referencia(painel, referencia)
    base["ano"] = pd.to_numeric(base["ano"], errors="coerce")
    linhas = []
    for sufixo, disciplina in _DISCIPLINAS_PAINEL_EIXO6.items():
        col_n = f"n_validos_{sufixo}"
        if col_n not in base.columns:
            continue
        for _, r in base.iterrows():
            n = pd.to_numeric(r.get(col_n), errors="coerce")
            media = pd.to_numeric(r.get(f"media_{sufixo}"), errors="coerce")
            if pd.isna(n) or n <= 0 or pd.isna(media):
                continue
            linhas.append({
                "ano": int(r["ano"]), "disciplina": disciplina,
                "CO_MUNICIPIO_TERRITORIO": r["CO_MUNICIPIO_TERRITORIO"],
                "NO_MUNICIPIO_TERRITORIO": r["NO_MUNICIPIO_TERRITORIO"],
                "n_validos": float(n), "media": float(media),
                "std": pd.to_numeric(r.get(f"std_{sufixo}"), errors="coerce"),
                "q1": pd.to_numeric(r.get(f"q1_{sufixo}"), errors="coerce"),
                "q3": pd.to_numeric(r.get(f"q3_{sufixo}"), errors="coerce"),
            })
    if not linhas:
        raise ValueError("Painel sem colunas disciplinares compatíveis para o Eixo 7.")
    return pd.DataFrame(linhas).sort_values(["ano", "disciplina", "NO_MUNICIPIO_TERRITORIO"]).reset_index(drop=True)


def _correlacoes_eixo7(df: pd.DataFrame, x: str, y: str, chaves: list[str], min_n: int = 8) -> pd.DataFrame:
    """Pearson e Spearman com pares completos e tamanho amostral explícito."""
    from scipy.stats import pearsonr, spearmanr
    linhas = []
    for chave, g in df.groupby(chaves, dropna=False):
        if not isinstance(chave, tuple): chave = (chave,)
        z = g[[x, y]].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        pr = sr = np.nan
        if len(z) >= min_n and z[x].nunique() > 1 and z[y].nunique() > 1:
            pr = float(pearsonr(z[x], z[y]).statistic)
            sr = float(spearmanr(z[x], z[y]).statistic)
        linhas.append(dict(zip(chaves, chave)) | {"n_municipios": len(z), "pearson": pr, "spearman": sr})
    return pd.DataFrame(linhas)


def analisar_r01_crescimento_participacao_desempenho(painel: pd.DataFrame, desempenho: pd.DataFrame,
        ano_inicial: int = 2009, ano_final: int = 2025, referencia: str = "ESC") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Relaciona variação percentual de participantes e variação de média por município.

    Para disciplinas pós-2009, usa anos inicial/final informados. Redação é
    analisada separadamente; OBJETIVA pré-2009 não é conectada às áreas novas.
    """
    validar_colunas(painel, ["ano", "CO_MUNICIPIO_TERRITORIO", "n_participantes"], "painel")
    p = filtrar_referencia(painel, referencia)
    p["ano"] = pd.to_numeric(p.ano, errors="coerce")
    p["n_participantes"] = pd.to_numeric(p.n_participantes, errors="coerce")
    p = p.loc[p.ano.isin([ano_inicial, ano_final])]
    part = p.groupby(["ano", "CO_MUNICIPIO_TERRITORIO"], as_index=False).n_participantes.sum(min_count=1)
    pv = part.pivot(index="CO_MUNICIPIO_TERRITORIO", columns="ano", values="n_participantes")
    if ano_inicial not in pv or ano_final not in pv: raise ValueError("Um dos anos selecionados não existe no painel.")
    pv = pv.dropna(subset=[ano_inicial, ano_final])
    pv = pv.loc[pv[ano_inicial].gt(0)].copy()
    pv["crescimento_participacao_pct"] = (pv[ano_final] / pv[ano_inicial] - 1) * 100
    pv = pv.reset_index()[["CO_MUNICIPIO_TERRITORIO", "crescimento_participacao_pct"]]
    raw = desempenho.loc[desempenho.ano.isin([ano_inicial, ano_final])].copy()
    raw["_pond"] = raw.media * raw.n_validos
    raw = raw.groupby(["ano", "CO_MUNICIPIO_TERRITORIO", "disciplina"], as_index=False).agg(_pond=("_pond", "sum"), n_validos=("n_validos", "sum"))
    raw["media"] = raw._pond / raw.n_validos.where(raw.n_validos.gt(0))
    wide = raw.pivot(index=["CO_MUNICIPIO_TERRITORIO", "disciplina"], columns="ano", values="media").reset_index()
    if ano_inicial not in wide or ano_final not in wide: raise ValueError("Desempenho sem cobertura dos anos selecionados.")
    wide["variacao_media_pontos"] = wide[ano_final] - wide[ano_inicial]
    wide = wide.merge(pv, on="CO_MUNICIPIO_TERRITORIO", how="inner")
    wide["ano_inicial"] = ano_inicial; wide["ano_final"] = ano_final
    wide["periodo"] = f"{ano_inicial}-{ano_final}"
    cor = _correlacoes_eixo7(wide, "crescimento_participacao_pct", "variacao_media_pontos", ["disciplina"], min_n=8)
    return wide, cor


def analisar_r02_rede_publica_desempenho(painel: pd.DataFrame, desempenho: pd.DataFrame,
        referencia: str = "ESC") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Relaciona participação da rede pública e desempenho municipal no mesmo ano."""
    cols = ["ano", "CO_MUNICIPIO_TERRITORIO", "n_escola_federal", "n_escola_estadual", "n_escola_municipal", "n_escola_privada"]
    validar_colunas(painel, cols, "painel")
    p = filtrar_referencia(painel, referencia)
    for c in cols[0:1] + cols[2:]: p[c] = pd.to_numeric(p[c], errors="coerce")
    p["n_publica"] = p[["n_escola_federal", "n_escola_estadual", "n_escola_municipal"]].sum(axis=1, min_count=1)
    p["n_classificada"] = p["n_publica"] + p["n_escola_privada"]
    p["pct_publica"] = p.n_publica / p.n_classificada.where(p.n_classificada.gt(0)) * 100
    comp = p[["ano", "CO_MUNICIPIO_TERRITORIO", "n_publica", "n_escola_privada", "n_classificada", "pct_publica"]]
    d = desempenho[["ano", "CO_MUNICIPIO_TERRITORIO", "disciplina", "media", "n_validos"]].copy()
    d["_pond"] = d.media * d.n_validos
    d = d.groupby(["ano", "CO_MUNICIPIO_TERRITORIO", "disciplina"], as_index=False).agg(_pond=("_pond", "sum"), n_validos=("n_validos", "sum"))
    d["media"] = d._pond / d.n_validos.where(d.n_validos.gt(0))
    base = d.merge(comp, on=["ano", "CO_MUNICIPIO_TERRITORIO"], how="inner")
    base = base.loc[base.n_classificada.gt(0)]
    cor = _correlacoes_eixo7(base, "pct_publica", "media", ["ano", "disciplina"], min_n=8)
    return base, cor


def analisar_r05_gap_redes_desigualdade(painel: pd.DataFrame, grupo: pd.DataFrame, desempenho: pd.DataFrame,
        referencia: str = "ESC") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Relaciona gap público-privado municipal à posição/desvio da média municipal.

    Usa grupo (tipo_grupo=ESCOLA) e médias originais, sem reescalar notas.
    """
    obrig=["ano","tipo_grupo","grupo","disciplina","n_validos","media","CO_MUNICIPIO_TERRITORIO"]
    validar_colunas(grupo, obrig, "grupo")
    mascara_escola = grupo["tipo_grupo"].astype("string").str.upper().eq("ESCOLA")
    if "TIPO_REFERENCIA_TERRITORIAL" in grupo.columns:
        mascara_escola &= grupo["TIPO_REFERENCIA_TERRITORIAL"].astype("string").str.upper().eq(referencia.upper())
    g = grupo.loc[mascara_escola].copy()
    g["dependencia"] = normalizar_dependencia_escolar(g.grupo)
    g["setor"] = np.where(g.dependencia.isin(["FEDERAL","ESTADUAL","MUNICIPAL"]),"PUBLICA",np.where(g.dependencia.eq("PRIVADA"),"PRIVADA",None))
    g["n_validos"] = pd.to_numeric(g.n_validos,errors="coerce"); g["media"] = pd.to_numeric(g.media,errors="coerce")
    g=g.loc[g.setor.notna() & g.n_validos.gt(0) & g.media.notna()].copy(); g["_pond"]=g.media*g.n_validos
    a=g.groupby(["ano","CO_MUNICIPIO_TERRITORIO","disciplina","setor"],as_index=False).agg(_pond=("_pond","sum"),n_validos=("n_validos","sum"))
    a["media_setor"]=a._pond/a.n_validos
    w=a.pivot(index=["ano","CO_MUNICIPIO_TERRITORIO","disciplina"],columns="setor",values="media_setor").reset_index(); w.columns.name=None
    if "PUBLICA" not in w: w["PUBLICA"]=np.nan
    if "PRIVADA" not in w: w["PRIVADA"]=np.nan
    w["gap_publica_menos_privada"]=w.PUBLICA-w.PRIVADA; w["gap_absoluto"]=w.gap_publica_menos_privada.abs()
    d=desempenho.copy(); d["_pond"]=d.media*d.n_validos
    d=d.groupby(["ano","CO_MUNICIPIO_TERRITORIO","disciplina"],as_index=False).agg(_pond=("_pond","sum"),n_validos=("n_validos","sum"))
    d["media_municipal"]=d._pond/d.n_validos.where(d.n_validos.gt(0))
    d["desvio_territorial"] = d.media_municipal - d.groupby(["ano","disciplina"]).media_municipal.transform("mean")
    base=w.merge(d[["ano","CO_MUNICIPIO_TERRITORIO","disciplina","media_municipal","desvio_territorial"]],on=["ano","CO_MUNICIPIO_TERRITORIO","disciplina"],how="inner")
    base["desvio_territorial_absoluto"]=base.desvio_territorial.abs()
    # Recupera o nome do Eixo 7 já preparado; não é necessário carregá-lo em
    # cada linha bruta de grupo nem utilizá-lo como chave de agregação.
    if "NO_MUNICIPIO_TERRITORIO" in desempenho.columns:
        nomes = (
            desempenho[["CO_MUNICIPIO_TERRITORIO", "NO_MUNICIPIO_TERRITORIO"]]
            .dropna()
            .drop_duplicates("CO_MUNICIPIO_TERRITORIO")
        )
        base = base.merge(
            nomes,
            on="CO_MUNICIPIO_TERRITORIO",
            how="left",
            validate="many_to_one",
        )
    else:
        base["NO_MUNICIPIO_TERRITORIO"] = base["CO_MUNICIPIO_TERRITORIO"].astype("string")
    if base.empty:
        cor = pd.DataFrame(columns=["ano", "disciplina", "n_municipios", "pearson_gap_abs_desvio", "spearman_gap_abs_desvio", "pearson_gap_abs_media", "spearman_gap_abs_media"])
    else:
        c1=_correlacoes_eixo7(base,"gap_absoluto","desvio_territorial_absoluto",["ano","disciplina"],min_n=8).rename(columns={"pearson":"pearson_gap_abs_desvio","spearman":"spearman_gap_abs_desvio"})
        c2=_correlacoes_eixo7(base,"gap_absoluto","media_municipal",["ano","disciplina"],min_n=8).rename(columns={"pearson":"pearson_gap_abs_media","spearman":"spearman_gap_abs_media"})
        cor=c1.merge(c2,on=["ano","disciplina","n_municipios"],how="outer")
    return base, cor
