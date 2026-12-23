"""Módulo 3 — Desempenho por faixa etária.

Responsabilidade: comparação das médias ponderadas por sexo e faixa etária
no período disponível, com intervalos de confiança.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

from dash_utils.cores import CORES_NEUTRAS
from pages.pagina2_dados import ORDEM_FAIXAS, ROTULOS_DISCIPLINA_CURTOS, SEXO_MAPA, _subtitulo_desempenho_faixa
from pages.pagina2_componentes import _figura_vazia, _fmt_int, _layout_figura, _nota, _secao


def _figura_desempenho_faixa(agregado: pd.DataFrame, disciplina: str) -> go.Figure:
    """Pirâmide espelhada de médias por sexo e faixa, com IC95% nas barras de erro."""
    rotulo = ROTULOS_DISCIPLINA_CURTOS.get(disciplina, disciplina)
    if agregado.empty:
        return _figura_vazia(
            f"Não há desempenho por sexo e faixa etária para {rotulo}.", altura=430,
        )

    dados = agregado.copy()
    dados["faixa"] = pd.Categorical(
        dados["faixa"], categories=ORDEM_FAIXAS, ordered=True
    )
    dados["sexo"] = dados["sexo"].astype(str).str.upper()
    for coluna in ("media", "n_validos", "erro_ic95", "ic95_inferior", "ic95_superior"):
        dados[coluna] = pd.to_numeric(dados[coluna], errors="coerce")
    dados = dados.loc[
        dados["sexo"].isin(SEXO_MAPA)
        & dados["media"].notna()
        & dados["n_validos"].gt(0)
    ].sort_values(["faixa", "sexo"])
    if dados.empty:
        return _figura_vazia(
            f"Não há médias válidas por sexo e faixa etária para {rotulo}.", altura=430,
        )

    fig = go.Figure()
    for sexo in ("FEMININO", "MASCULINO"):
        parte = dados.loc[dados["sexo"].eq(sexo)].copy()
        if parte.empty:
            continue
        rotulo_sexo, cor = SEXO_MAPA[sexo]
        sinal = -1 if sexo == "FEMININO" else 1
        valores = sinal * parte["media"]
        erro = parte["erro_ic95"].fillna(0).clip(lower=0)
        customdata = np.column_stack([
            parte["media"],
            parte["n_validos"],
            parte["ic95_inferior"],
            parte["ic95_superior"],
        ])
        fig.add_trace(go.Bar(
            x=valores,
            y=parte["faixa"].astype(str),
            orientation="h",
            name=rotulo_sexo,
            marker={"color": cor, "line": {"width": 0}},
            error_x={
                "type": "data",
                "array": erro,
                "visible": bool(parte["erro_ic95"].notna().any()),
                "color": "#111827",
                "thickness": 1.6,
                "width": 4,
            },
            customdata=customdata,
            hovertemplate=(
                "<b>%{y}</b><br>Nota média do período: %{customdata[0]:.1f}"
                "<br>IC95%: %{customdata[2]:.1f} a %{customdata[3]:.1f}"
                "<br>Notas válidas no período: %{customdata[1]:,.0f}"
                "<extra>" + rotulo_sexo + "</extra>"
            ),
        ))

    # O comprimento das barras e os IC95% passam a compartilhar a mesma unidade:
    # pontos da nota. A quantidade de notas válidas fica apenas no tooltip.
    maior_extremo = (dados["media"] + dados["erro_ic95"].fillna(0)).max()
    limite = max(float(maior_extremo) * 1.12, 100.0)
    limite = float(np.ceil(limite / 25.0) * 25.0)
    meio = limite / 2.0
    fig.update_layout(
        title=None,
        barmode="relative",
        bargap=0.22,
        xaxis_title="Nota média",
        yaxis_title="Faixa etária",
        # A legenda é exibida no cabeçalho HTML do módulo, fora da área do plot.
        showlegend=False,
    )
    fig.update_xaxes(
        range=[-limite, limite],
        autorange=False,
        tickvals=[-limite, -meio, 0, meio, limite],
        ticktext=[
            _fmt_int(limite), _fmt_int(meio), "0",
            _fmt_int(meio), _fmt_int(limite),
        ],
        showgrid=True,
        gridcolor=CORES_NEUTRAS["Grade"],
        tickfont={"size": 9},
        zeroline=True,
        zerolinecolor="#94a3b8",
        zerolinewidth=1,
    )
    fig.update_yaxes(
        categoryorder="array", categoryarray=list(ORDEM_FAIXAS), autorange="reversed"
    )
    fig = _layout_figura(fig, 430)
    fig.update_layout(
        # Margem superior menor porque a legenda foi movida para o cabeçalho HTML.
        margin={"l": 82, "r": 18, "t": 22, "b": 55},
        showlegend=False,
        uirevision=f"p2-faixa-{disciplina}-{limite:g}",
    )
    fig.update_xaxes(range=[-limite, limite], autorange=False)
    return fig


# -----------------------------------------------------------------------------
# Layout do Módulo 3 — desempenho por faixa etária
# -----------------------------------------------------------------------------

def criar_layout_modulo3(desempenho_faixa: pd.DataFrame, disciplina: str):
    """Monta a comparação do desempenho por sexo e faixa etária."""
    return _secao(
                        "03", "Desempenho por faixa etária",
                        _subtitulo_desempenho_faixa(desempenho_faixa, disciplina),
                        html.Div(
                            [
                                html.Div(
                                    [
                                        html.Div("LEITURA DO INDICADOR", className="p2-faixa-resumo-label"),
                                        html.Div("Média ponderada do período", className="p2-faixa-resumo-principal"),
                                        html.Div("Por sexo e faixa etária; hastes indicam o IC95%.", className="p2-faixa-resumo-secundario"),
                                    ],
                                    className="p2-faixa-resumo",
                                ),
                                html.Div(
                                    [
                                        html.Div("Médias por sexo e faixa etária", className="p2-grafico-titulo"),
                                        html.Div(
                                            [
                                                html.Span([html.Span(className="p2-legenda-ponto p2-legenda-feminino"), "Feminino"], className="p2-legenda-item"),
                                                html.Span([html.Span(className="p2-legenda-ponto p2-legenda-masculino"), "Masculino"], className="p2-legenda-item"),
                                            ],
                                            className="p2-grafico-legenda p2-faixa-legenda",
                                        ),
                                    ],
                                    className="p2-faixa-grafico-cabecalho",
                                ),
                                dcc.Graph(
                                    id="p2-desempenho-faixa",
                                    figure=_figura_desempenho_faixa(desempenho_faixa, disciplina),
                                    config={"responsive": True}, animate=True,
                                    style={"height": "430px", "width": "100%"},
                                ),
                                _nota(
                                    "As barras mostram as médias ponderadas por notas válidas para cada combinação de sexo e faixa etária; as hastes representam o IC95%. O total de notas válidas está no tooltip e a cobertura pode variar entre faixas. Redação e Prova objetiva de 1998–2008 foram normalizadas ×10, como no módulo 02.",
                                    class_name="p2-faixa-nota",
                                    margin_top="auto",
                                ),
                            ],
                            className="p2-secao-corpo p2-faixa-corpo",
                        ),
                        id_subtitulo="p2-subtitulo-faixa",
                        class_name="p2-secao-faixa",
                    )
