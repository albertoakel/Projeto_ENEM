"""Módulo 2 — Distribuição territorial do desempenho (Eixo Q5).
update: 15/12/2026
"""
from __future__ import annotations

from collections import OrderedDict
from threading import RLock
import math
import numbers
import weakref

import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

from pages.pagina3_componentes import (
    COR_SEM_DADOS, COR_TEXTO, figura_vazia, fmt_int, fmt_num,
    graph, nota, secao,
)

INDICADORES_TERRITORIAIS = {
    "historica": "Média histórica",
    "ultimos4": "Média últimos 4 anos",
    "evolucao": "Evolução",
}

_ESCALAS = {
    "historica": [
        [0.00, "#EDF3F8"], [0.25, "#C8D9E8"], [0.50, "#8FB3D1"],
        [0.75, "#5C88B2"], [1.00, "#345995"],
    ],
    "ultimos4": [
        [0.00, "#F2ECF8"], [0.25, "#D9C8EA"], [0.50, "#B99AD5"],
        [0.75, "#9069B5"], [1.00, "#68408F"],
    ],
    "evolucao": [
        [0.00, "#B96520"], [0.25, "#E7B77F"], [0.50, "#F4F5F2"],
        [0.75, "#8BC7A9"], [1.00, "#23865B"],
    ],
}
_CORES_RANKING = {
    "historica": "#345995",
    "ultimos4": "#8055A5",
    "evolucao_positiva": "#23865B",
    "evolucao_negativa": "#B96520",
}


def _base_elegivel(dados: dict, disciplina: str) -> pd.DataFrame:
    base = dados["desempenho"].loc[
        dados["desempenho"]["disciplina"].eq(disciplina)
        & dados["desempenho"]["ano"].ge(2009)
        & dados["desempenho"]["elegivel_analise_principal"]
    ].copy()
    if base.empty:
        return base
    base["ano"] = pd.to_numeric(base["ano"], errors="coerce")
    base["media_ponderada"] = pd.to_numeric(base["media_ponderada"], errors="coerce")
    base["n_validos"] = pd.to_numeric(base["n_validos"], errors="coerce")
    base["n_participantes"] = pd.to_numeric(base["n_participantes"], errors="coerce").fillna(0)
    base = base.dropna(subset=["ano", "media_ponderada", "n_validos"])
    return base.loc[base["n_validos"].gt(0)].copy()


def _agregar_municipios(base: pd.DataFrame, anos: list[int], sufixo: str) -> pd.DataFrame:
    recorte = base.loc[base["ano"].isin(anos)].copy()
    if recorte.empty:
        return pd.DataFrame()
    recorte["_soma_ponderada"] = recorte["media_ponderada"] * recorte["n_validos"]
    chaves = ["CO_MUNICIPIO_TERRITORIO", "NO_MUNICIPIO_TERRITORIO"]
    resumo = recorte.groupby(chaves, as_index=False, observed=True).agg(
        soma_ponderada=("_soma_ponderada", "sum"),
        n_validos=("n_validos", "sum"),
        n_participantes=("n_participantes", "sum"),
        n_edicoes=("ano", "nunique"),
    )
    resumo[f"media_{sufixo}"] = resumo["soma_ponderada"] / resumo["n_validos"].where(resumo["n_validos"].gt(0))
    return resumo


