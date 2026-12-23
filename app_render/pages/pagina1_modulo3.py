"""Módulo 3 da Página 1 — concentração territorial da participação."""

# update: 21/12/2026 - 11:47 (UTC-3)

from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

from dash_utils.cores import CORES_NEUTRAS, CORES_REDE
from dash_utils.territorio import calcular_indicadores_concentracao_municipal
from dash_utils.ufs import nome_uf

_COR_TEXTO = CORES_NEUTRAS["Texto"]
_COR_GRADE = CORES_NEUTRAS["Grade"]
_COR_FUNDO = CORES_NEUTRAS["Fundo"]
_COR_DESTAQUE = CORES_REDE["Pública"]


def criar_figura_concentracao(
    indicadores: pd.DataFrame,
    metrica: str = "hhi",
    uf: str = "PA",
    referencia: str = "ESC",
) -> go.Figure:
    """Cria a série histórica de um indicador de concentração territorial."""
    configuracoes = {
        "hhi": {
            "rotulo": "HHI",
            "eixo": "Índice HHI",
            "formato": ".3f",
            "hover": ".4f",
            "coluna": "hhi",
        },
        "gini": {
            "rotulo": "Gini",
            "eixo": "Coeficiente de Gini",
            "formato": ".2f",
            "hover": ".3f",
            "coluna": "gini",
        },
        "top5_pct": {
            "rotulo": "Top 5",
            "eixo": "Participação dos 5 maiores (%)",
            "formato": ".0f",
            "hover": ".1f",
            "coluna": "top5_pct",
        },
        "top10_pct": {
            "rotulo": "Top 10",
            "eixo": "Participação dos 10 maiores (%)",
            "formato": ".0f",
            "hover": ".1f",
            "coluna": "top10_pct",
        },
    }
    if metrica not in configuracoes:
        raise ValueError(f"Indicador de concentração inválido: {metrica!r}")

    config = configuracoes[metrica]
    coluna = config["coluna"]
    sufixo = "%" if metrica in ("top5_pct", "top10_pct") else ""
    fig = go.Figure()

    dados = indicadores.copy()
    if not dados.empty:
        dados["ano"] = pd.to_numeric(dados["ano"], errors="coerce")
        dados[coluna] = pd.to_numeric(dados[coluna], errors="coerce")
        dados = dados.dropna(subset=["ano"]).sort_values("ano")
        # Inclui anos sem registros como lacunas, sem ligar artificialmente
        # observações de períodos não disponíveis.
        if not dados.empty:
            anos_completos = pd.Index(
                range(int(dados["ano"].min()), int(dados["ano"].max()) + 1),
                name="ano",
            )
            dados = (
                dados.set_index("ano")
                .reindex(anos_completos)
                .reset_index()
            )

    if dados.empty or dados[coluna].notna().sum() == 0:
        fig.add_annotation(
            text="Não há dados suficientes para calcular a concentração no período disponível.",
            x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
        )
    else:
        customdata = dados[["n_municipios", "participantes_total"]].to_numpy()
        fig.add_trace(go.Scatter(
            x=dados["ano"],
            y=dados[coluna],
            mode="lines+markers",
            name=config["rotulo"],
            line={"color": _COR_DESTAQUE, "width": 2.5},
            marker={"color": _COR_DESTAQUE, "size": 7},
            connectgaps=False,
            customdata=customdata,
            hovertemplate=(
                f"<b>Ano %{{x:.0f}}</b><br>{config['rotulo']}: "
                f"%{{y:{config['hover']}}}{sufixo}"
                "<br>Municípios com registro: %{customdata[0]:.0f}"
                "<br>Participantes registrados: %{customdata[1]:,.0f}"
                "<extra></extra>"
            ),
        ))

    titulo_contexto = f"{nome_uf(uf)} · referência {referencia}"
    fig.update_layout(
        template="plotly_white",
        height=390,
        margin={"l": 55, "r": 22, "t": 18, "b": 48},
        paper_bgcolor=_COR_FUNDO,
        plot_bgcolor=_COR_FUNDO,
        showlegend=False,
        title={
            "text": titulo_contexto,
            "x": 0.01,
            "xanchor": "left",
            "font": {"size": 12, "color": "#697586"},
        },
        xaxis={
            "title": "Ano",
            "tickformat": "d",
            "dtick": 2,
            "gridcolor": _COR_GRADE,
            "zeroline": False,
        },
        yaxis={
            "title": config["eixo"],
            "rangemode": "tozero",
            "gridcolor": _COR_GRADE,
            "tickformat": config["formato"],
            "ticksuffix": sufixo,
            "zeroline": False,
        },
        font={"family": "Arial, sans-serif", "color": _COR_TEXTO},
        hoverlabel={"namelength": -1},
    )
    return fig



# update: 21/12/2026 - 11:30 (UTC-3)
def criar_layout_modulo3(
    base: pd.DataFrame,
    uf: str,
    referencia: str,
):
    """Módulo 3 — concentração territorial da participação."""
    if base.empty:
        raise ValueError("A base municipal de participação está vazia.")

    indicadores = calcular_indicadores_concentracao_municipal(base)
    figura_concentracao = criar_figura_concentracao(
        indicadores,
        metrica="hhi",
        uf=uf,
        referencia=referencia,
    )
    dados_concentracao_store = json.loads(
        indicadores.to_json(orient="records")
    )

    return html.Section(
        [
            html.Div(
                [
                    html.Span("03", className="p1-module-section-number"),
                    html.Div(
                        [
                            html.H2("Concentração territorial da participação"),
                            html.P(
                                "Acompanhe como os participantes se distribuem entre os municípios, "
                                "observando a concentração e a desigualdade territorial."
                            ),
                        ],
                        className="p1-module-section-heading-text",
                    ),
                ],
                className="p1-module-section-heading",
            ),
            html.Div(
                [
                    html.Label(
                        "Indicador de concentração",
                        htmlFor="p1t-concentracao-metrica",
                        className="p1-concentration-label",
                    ),
                    dcc.RadioItems(
                        id="p1t-concentracao-metrica",
                        options=[
                            {"label": "HHI", "value": "hhi"},
                            {"label": "Gini", "value": "gini"},
                            {"label": "Top 5", "value": "top5_pct"},
                            {"label": "Top 10", "value": "top10_pct"},
                        ],
                        value="hhi",
                        inline=True,
                        className="p1-concentration-radio",
                        labelStyle={
                            "display": "inline-flex",
                            "alignItems": "center",
                            "marginRight": "18px",
                        },
                    ),
                ],
                className="p1-concentration-controls",
            ),
            dcc.Store(
                id="p1t-concentracao-dados",
                data=dados_concentracao_store,
            ),
            dcc.Loading(
                dcc.Graph(
                    id="p1t-concentracao",
                    figure=figura_concentracao,
                    config={"displayModeBar": False, "responsive": True},
                    style={"height": "390px", "width": "100%"},
                )
            ),
            html.P(
                "O HHI resume a concentração pelas participações municipais; o Gini mede a "
                "desigualdade entre os municípios; Top 5 e Top 10 mostram a parcela reunida pelos "
                "maiores participantes de cada ano. O recorte começa em 2001 para reduzir o efeito "
                "da cobertura limitada entre 1998 e 2000; para referências com início posterior, "
                "utiliza-se o primeiro ano disponível. O tooltip informa quantos municípios têm "
                "registros. A composição do Top 5 e do Top 10 pode variar ao longo da série.",
                className="dash-method-note p1-concentration-note",
            ),
        ],
        className="dash-content-card p1-module p1-module3 p1-concentration-card",
    )
