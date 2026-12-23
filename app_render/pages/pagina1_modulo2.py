# update: 21/12/2026 - 11:33 (UTC-3)
"""Módulo 2 da Página 1 — distribuição territorial da participação."""

from __future__ import annotations


import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

from dash_utils.cores import CORES_NEUTRAS, CORES_REDE
from dash_utils.territorio import (
    METRICAS_MAPA,
    calcular_resumo_territorial,
    preparar_mapa_municipal,
)
from dash_utils.ufs import nome_uf
from pages.pagina1_componentes import (
    criar_cartao_kpi as _cartao,
    formatar_inteiro as _inteiro,
    formatar_percentual as _percentual,
)

_COR_TEXTO = CORES_NEUTRAS["Texto"]
_COR_GRADE = CORES_NEUTRAS["Grade"]
_COR_FUNDO = CORES_NEUTRAS["Fundo"]
_COR_SEM_DADOS = CORES_NEUTRAS["Sem dados"]
_COR_DESTAQUE = CORES_REDE["Pública"]

# Escala sequencial provisória. Poderá ser centralizada em cores.py quando
# forem definidas as escalas numéricas gerais do dashboard.
_ESCALA_AZUL = [
    [0.00, "#EDF3F8"],
    [0.25, "#C8D9E8"],
    [0.50, "#8FB3D1"],
    [0.75, "#5C88B2"],
    [1.00, _COR_DESTAQUE],
]






def _limites_geojson(geojson: dict) -> tuple[float, float, float, float]:
    """Retorna os limites (lon_min, lon_max, lat_min, lat_max) do GeoJSON."""
    lon_min = lat_min = float("inf")
    lon_max = lat_max = float("-inf")

    def visitar(coordenadas) -> None:
        nonlocal lon_min, lon_max, lat_min, lat_max
        if not isinstance(coordenadas, (list, tuple)):
            return

        if (
            len(coordenadas) >= 2
            and isinstance(coordenadas[0], (int, float))
            and isinstance(coordenadas[1], (int, float))
        ):
            lon, lat = float(coordenadas[0]), float(coordenadas[1])
            lon_min = min(lon_min, lon)
            lon_max = max(lon_max, lon)
            lat_min = min(lat_min, lat)
            lat_max = max(lat_max, lat)
            return

        for item in coordenadas:
            visitar(item)

    for feature in geojson.get("features", []):
        geometria = feature.get("geometry") or {}
        visitar(geometria.get("coordinates", []))

    limites = (lon_min, lon_max, lat_min, lat_max)
    if not all(pd.notna(valor) and abs(valor) != float("inf") for valor in limites):
        raise ValueError("Não foi possível determinar a extensão geográfica do GeoJSON.")
    if lon_min >= lon_max or lat_min >= lat_max:
        raise ValueError("A extensão geográfica do GeoJSON é inválida.")

    return limites




def criar_figura_mapa(
    mapa: pd.DataFrame,
    geojson: dict,
    metrica: str = "participantes",
    uf: str = "PA",
    ano: int | None = None,
    limite_superior: float | None = None,
) -> go.Figure:
    """Cria o mapa coroplético da participação municipal."""
    if metrica not in METRICAS_MAPA:
        raise ValueError(f"Métrica de mapa inválida: {metrica!r}")

    coluna_valor = metrica
    unidade = "Participantes" if metrica == "participantes" else "% do total da UF"
    ano_titulo = int(ano if ano is not None else mapa["ano"].iloc[0])
    contexto_colorbar = f"{unidade}<br>{nome_uf(uf)} · {ano_titulo}"
    dados_validos = mapa.dropna(subset=[coluna_valor]).copy()
    fig = go.Figure()

    # Camada de fundo: mantém todos os municípios visíveis, inclusive os sem
    # registros no ano selecionado. Ausência de dado não é representada como zero.
    fig.add_trace(go.Choropleth(
        geojson=geojson,
        locations=mapa["codigo_municipio"],
        z=[0] * len(mapa),
        featureidkey="properties.codigo_municipio",
        colorscale=[[0, _COR_SEM_DADOS], [1, _COR_SEM_DADOS]],
        zmin=0,
        zmax=1,
        showscale=False,
        marker_line_color=_COR_FUNDO,
        marker_line_width=0.7,
        hoverinfo="skip",
        showlegend=False,
    ))

    if not dados_validos.empty:
        zmax = float(limite_superior) if limite_superior is not None else float(
            dados_validos[coluna_valor].max()
        )
        if zmax <= 0:
            zmax = 1.0
        customdata = dados_validos[["NM_MUN", "participantes", "participacao_percentual"]].values
        fig.add_trace(go.Choropleth(
            geojson=geojson,
            locations=dados_validos["codigo_municipio"],
            z=dados_validos[coluna_valor],
            featureidkey="properties.codigo_municipio",
            colorscale=_ESCALA_AZUL,
            zmin=0,
            zmax=zmax,
            marker_line_color=_COR_FUNDO,
            marker_line_width=0.7,
            colorbar={
                "title": {"text": contexto_colorbar, "side": "top"},
                "thickness": 14,
                "len": 0.72,
            },
            customdata=customdata,
            hovertemplate=(
                "<b>%{customdata[0]}</b>"
                "<br>Participantes: %{customdata[1]:,.0f}"
                "<br>Participação no total: %{customdata[2]:.2f}%"
                "<extra></extra>"
            ),
            showscale=True,
        ))
    else:
        fig.add_annotation(
            text="Não há registros municipais para o ano selecionado.",
            x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
        )

    lon_min, lon_max, lat_min, lat_max = _limites_geojson(geojson)

    # Enquadra a extensão real da malha. A escala 1 é o maior zoom que cabe
    # nos intervalos informados; uma pequena margem evita cortar os extremos.
    margem_lon = (lon_max - lon_min) * 0.02
    margem_lat = (lat_max - lat_min) * 0.02
    centro = {
        "lon": (lon_min + lon_max) / 2,
        "lat": (lat_min + lat_max) / 2,
    }
    fig.update_geos(
        fitbounds=False,
        center=centro,
        lonaxis_range=[lon_min - margem_lon, lon_max + margem_lon],
        lataxis_range=[lat_min - margem_lat, lat_max + margem_lat],
        projection_scale=1.0,
        visible=False,
        bgcolor=_COR_FUNDO,
    )
    fig.update_layout(
        template="plotly_white",
        height=560,
        margin={"l": 0, "r": 8, "t": 12, "b": 0},
        paper_bgcolor=_COR_FUNDO,
        plot_bgcolor=_COR_FUNDO,
        font={"family": "Arial, sans-serif", "color": _COR_TEXTO},
    )
    return fig