def _calcular_indicadores_municipais(dados: dict, disciplina: str) -> tuple[pd.DataFrame, dict]:
    """Calcula médias ponderadas históricas/recentes e evolução entre janelas de 4 anos."""
    base = _base_elegivel(dados, disciplina)
    if base.empty:
        return pd.DataFrame(), {}
    anos = sorted(base["ano"].dropna().astype(int).unique().tolist())
    anos_iniciais, anos_finais = anos[:4], anos[-4:]
    historica = _agregar_municipios(base, anos, "historica")
    recente = _agregar_municipios(base, anos_finais, "ultimos4")
    if historica.empty or recente.empty:
        return pd.DataFrame(), {}
    resultado = historica.merge(
        recente[["CO_MUNICIPIO_TERRITORIO", "media_ultimos4", "n_participantes", "n_edicoes"]],
        on="CO_MUNICIPIO_TERRITORIO", how="outer", suffixes=("_hist", "_rec"),
    )
    # O nome do município vem da base histórica; completa com o da janela recente quando necessário.
    nome_recente = recente[["CO_MUNICIPIO_TERRITORIO", "NO_MUNICIPIO_TERRITORIO"]].rename(
        columns={"NO_MUNICIPIO_TERRITORIO": "_nome_recente"}
    )
    resultado = resultado.merge(nome_recente, on="CO_MUNICIPIO_TERRITORIO", how="left")
    resultado["NO_MUNICIPIO_TERRITORIO"] = resultado["NO_MUNICIPIO_TERRITORIO"].fillna(resultado["_nome_recente"])
    resultado = resultado.drop(columns=["_nome_recente"])
    resultado["n_participantes_hist"] = resultado.get("n_participantes_hist", resultado.get("n_participantes", 0)).fillna(0)
    resultado["n_participantes_rec"] = resultado.get("n_participantes_rec", resultado.get("n_participantes", 0)).fillna(0)

    inicial = _agregar_municipios(base, anos_iniciais, "inicial")
    # A janela final é a mesma dos últimos quatro anos: reutiliza o agregado
    # recente em vez de executar um segundo groupby sobre os mesmos registros.
    final = recente.rename(columns={"media_ultimos4": "media_final"})
    evolucao = inicial[["CO_MUNICIPIO_TERRITORIO", "media_inicial", "n_participantes"]].merge(
        final[["CO_MUNICIPIO_TERRITORIO", "media_final", "n_participantes"]],
        on="CO_MUNICIPIO_TERRITORIO", how="inner", suffixes=("_inicial", "_final"),
    )
    evolucao["variacao_pontos"] = evolucao["media_final"] - evolucao["media_inicial"]
    evolucao["variacao_pct"] = (
        evolucao["variacao_pontos"] / evolucao["media_inicial"].where(evolucao["media_inicial"].ne(0)) * 100
    )
    evolucao["n_participantes_evolucao"] = evolucao["n_participantes_inicial"].fillna(0) + evolucao["n_participantes_final"].fillna(0)
    resultado = resultado.merge(
        evolucao[["CO_MUNICIPIO_TERRITORIO", "media_inicial", "media_final", "variacao_pontos", "variacao_pct", "n_participantes_evolucao"]],
        on="CO_MUNICIPIO_TERRITORIO", how="left",
    )
    periodos = {
        "historica": f"{anos[0]}–{anos[-1]}",
        "ultimos4": f"{anos_finais[0]}–{anos_finais[-1]}",
        "evolucao": f"{anos_iniciais[0]}–{anos_iniciais[-1]} vs. {anos_finais[0]}–{anos_finais[-1]}",
        "anos_iniciais": anos_iniciais,
        "anos_finais": anos_finais,
    }
    return resultado, periodos


# Cache pequeno e vinculado à identidade da base de desempenho. A referência
# fraca evita manter DataFrames grandes vivos após a troca de UF/referência.
_CACHE_INDICADORES_MUNICIPAIS: OrderedDict[
    tuple[int, str], tuple[weakref.ReferenceType, pd.DataFrame, dict]
] = OrderedDict()
_CACHE_INDICADORES_MAX = 15
_CACHE_INDICADORES_LOCK = RLock()


def limpar_cache_indicadores_municipais() -> None:
    """Limpa os agregados territoriais em cache (útil após alterar a base in-place)."""
    with _CACHE_INDICADORES_LOCK:
        _CACHE_INDICADORES_MUNICIPAIS.clear()


