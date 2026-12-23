"""Componentes visuais compartilhados pela Página 03."""
from __future__ import annotations

import math
import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

from dash_utils.cores import CORES_DISCIPLINAS, CORES_NEUTRAS

COR_TEXTO = CORES_NEUTRAS.get("Texto", "#333333")
COR_GRADE = CORES_NEUTRAS.get("Grade", "#E5E7EB")
COR_FUNDO = CORES_NEUTRAS.get("Fundo", "#FFFFFF")
COR_SEM_DADOS = CORES_NEUTRAS.get("Sem dados", "#D9DDE3")
PALETA_SERIES = {
    "CH": CORES_DISCIPLINAS.get("CH", "#0072B2"),
    "CN": CORES_DISCIPLINAS.get("CN", "#009E73"),
    "LC": CORES_DISCIPLINAS.get("LC", "#56B4E9"),
    "MT": CORES_DISCIPLINAS.get("MT", "#FFA600"),
    "REDACAO": CORES_DISCIPLINAS.get("Redação", "#7A5195"),
}


def fmt_num(valor, casas: int = 1) -> str:
    try:
        if valor is None or pd.isna(valor) or not math.isfinite(float(valor)):
            return "—"
        return f"{float(valor):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "—"


def fmt_int(valor) -> str:
    try:
        if valor is None or pd.isna(valor):
            return "—"
        return f"{int(round(float(valor))):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "—"


def fmt_pct(valor, casas: int = 1, sinal: bool = False) -> str:
    try:
        if valor is None or pd.isna(valor) or not math.isfinite(float(valor)):
            return "—"
        prefixo = "+" if sinal and float(valor) > 0 else ""
        return f"{prefixo}{fmt_num(valor, casas)}%"
    except (TypeError, ValueError):
        return "—"


def cartao_kpi(titulo: str, valor: str, descricao: str = "") -> html.Div:
    return html.Div(
        [
            html.P(titulo, className="kpi-titulo"),
            html.Div(valor, className="kpi-valor"),
            html.P(descricao, className="kpi-descricao"),
        ],
        className="kpi-card",
    )


def nota(texto: str, titulo: str | None = None, class_name: str = "p3-nota") -> html.Div:
    filhos = []
    if titulo:
        filhos.append(html.Strong(titulo))
    filhos.append(html.P(texto))
    return html.Div(filhos, className=class_name)


def figura_vazia(mensagem: str, altura: int = 360) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=mensagem, x=.5, y=.5, xref="paper", yref="paper",
        showarrow=False, font={"size": 13, "color": "#64748b"},
        align="center",
    )
    fig.update_layout(
        template="plotly_white", height=altura,
        margin={"l": 18, "r": 18, "t": 22, "b": 26},
        paper_bgcolor=COR_FUNDO, plot_bgcolor=COR_FUNDO,
        xaxis={"visible": False}, yaxis={"visible": False},
        font={"family": "Arial, sans-serif", "color": COR_TEXTO},
    )
    return fig


def padronizar_figura(fig: go.Figure, altura: int = 380, legenda: bool = True) -> go.Figure:
    fig.update_layout(
        template="plotly_white", height=altura,
        margin={"l": 42, "r": 20, "t": 24, "b": 42},
        paper_bgcolor=COR_FUNDO, plot_bgcolor=COR_FUNDO,
        font={"family": "Arial, sans-serif", "color": COR_TEXTO, "size": 11},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
        showlegend=legenda,
        hoverlabel={"bgcolor": "#ffffff", "bordercolor": COR_GRADE, "font": {"color": COR_TEXTO}},
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=COR_GRADE, tickfont={"color": COR_TEXTO})
    fig.update_yaxes(showgrid=True, gridcolor=COR_GRADE, zeroline=False, tickfont={"color": COR_TEXTO})
    return fig


def secao(numero: str, titulo: str, subtitulo: str, corpo) -> html.Section:
    return html.Section(
        [
            html.Div(
                [
                    html.Div(numero, className="p3-numero-secao"),
                    html.Div(
                        [html.H2(titulo), html.P(subtitulo)],
                        className="section-heading",
                    ),
                ],
                className="p3-cabecalho-secao",
            ),
            corpo,
        ],
        className="module-section p3-module-section",
    )


def cabecalho_grafico(titulo: str, subtitulo: str | None = None):
    filhos = [html.Div(titulo, className="p3-grafico-titulo")]
    if subtitulo:
        filhos.append(html.Div(subtitulo, className="p3-grafico-subtitulo"))
    return html.Div(filhos, className="p3-grafico-cabecalho")


def tabela_simples(colunas: list[tuple[str, str]], linhas: list[list[str]], class_name: str = "p3-tabela"):
    """Tabela enxuta em HTML para manter o padrão visual sem DataTable pesado."""
    return html.Div(
        html.Table(
            [
                html.Thead(html.Tr([html.Th(titulo) for _, titulo in colunas])),
                html.Tbody([
                    html.Tr([html.Td(valor) for valor in linha]) for linha in linhas
                ]),
            ],
            className=class_name,
        ),
        className="p3-tabela-wrap",
    )


def seletor_rotulado(rotulo: str, componente, class_name: str = "p3-controle-local"):
    return html.Div(
        [html.Label(rotulo, className="p3-label"), componente],
        className=class_name,
    )


def graph(
    identificador: str,
    figura: go.Figure,
    altura: int | None = None,
    *,
    config: dict | None = None,
):
    """Cria um Graph com configuração padrão e opções específicas por visualização.

    ``config`` é mesclado aos padrões. Assim, uma visualização pode desativar
    interações como zoom sem alterar o comportamento dos demais gráficos.
    """
    estilo = {"width": "100%"}
    if altura:
        estilo["height"] = f"{altura}px"

    configuracao = {"responsive": True, "displayModeBar": False}
    if config:
        configuracao.update(config)

    return dcc.Graph(
        id=identificador,
        figure=figura,
        config=configuracao,
        animate=False,
        style=estilo,
    )