def criar_figura_ranking(mapa: pd.DataFrame) -> go.Figure:
    """Cria ranking dos dez municípios com maior número de participantes."""
    top = (
        mapa.dropna(subset=["participantes"])
        .nlargest(10, "participantes")
        .sort_values("participantes", ascending=False)
        .copy()
    )
    fig = go.Figure()
    if top.empty:
        fig.add_annotation(
            text="Sem registros para o ano selecionado.",
            x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
        )
    else:
        textos = [
            f"{_inteiro(row.participantes)} · {_percentual(row.participacao_percentual)}"
            for row in top.itertuples()
        ]
        fig.add_trace(go.Bar(
            x=top["participantes"],
            y=top["NM_MUN"],
            orientation="h",
            marker={"color": _COR_DESTAQUE},
            text=textos,
            textposition="outside",
            cliponaxis=False,
            customdata=top[["participacao_percentual"]].values,
            hovertemplate=(
                "<b>%{y}</b><br>Participantes: %{x:,.0f}"
                "<br>Participação no total: %{customdata[0]:.2f}%<extra></extra>"
            ),
        ))
    fig.update_layout(
        template="plotly_white",
        height=560,
        margin={"l": 8, "r": 42, "t": 12, "b": 42},
        paper_bgcolor=_COR_FUNDO,
        plot_bgcolor=_COR_FUNDO,
        showlegend=False,
        xaxis={
            "title": "Participantes",
            "rangemode": "tozero",
            "gridcolor": _COR_GRADE,
            "tickformat": ",.0f",
            "zeroline": False,
        },
        yaxis={"title": None, "autorange": "reversed"},
        font={"family": "Arial, sans-serif", "color": _COR_TEXTO},
    )
    return fig




def atualizar_visualizacoes(
    base: pd.DataFrame,
    malha: pd.DataFrame,
    geojson: dict,
    uf: str,
    ano: int,
    metrica: str,
):
    """Prepara os indicadores e figuras para um ano/métrica selecionados."""
    mapa = preparar_mapa_municipal(base, malha, ano)
    resumo = calcular_resumo_territorial(mapa)

    # Usa o máximo de todo o período para manter a mesma escala de cores ao
    # alternar anos. Assim, uma cor conserva o mesmo significado temporal.
    if metrica == "participantes":
        limite_superior = float(pd.to_numeric(base["participantes"], errors="coerce").max())
    elif metrica == "participacao_percentual":
        totais_anuais = base.groupby("ano")["participantes"].transform("sum")
        percentuais = pd.to_numeric(base["participantes"], errors="coerce").div(
            totais_anuais.where(totais_anuais.gt(0))
        ) * 100
        limite_superior = float(percentuais.max())
    else:
        raise ValueError(f"Métrica de mapa inválida: {metrica!r}")

    cobertura_valor = (
        f"{resumo['municipios_com_registro']} / {resumo['total_municipios_malha']}"
    )
    cobertura_desc = (
        f"{_percentual(resumo['cobertura_percentual'])} da malha municipal"
    )
    top1_nome = resumo["municipio_maior_participacao"] or "—"
    top1_valor = _percentual(resumo["percentual_maior_municipio"])
    top10_valor = _percentual(resumo["percentual_top10"])

    cartoes = [
        _cartao("Municípios com registros", cobertura_valor, cobertura_desc),
        _cartao("Maior participação municipal", top1_valor, top1_nome),
        _cartao("Participação dos 10 maiores", top10_valor, "Do total de participantes no ano"),
    ]
    return (
        cartoes,
        criar_figura_mapa(
            mapa, geojson, metrica=metrica, uf=uf, ano=ano,
            limite_superior=limite_superior,
        ),
        criar_figura_ranking(mapa),
    )