def preparar_indicadores_municipais(
    dados: dict, disciplina: str
) -> tuple[pd.DataFrame, dict]:
    """Prepara uma vez os indicadores municipais e reutiliza-os nas visualizações.

    A chave usa a identidade de ``dados['desempenho']`` e a disciplina. O cache
    mantém apenas os agregados municipais (pequenos) e uma referência fraca à
    base de origem; assim, não prolonga a vida de DataFrames de UF/referências
    que já foram descartados. A base preparada é considerada somente-leitura.
    """
    desempenho = dados.get("desempenho")
    if not isinstance(desempenho, pd.DataFrame):
        return pd.DataFrame(), {}

    chave = (id(desempenho), str(disciplina))
    with _CACHE_INDICADORES_LOCK:
        expiradas = [
            k for k, (origem_ref, _, _) in _CACHE_INDICADORES_MUNICIPAIS.items()
            if origem_ref() is None
        ]
        for k in expiradas:
            _CACHE_INDICADORES_MUNICIPAIS.pop(k, None)

        entrada = _CACHE_INDICADORES_MUNICIPAIS.get(chave)
        if entrada is not None and entrada[0]() is desempenho:
            _CACHE_INDICADORES_MUNICIPAIS.move_to_end(chave)
            return entrada[1], entrada[2]
        if entrada is not None:
            _CACHE_INDICADORES_MUNICIPAIS.pop(chave, None)

    # O cálculo é feito fora do lock para não bloquear outras disciplinas.
    base, periodos = _calcular_indicadores_municipais(dados, disciplina)

    with _CACHE_INDICADORES_LOCK:
        # Outra requisição pode ter preenchido a mesma chave enquanto calculávamos.
        entrada = _CACHE_INDICADORES_MUNICIPAIS.get(chave)
        if entrada is not None and entrada[0]() is desempenho:
            _CACHE_INDICADORES_MUNICIPAIS.move_to_end(chave)
            return entrada[1], entrada[2]

        _CACHE_INDICADORES_MUNICIPAIS[chave] = (weakref.ref(desempenho), base, periodos)
        _CACHE_INDICADORES_MUNICIPAIS.move_to_end(chave)
        while len(_CACHE_INDICADORES_MUNICIPAIS) > _CACHE_INDICADORES_MAX:
            _CACHE_INDICADORES_MUNICIPAIS.popitem(last=False)

    return base, periodos


def _preparar_indicadores_municipais(
    dados: dict, disciplina: str
) -> tuple[pd.DataFrame, dict]:
    """Compatibilidade com chamadas anteriores; agora utiliza cache limitado."""
    return preparar_indicadores_municipais(dados, disciplina)


# Cache geográfico de uma única UF. A referência ao GeoJSON original é mantida
# junto do índice para impedir colisões de id() e evitar cópias das geometrias.
_CACHE_GEOMETRIA_M2: OrderedDict[
    int,
    tuple[
        dict,
        dict[str, dict],
        tuple[str, ...],
        tuple[float, float, float, float],
        tuple[float, float],
        tuple[float, float],
    ],
] = OrderedDict()
_CACHE_GEOMETRIA_M2_LOCK = RLock()


def limpar_caches_modulo2() -> None:
    """Libera os caches auxiliares do Módulo 2 ao sair da Página 03."""
    limpar_cache_indicadores_municipais()
    with _CACHE_GEOMETRIA_M2_LOCK:
        _CACHE_GEOMETRIA_M2.clear()


def _normalizar_codigo_municipal(valor) -> str:
    if pd.isna(valor):
        return ""
    codigo = str(valor).strip()
    if codigo.endswith(".0"):
        codigo = codigo[:-2]
    return codigo.zfill(7) if codigo else ""


def _iterar_coordenadas_geojson(objeto):
    """Percorre coordenadas GeoJSON sem materializar uma lista intermediária."""
    if not isinstance(objeto, (list, tuple)):
        return
    if (
        len(objeto) >= 2
        and isinstance(objeto[0], numbers.Real)
        and isinstance(objeto[1], numbers.Real)
    ):
        yield float(objeto[0]), float(objeto[1])
        return
    for item in objeto:
        yield from _iterar_coordenadas_geojson(item)


