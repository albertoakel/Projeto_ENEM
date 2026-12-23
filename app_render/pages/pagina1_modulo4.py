"""Módulo 4 da Página 1 — participação por dependência administrativa."""

# update: 21/12/2026 - 11:33 (UTC-3)

from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

from dash_utils.cores import CORES_DEPENDENCIA, CORES_NEUTRAS, CORES_REDE
from pages.pagina1_componentes import (
    formatar_inteiro as _inteiro,
    formatar_percentual as _percentual,
)

_COR_TEXTO = CORES_NEUTRAS["Texto"]
_COR_GRADE = CORES_NEUTRAS["Grade"]
_COR_FUNDO = CORES_NEUTRAS["Fundo"]






def criar_figura_dependencia(
    base: pd.DataFrame,
    agrupamento: str = "redes",
    metrica: str = "percentual",
) -> go.Figure:
    """Cria a série temporal por rede pública/privada ou pelas quatro categorias."""
    if agrupamento not in {"redes", "categorias"}:
        raise ValueError(f"Agrupamento inválido: {agrupamento!r}")
    if metrica not in {"percentual", "participantes"}:
        raise ValueError(f"Métrica inválida: {metrica!r}")

    if agrupamento == "redes":
        series = [
            (
                "n_publica" if metrica == "participantes" else "pct_publica",
                "Rede pública",
                CORES_REDE["Pública"],
            ),
            (
                "n_privada" if metrica == "participantes" else "pct_privada",
                "Rede privada",
                CORES_REDE["Privada"],
            ),
        ]
    else:
        series = [
            (
                nome if metrica == "participantes" else f"pct_{nome}",
                rotulo,
                CORES_DEPENDENCIA[rotulo],
            )
            for nome, rotulo in (
                ("federal", "Federal"),
                ("estadual", "Estadual"),
                ("municipal", "Municipal"),
                ("privada", "Privada"),
            )
        ]

    fig = go.Figure()
    for coluna, rotulo, cor in series:
        if coluna not in base.columns:
            continue
        # O stackgroup empilha as áreas na ordem definida em `series`.
        # Os valores percentuais já usam a soma das categorias classificadas
        # como denominador; os valores absolutos são contagens classificadas.
        rgb = tuple(int(cor[i:i + 2], 16) for i in (1, 3, 5))
        cor_area = f"rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, 0.78)"
        fig.add_trace(
            go.Scatter(
                x=base["ano"],
                y=base[coluna],
                mode="lines",
                name=rotulo,
                stackgroup="composicao",
                connectgaps=False,
                line={"color": cor, "width": 1.2},
                fillcolor=cor_area,
                hovertemplate=(
                    f"<b>%{{x}}</b><br>{rotulo}: "
                    + ("%{y:,.0f}" if metrica == "participantes" else "%{y:.1f}%")
                    + "<extra></extra>"
                ),
            )
        )

    titulo_eixo = "Participantes classificados" if metrica == "participantes" else "Participação entre as dependências classificadas (%)"
    fig.update_layout(
        template="plotly_white",
        height=310,
        margin=dict(l=48, r=18, t=18, b=48),
        hovermode="x unified",
        legend=dict(title="", orientation="h", y=-0.23, x=0),
        font=dict(color=_COR_TEXTO),
        paper_bgcolor=_COR_FUNDO,
        plot_bgcolor=_COR_FUNDO,
    )
    fig.update_xaxes(title="Ano", dtick=2, showgrid=False, zeroline=False)
    fig.update_yaxes(
        title=titulo_eixo,
        showgrid=True,
        gridcolor=_COR_GRADE,
        rangemode="tozero",
        range=[0, 100] if metrica == "percentual" else None,
        tickformat=".0f" if metrica == "percentual" else ",.0f",
    )

    if base["ano"].between(1998, 2000).any():
        fig.add_vrect(
            x0=1997.5,
            x1=2000.5,
            fillcolor="rgba(120,130,140,0.08)",
            line_width=0,
            layer="below",
        )
    if base["ano"].eq(2009).any():
        fig.add_vline(
            x=2008.5,
            line_width=1,
            line_dash="dot",
            line_color=_COR_GRADE,
        )
    return fig


def _resumo_ultima_edicao(base: pd.DataFrame) -> str:
    disponiveis = base.dropna(subset=["pct_publica", "pct_privada"])
    if disponiveis.empty:
        return "Não há informação classificada de dependência administrativa no período disponível."

    linha = disponiveis.sort_values("ano").iloc[-1]
    ano = int(linha["ano"])
    resumo = (
        f"{ano}: rede pública {_percentual(linha['pct_publica'])} e "
        f"rede privada {_percentual(linha['pct_privada'])}, considerando somente "
        "as quatro categorias classificadas."
    )
    if pd.notna(linha.get("n_dependencia_nao_informada")):
        resumo += (
            f" Dependência não informada: "
            f"{_inteiro(linha['n_dependencia_nao_informada'])} registros"
        )
        percentual_nao_informada = linha.get("pct_nao_informada_sobre_participantes")
        if pd.notna(percentual_nao_informada):
            resumo += f" ({_percentual(percentual_nao_informada)} do total de participantes)"
        resumo += "."
    else:
        resumo += " A categoria não informada não está disponível na coluna de origem."
    return resumo


def criar_layout_modulo4(base: pd.DataFrame):
    """Constrói o conteúdo do módulo sem cabeçalho global da página."""
    if base.empty:
        raise ValueError("A base anual de dependência administrativa está vazia.")

    dados_store = json.loads(base.to_json(orient="records"))
    figura = criar_figura_dependencia(base)

    return html.Div(
        [
            html.Div(
                [
                    html.Span("04", className="p1-module-section-number"),
                    html.Div(
                        [
                            html.H2("Participação por dependência administrativa"),
                            html.P("Composição pública e privada ao longo do tempo"),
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
                            html.Label("Agrupamento", htmlFor="p1d-agrupamento"),
                            dcc.RadioItems(
                                id="p1d-agrupamento",
                                options=[
                                    {"label": "Pública e privada", "value": "redes"},
                                    {"label": "Quatro categorias", "value": "categorias"},
                                ],
                                value="redes",
                                inline=True,
                                labelStyle={"display": "inline-block", "marginRight": "12px"},
                            ),
                        ],
                        className="p1-m4-control",
                    ),
                    html.Div(
                        [
                            html.Label("Indicador", htmlFor="p1d-metrica"),
                            dcc.RadioItems(
                                id="p1d-metrica",
                                options=[
                                    {"label": "Percentual", "value": "percentual"},
                                    {"label": "Participantes", "value": "participantes"},
                                ],
                                value="percentual",
                                inline=True,
                                labelStyle={"display": "inline-block", "marginRight": "12px"},
                            ),
                        ],
                        className="p1-m4-control",
                    ),
                ],
                className="p1-m4-controls",
            ),
            dcc.Store(id="p1d-dados", data=dados_store),
            dcc.Graph(
                id="p1d-grafico",
                figure=figura,
                config={"displayModeBar": False, "responsive": True},
                style={"height": "320px"},
            ),
            html.P(_resumo_ultima_edicao(base), className="p1-m4-note"),
            html.P(
                "Os percentuais de Federal, Estadual, Municipal e Privada usam como denominador "
                "a soma das quatro categorias classificadas. A dependência não informada é "
                "mantida separadamente; não é redistribuída entre as redes. A série por categoria "
                "não está disponível em 1998–2000.",
                className="dash-method-note p1-method-note",
            ),
        ],
        className="dash-content-card p1-module p1-module4",
    )