# update: 21/12/2026 - 11:30 (UTC-3)
def criar_layout_modulo2(
    base: pd.DataFrame,
    malha: pd.DataFrame,
    geojson: dict,
    uf: str,
    referencia: str,
):
    """Módulo 2 — distribuição territorial: KPIs, mapa, ranking e interpretação."""
    if base.empty:
        raise ValueError("A base municipal de participação está vazia.")

    anos = sorted(
        pd.to_numeric(base["ano"], errors="coerce").dropna().astype(int).unique()
    )
    if not anos:
        raise ValueError("Não há anos disponíveis para a distribuição municipal.")

    ano_inicial = int(anos[-1])
    cartoes, figura_mapa, figura_ranking = atualizar_visualizacoes(
        base, malha, geojson, uf, ano_inicial, "participantes"
    )
    referencia_texto = (
        "município da escola"
        if referencia == "ESC"
        else "local de aplicação da prova"
    )

    return html.Section(
        [
            html.Div(
                [
                    html.Span("02", className="p1-module-section-number"),
                    html.Div(
                        [
                            html.H2("Distribuição territorial da participação"),
                            html.P(
                                f"{nome_uf(uf)} · referência territorial: {referencia_texto}"
                            ),
                        ],
                        className="p1-module-section-heading-text",
                    ),
                ],
                className="p1-module-section-heading",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Label(
                                "Indicador exibido no mapa",
                                htmlFor="p1t-metrica",
                            ),
                            dcc.RadioItems(
                                id="p1t-metrica",
                                options=[
                                    {"label": "Participantes", "value": "participantes"},
                                    {
                                        "label": "% do total estadual",
                                        "value": "participacao_percentual",
                                    },
                                ],
                                value="participantes",
                                inline=True,
                                labelStyle={
                                    "display": "inline-block",
                                    "marginRight": "18px",
                                },
                            ),
                        ],
                        className="dash-control",
                        style={"maxWidth": "520px", "flex": "2 1 360px"},
                    ),
                ],
                className="dash-global-controls p1-m2-controls",
                style={"padding": "0 0 14px", "maxWidth": "none"},
            ),
            html.Div(
                cartoes,
                id="p1t-indicadores",
                className="dash-kpi-grid p1-m2-kpis",
                style={"gridTemplateColumns": "repeat(3, minmax(0, 1fr))"},
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.H2("Distribuição entre municípios"),
                                    html.P(
                                        "O mapa mostra a intensidade da participação; municípios sem registros "
                                        "permanecem identificados como ausência de dado."
                                    ),
                                ],
                                className="dash-section-heading",
                            ),
                            dcc.Loading(
                                dcc.Graph(
                                    id="p1t-mapa",
                                    figure=figura_mapa,
                                    config={
                                        "displayModeBar": False,
                                        "responsive": True,
                                        "scrollZoom": False,
                                    },
                                    style={"height": "560px", "width": "100%"},
                                )
                            ),
                        ],
                        className="dash-content-card p1-m2-visual-card",
                        style={"minWidth": "0"},
                    ),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.H2("Maiores participações"),
                                    html.P(
                                        "Dez municípios com maior número de participantes. "
                                        "Os rótulos também mostram a parcela do total estadual."
                                    ),
                                ],
                                className="dash-section-heading",
                            ),
                            dcc.Loading(
                                dcc.Graph(
                                    id="p1t-ranking",
                                    figure=figura_ranking,
                                    config={
                                        "displayModeBar": False,
                                        "responsive": True,
                                    },
                                    style={"height": "560px", "width": "100%"},
                                )
                            ),
                        ],
                        className="dash-content-card p1-m2-visual-card",
                        style={"minWidth": "0"},
                    ),
                ],
                className="p1-territory-grid",
            ),
            html.Div(
                [
                    html.Strong("Como interpretar esta visualização"),
                    html.P(
                        "A participação percentual de cada município é calculada em relação à soma dos "
                        "participantes registrados nos municípios da UF, no mesmo ano. O ranking é ordenado "
                        "pelo número absoluto de participantes; o percentual aparece como informação complementar."
                    ),
                    html.P(
                        "Municípios sem registro no ano selecionado não são tratados como zero. A cobertura "
                        "histórica varia entre os anos; por isso, comparações territoriais devem considerar "
                        "quantos municípios possuem dados em cada edição. A escala de cores permanece "
                        "fixa para todo o período da UF/referência, permitindo comparar os anos."
                    ),
                ],
                className="dash-method-note p1-m2-interpretation",
            ),
        ],
        className="dash-content-card p1-module p1-module2",
    )