def _resolver_bbox_geojson(geojson: dict) -> tuple[float, float, float, float]:
    """Obtém bbox do metadado GeoJSON; calcula uma vez como fallback legado."""
    bbox = geojson.get("bbox") if isinstance(geojson, dict) else None
    if isinstance(bbox, (list, tuple)) and len(bbox) >= 4:
        valores = (float(bbox[0]), float(bbox[1]), float(bbox[-2]), float(bbox[-1]))
        if all(math.isfinite(v) for v in valores):
            return valores

    min_lon = min_lat = math.inf
    max_lon = max_lat = -math.inf
    for feature in geojson.get("features", []):
        geometry = feature.get("geometry") or {}
        for lon, lat in _iterar_coordenadas_geojson(geometry.get("coordinates", [])):
            if math.isfinite(lon) and math.isfinite(lat):
                min_lon = min(min_lon, lon)
                max_lon = max(max_lon, lon)
                min_lat = min(min_lat, lat)
                max_lat = max(max_lat, lat)
    bounds = (min_lon, min_lat, max_lon, max_lat)
    if not all(math.isfinite(v) for v in bounds):
        raise ValueError("GeoJSON municipal sem limites geográficos válidos.")
    return bounds


def _obter_cache_geometria_m2(geojson: dict):
    """Retorna índice de feições e ranges do mapa, sem recalcular bbox por figura."""
    chave = id(geojson)
    with _CACHE_GEOMETRIA_M2_LOCK:
        entrada = _CACHE_GEOMETRIA_M2.get(chave)
        if entrada is not None and entrada[0] is geojson:
            _CACHE_GEOMETRIA_M2.move_to_end(chave)
            return entrada[1:]

        por_codigo: dict[str, dict] = {}
        codigos: list[str] = []
        for feature in geojson.get("features", []):
            propriedades = feature.get("properties") or {}
            codigo = _normalizar_codigo_municipal(
                propriedades.get("codigo_municipio", feature.get("id"))
            )
            if not codigo:
                continue
            if codigo in por_codigo:
                raise ValueError(f"GeoJSON contém código municipal duplicado: {codigo}.")
            por_codigo[codigo] = feature
            codigos.append(codigo)

        if not codigos:
            raise ValueError("GeoJSON municipal não contém códigos de município válidos.")

        min_lon, min_lat, max_lon, max_lat = _resolver_bbox_geojson(geojson)
        lon_pad = max((max_lon - min_lon) * 0.035, 0.01)
        lat_pad = max((max_lat - min_lat) * 0.035, 0.01)
        lon_range = (min_lon - lon_pad, max_lon + lon_pad)
        lat_range = (min_lat - lat_pad, max_lat + lat_pad)

        _CACHE_GEOMETRIA_M2.clear()
        _CACHE_GEOMETRIA_M2[chave] = (
            geojson,
            por_codigo,
            tuple(codigos),
            (min_lon, min_lat, max_lon, max_lat),
            lon_range,
            lat_range,
        )
        return _CACHE_GEOMETRIA_M2[chave][1:]


def _colecao_geojson_com_subset(geojson: dict, features: list[dict]) -> dict:
    """Cria novo FeatureCollection, compartilhando referências das geometrias."""
    colecao = {chave: valor for chave, valor in geojson.items() if chave != "features"}
    colecao["features"] = features
    return colecao


