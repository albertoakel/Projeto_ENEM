"""Módulo 1 — Composição sociodemográfica da Página 2.

Responsabilidade:
    Apresentar a evolução da composição dos participantes por sexo ou faixa
    etária, permitindo alternar a dimensão observada no mesmo gráfico temporal.

Regra de contagem:
    REDACAO é utilizada como referência única para contar participantes,
    evitando duplicidade entre disciplinas.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

from pages.pagina2_dados import ORDEM_FAIXAS, SEXO_MAPA
from pages.pagina2_componentes import _figura_vazia, _layout_figura, _nota, _secao
from dash_utils.cores import CORES_FAIXA_ETARIA


DIMENSOES_COMPOSICAO = {
    "sexo": {
        "titulo": "Evolução da composição por sexo",
        "categorias": ("FEMININO", "MASCULINO"),
    },
    "faixa": {
        "titulo": "Evolução da composição por faixa etária",
        "categorias": tuple(ORDEM_FAIXAS),
    },
}


def _figura_composicao_temporal(dsp: pd.DataFrame, dimensao: str = "sexo") -> go.Figure:
    """Cria composição percentual temporal por sexo ou por faixa etária.

    Os participantes são contados uma única vez por ano usando REDACAO como
    referência. Na visão por faixa etária, os totais de ambos os sexos são
    somados antes do cálculo dos percentuais.
    """
    if dimensao not in DIMENSOES_COMPOSICAO:
        dimensao = "sexo"

    base = dsp.loc[
        dsp["disciplina"].eq("REDACAO")
        & dsp["n_participantes"].notna()
        & dsp["n_participantes"].ge(0)
    ].copy()

    if dimensao == "sexo":
        base = base.loc[base["sexo"].isin(SEXO_MAPA)]
        chaves = ["ano", "sexo"]
        coluna_categoria = "sexo"
        categorias = DIMENSOES_COMPOSICAO[dimensao]["categorias"]
        metadados = {
            codigo: (SEXO_MAPA[codigo][0], SEXO_MAPA[codigo][1])
            for codigo in categorias
        }
    else:
        base = base.loc[base["faixa"].isin(ORDEM_FAIXAS)]
        chaves = ["ano", "faixa"]
        coluna_categoria = "faixa"
        categorias = DIMENSOES_COMPOSICAO[dimensao]["categorias"]
        metadados = {
            faixa: (faixa, CORES_FAIXA_ETARIA[faixa])
            for faixa in categorias
        }

    if base.empty:
        mensagem = (
            "Não há contagens por sexo disponíveis."
            if dimensao == "sexo"
            else "Não há contagens por faixa etária disponíveis."
        )
        return _figura_vazia(mensagem, altura=390)

    resumo = (
        base.groupby(chaves, observed=True, as_index=False)["n_participantes"]
        .sum()
    )
    totais_ano = (
        resumo.groupby("ano", observed=True, as_index=False)["n_participantes"]
        .sum()
        .rename(columns={"n_participantes": "total_ano"})
    )
    resumo = resumo.merge(totais_ano, on="ano", how="left", validate="many_to_one")
    resumo["percentual"] = (
        100 * resumo["n_participantes"]
        / resumo["total_ano"].where(resumo["total_ano"].gt(0))
    )

    anos = pd.to_numeric(resumo["ano"], errors="coerce").dropna()
    if anos.empty:
        return _figura_vazia("Não há anos válidos para apresentar a composição.", altura=390)

    titulo = DIMENSOES_COMPOSICAO[dimensao]["titulo"]
    periodo = f"{int(anos.min())}–{int(anos.max())}"
    fig = go.Figure()

    for categoria in categorias:
        parte = resumo.loc[resumo[coluna_categoria].eq(categoria)].sort_values("ano")
        if parte.empty:
            continue
        rotulo, cor = metadados[categoria]
        fig.add_trace(
            go.Scatter(
                x=parte["ano"],
                y=parte["percentual"],
                mode="lines",
                name=rotulo,
                showlegend=True,
                stackgroup="composicao",
                line={"color": cor, "width": 1.5},
                customdata=parte["n_participantes"],
                hovertemplate=(
                    "%{x}<br>Participação: %{y:.1f}%"
                    "<br>Participantes: %{customdata:,.0f}<extra>" + rotulo + "</extra>"
                ),
            )
        )

    fig.update_layout(
        title={
            "text": f"{titulo} ({periodo})",
            "x": 0,
            "xanchor": "left",
            "font": {"size": 14},
        },
        xaxis_title="Ano",
        yaxis_title="Participantes (%)",
        hovermode="x unified",
        showlegend=True,
        legend={"orientation": "h", "y": 1.12, "x": 0, "xanchor": "left"},
    )
    fig = _layout_figura(fig, 390)
    fig.update_layout(
        height=390,
        margin={"l": 60, "r": 25, "t": 80, "b": 55},
        showlegend=True,
        legend={"orientation": "h", "y": 1.12, "x": 0, "xanchor": "left"},
    )
    fig.update_yaxes(range=[0, 100], ticksuffix="%", dtick=20)
    fig.update_xaxes(tickformat="d")
    return fig


def criar_layout_modulo1(dsp_p: pd.DataFrame, dimensao: str = "sexo"):
    """Monta o Módulo 1 com seletor de dimensão e um gráfico temporal único."""
    if dimensao not in DIMENSOES_COMPOSICAO:
        dimensao = "sexo"

    conteudo = html.Div(
        [
            html.Div(
                [
                    html.Label(
                        "Dimensão analisada",
                        htmlFor="p2-dimensao-composicao",
                        className="p2-composicao-label",
                    ),
                    dcc.RadioItems(
                        id="p2-dimensao-composicao",
                        options=[
                            {"label": "Por sexo", "value": "sexo"},
                            {"label": "Por faixa etária", "value": "faixa"},
                        ],
                        value=dimensao,
                        inline=True,
                        inputStyle={"marginRight": "5px"},
                        labelStyle={
                            "display": "inline-flex",
                            "alignItems": "center",
                            "marginRight": "16px",
                            "fontSize": "12px",
                            "color": "#334155",
                        },
                        className="p2-dimensao-composicao-radio",
                    ),
                ],
                className="p2-composicao-controles",
            ),
            dcc.Graph(
                id="p2-evolucao-composicao",
                figure=_figura_composicao_temporal(dsp_p, dimensao),
                config={"responsive": True},
                animate=False,
                className="p2-grafico-composicao",
            ),
            _nota(
                "A composição é calculada em percentual sobre o total anual de participantes "
                "com contagem disponível. Para evitar contar a mesma pessoa em diferentes "
                "disciplinas, REDACAO é utilizada como referência única. O período exibido "
                "acompanha a cobertura efetiva das contagens por sexo e faixa etária.",
                class_name="p2-composicao-nota",
            ),
        ],
        className="p2-composicao-layout",
    )

    return _secao(
        "01",
        "Composição sociodemográfica",
        "Evolução da composição percentual dos participantes por sexo ou faixa etária.",
        conteudo,
    )