def criar_figura_mapa(
    dados: dict, ano: int, disciplina: str, indicador: str = "historica",
    *, preparado: tuple[pd.DataFrame, dict] | None = None,
) -> go.Figure:
    del ano  # O Módulo 2 compara períodos; o ano global não altera suas janelas.
    indicador = indicador if indicador in INDICADORES_TERRITORIAIS else "historica"
    geojson = dados.get("geojson")
    if not geojson:
        return figura_vazia("Malha municipal não disponível para esta execução.", 430)
    base, periodos = (
        preparado if preparado is not None
        else preparar_indicadores_municipais(dados, disciplina)
    )
    coluna = {"historica": "media_historica", "ultimos4": "media_ultimos4", "evolucao": "variacao_pct"}[indicador]
    if base.empty or coluna not in base:
        return figura_vazia("Não há médias municipais elegíveis para a disciplina selecionada.", 430)
    base = base.dropna(subset=[coluna]).copy()
    base["codigo_municipio"] = base["CO_MUNICIPIO_TERRITORIO"].map(
        _normalizar_codigo_municipal
    )
    base = base.loc[base["codigo_municipio"].ne("")].drop_duplicates("codigo_municipio")
    if base.empty:
        return figura_vazia("Não há valores suficientes para compor o mapa.", 430)

    por_codigo, geojson_codes, _bounds, lon_range, lat_range = _obter_cache_geometria_m2(geojson)
    base = base.loc[base["codigo_municipio"].isin(por_codigo)].copy()
    if base.empty:
        return figura_vazia("Os municípios com dados não correspondem à malha geográfica.", 430)

    codigos_com_dados = set(base["codigo_municipio"].tolist())
    features_com_dados = [
        por_codigo[codigo] for codigo in geojson_codes if codigo in codigos_com_dados
    ]
    features_sem_dados = [
        por_codigo[codigo] for codigo in geojson_codes if codigo not in codigos_com_dados
    ]
    geojson_com_dados = _colecao_geojson_com_subset(geojson, features_com_dados)
    geojson_sem_dados = _colecao_geojson_com_subset(geojson, features_sem_dados)
    codigos_sem_dados = [
        codigo for codigo in geojson_codes if codigo not in codigos_com_dados
    ]
    if indicador == "evolucao":
        max_abs = max(float(base[coluna].abs().max()), 1.0)
        zmin, zmax = -max_abs, max_abs
        colorbar_title = "Variação (%)"
        hover = (
            "<b>%{customdata[0]}</b><br>Variação: %{z:+.1f}%"
            "<br>Variação em pontos: %{customdata[3]:+.1f}"
            "<br>Média inicial: %{customdata[4]:.1f} | final: %{customdata[5]:.1f}<extra></extra>"
        )
        custom_cols = ["NO_MUNICIPIO_TERRITORIO", "n_participantes_evolucao", "n_validos", "variacao_pontos", "media_inicial", "media_final"]
    else:
        valores = base[coluna]
        zmin, zmax = float(valores.min()), float(valores.max())
        if zmax <= zmin:
            zmax = zmin + 1
        colorbar_title = "Nota média"
        hover = "<b>%{customdata[0]}</b><br>Nota média: %{z:.1f}<br>Participações: %{customdata[1]:,.0f}<extra></extra>"
        custom_cols = ["NO_MUNICIPIO_TERRITORIO", "n_participantes_hist" if indicador == "historica" else "n_participantes_rec", "n_validos"]

    fig = go.Figure()
    # As feições são particionadas em conjuntos disjuntos. Cada geometria aparece
    # em apenas um trace; os objetos Feature originais são compartilhados em
    # memória, sem deepcopy das coordenadas.
    if features_sem_dados:
        fig.add_trace(go.Choropleth(
            geojson=geojson_sem_dados,
            locations=codigos_sem_dados,
            z=[0] * len(codigos_sem_dados),
            featureidkey="properties.codigo_municipio",
            colorscale=[[0, COR_SEM_DADOS], [1, COR_SEM_DADOS]],
            zmin=0, zmax=1, showscale=False,
            marker={"line": {"color": "#ffffff", "width": .6}},
            hoverinfo="skip",
            name="Municípios sem dados",
        ))
    fig.add_trace(go.Choropleth(
        geojson=geojson_com_dados,
        locations=base["codigo_municipio"], z=base[coluna],
        featureidkey="properties.codigo_municipio", colorscale=_ESCALAS[indicador],
        marker={"line": {"color": "#ffffff", "width": .6}},
        colorbar={"title": {"text": colorbar_title, "side": "top"}, "thickness": 13, "len": .76, "outlinewidth": 0},
        customdata=base[custom_cols].to_numpy(), hovertemplate=hover,
        zmin=zmin, zmax=zmax,
    ))
    fig.update_geos(
        fitbounds=False,
        lonaxis_range=list(lon_range),
        lataxis_range=list(lat_range),
        visible=False,
        bgcolor="#ffffff",
        showcountries=False,
        showcoastlines=False,
    )
    fig.update_layout(
        template="plotly_white", height=430, margin={"l": 0, "r": 0, "t": 10, "b": 0},
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
        font={"family": "Arial, sans-serif", "color": COR_TEXTO},
    )
    return fig


def criar_tabela_ranking(
    dados: dict, ano: int, disciplina: str, indicador: str = "historica",
    *, preparado: tuple[pd.DataFrame, dict] | None = None,
):
    del ano
    indicador = indicador if indicador in INDICADORES_TERRITORIAIS else "historica"
    base, periodos = (
        preparado if preparado is not None
        else preparar_indicadores_municipais(dados, disciplina)
    )
    if base.empty:
        return html.Div("Sem municípios elegíveis no período selecionado.", className="p3-sem-dados")

    if indicador == "historica":
        coluna, coluna_n, unidade = "media_historica", "n_participantes_hist", "nota média"
        ordenado = base.dropna(subset=[coluna]).sort_values(coluna, ascending=False).head(5).copy()
        periodo = periodos["historica"]
    elif indicador == "ultimos4":
        coluna, coluna_n, unidade = "media_ultimos4", "n_participantes_rec", "nota média"
        ordenado = base.dropna(subset=[coluna]).sort_values(coluna, ascending=False).head(5).copy()
        periodo = periodos["ultimos4"]
    else:
        coluna, coluna_n, unidade = "variacao_pct", "n_participantes_evolucao", "evolução percentual"
        ordenado = base.dropna(subset=[coluna, "variacao_pontos"]).sort_values(coluna, ascending=False).head(5).copy()
        periodo = periodos["evolucao"]

    if ordenado.empty:
        return html.Div("Sem municípios elegíveis para este indicador.", className="p3-sem-dados")
    max_valor = max(float(ordenado[coluna].abs().max()), 1e-9)
    linhas = []
    for pos, row in enumerate(ordenado.itertuples(index=False), start=1):
        valor = float(getattr(row, coluna))
        largura = max(2.0, abs(valor) / max_valor * 100)
        if indicador == "evolucao":
            cor = _CORES_RANKING["evolucao_positiva"] if valor >= 0 else _CORES_RANKING["evolucao_negativa"]
            valor_principal = f"{valor:+.1f}%".replace(".", ",")
            detalhe = f"{float(row.variacao_pontos):+.1f} pts".replace(".", ",")
        else:
            cor = _CORES_RANKING[indicador]
            valor_principal = fmt_num(valor)
            detalhe = f"{fmt_int(getattr(row, coluna_n))} participações"
        linhas.append(html.Div([
            html.Div([
                html.Span(f"{pos}. {str(row.NO_MUNICIPIO_TERRITORIO).title()}", className="p3-rank-nome"),
                html.Span(valor_principal, className="p3-rank-valor", style={"color": cor}),
            ], className="p3-rank-cabecalho"),
            html.Div(html.Div(className="p3-rank-preenchimento", style={"width": f"{largura:.1f}%", "backgroundColor": cor}), className="p3-rank-trilho"),
            html.Div([
                html.Span(detalhe, className="p3-rank-detalhe"),
                html.Span(f"{fmt_int(getattr(row, coluna_n))} participações" if indicador == "evolucao" else "", className="p3-rank-participacoes"),
            ], className="p3-rank-rodape"),
        ], className="p3-rank-item"))
    return html.Div(linhas, className="p3-ranking-barras")



def rotulo_periodo_ranking(
    dados: dict, disciplina: str, indicador: str,
    *, preparado: tuple[pd.DataFrame, dict] | None = None,
) -> str:
    indicador = indicador if indicador in INDICADORES_TERRITORIAIS else "historica"
    _, periodos = (
        preparado if preparado is not None
        else preparar_indicadores_municipais(dados, disciplina)
    )
    if not periodos:
        return "Sem período disponível"
    if indicador == "historica":
        return f"Maiores médias municipais · {periodos['historica']}"
    if indicador == "ultimos4":
        return f"Maiores médias municipais · {periodos['ultimos4']}"
    return f"Maiores evoluções percentuais · {periodos['evolucao']}"


def criar_layout_modulo2(dados: dict, ano: int, disciplina: str):
    indicador_inicial = "historica"
    preparado = preparar_indicadores_municipais(dados, disciplina)
    subtitulo = rotulo_periodo_ranking(
        dados, disciplina, indicador_inicial, preparado=preparado
    )

    controle = html.Div([
        html.Div("Indicador territorial", className="p3-label"),
        dcc.RadioItems(
            id="p3-indicador-territorial",
            options=[{"label": rotulo, "value": chave} for chave, rotulo in INDICADORES_TERRITORIAIS.items()],
            value=indicador_inicial,
            inline=True,
            className="p3-indicadores-territoriais",
        ),
    ], className="p3-m2-controle")

    mapa = html.Div([
        html.Div(INDICADORES_TERRITORIAIS[indicador_inicial], id="p3-mapa-titulo", className="p3-grafico-titulo2"),
        graph(
            "p3-mapa-desempenho",
            criar_figura_mapa(
                dados, ano, disciplina, indicador_inicial, preparado=preparado
            ),
            430,
            # O mapa mantém o enquadramento; hover continua habilitado.
            config={"scrollZoom": False, "doubleClick": False},
        ),
        html.Div(
            "Municípios elegíveis com mais de 100 participantes por edição. As médias são ponderadas pelo número de notas válidas.",
            className="p3-legenda-textual",
        ),
    ], className="content-card p3-card p3-mapa-card")

    ranking = html.Div([
        html.Div("Ranking municipal · Top 5", className="p3-grafico-titulo2"),
        html.Div(subtitulo, id="p3-ranking-subtitulo", className="p3-ranking-subtitulo"),
        html.Div(
            criar_tabela_ranking(
                dados, ano, disciplina, indicador_inicial, preparado=preparado
            ),
            id="p3-tabela-ranking",
        ),
    ], className="content-card p3-card p3-ranking-card")

    return secao(
        "02", "Distribuição territorial do desempenho",
        "Como o desempenho se distribui entre os municípios ao longo do período analisado?",
        html.Div([
            controle,
            html.Div(
                [mapa, ranking],
                className="p3-m2-grid",
                # Mantém as duas colunas no desktop mesmo se outra folha CSS
                # sobrescrever acidentalmente a regra da classe.
                style={
                    "display": "grid",
                    "gridTemplateColumns": "minmax(0, 1.15fr) minmax(350px, .85fr)",
                    "gap": "12px",
                    "alignItems": "stretch",
                    "width": "100%",
                },
            ),
            nota(
                "As médias são ponderadas pelo número de notas válidas. A evolução compara a média dos quatro primeiros anos disponíveis com a média dos quatro últimos anos disponíveis; o ranking é ordenado pela variação percentual e também informa a diferença absoluta em pontos. A elegibilidade exige mais de 100 participantes por município e edição.",
                "Critério de leitura",
            ),
        ], className="p3-modulo-corpo"),
    )
