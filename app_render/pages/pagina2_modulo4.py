"""Módulo 4 — Desempenho por dependência administrativa.

Responsabilidade: comparar a evolução das médias nas redes federal, estadual,
municipal e privada, sem repetir a composição da participação já apresentada
no Módulo 3 da Página 1.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

from dash_utils.cores import CORES_DEPENDENCIA
from pages.pagina2_dados import (
    DEPENDENCIAS, ROTULOS_DEPENDENCIA, ROTULOS_DISCIPLINA_CURTOS, DISCIPLINAS_ESCALA_ANTIGA,
    _comparacao_anual_dependencia,
)
from pages.pagina2_componentes import (
    _figura_vazia, _fmt_int, _fmt_num, _layout_figura,
    _legenda_dependencia_html, _nota, _secao,
)



def _conteudo_contexto_dependencia(
    agregado: pd.DataFrame,
    disciplina: str,
) -> list:
    """Retorna a identificação da disciplina e o intervalo efetivo do gráfico."""
    rotulo = ROTULOS_DISCIPLINA_CURTOS.get(disciplina, disciplina)
    if agregado.empty or "ano" not in agregado.columns:
        periodo = "Sem dados disponíveis"
    else:
        anos = pd.to_numeric(agregado["ano"], errors="coerce").dropna()
        periodo = (
            f"{int(anos.min())}–{int(anos.max())}"
            if not anos.empty else "Sem dados disponíveis"
        )
    return [
        html.Span(f"Disciplina: {rotulo}", className="p2-contexto-chip"),
        html.Span(f"Série disponível: {periodo}", className="p2-contexto-chip"),
    ]


def _figura_desempenho_dependencia(
    agregado: pd.DataFrame,
    disciplina: str,
    ano_ref: int,
) -> go.Figure:
    """Constrói quatro séries e inclui o gap público/privado no tooltip.

    Para Redação e Prova Objetiva, o trecho 1998–2008 é tracejado porque
    seus valores foram harmonizados por multiplicação por 10. A série de
    2009 em diante é contínua. O ano 2008 é compartilhado entre os segmentos
    para manter a conexão visual na transição.
    """
    if agregado.empty:
        return _figura_vazia(
            "Desempenho por dependência administrativa indisponível.",
            altura=420,
        )

    comparacao = _comparacao_anual_dependencia(agregado)
    comparacao = comparacao.set_index("ano") if not comparacao.empty else None
    fig = go.Figure()
    normalizacao_historica = disciplina in DISCIPLINAS_ESCALA_ANTIGA

    def criar_customdata(parte: pd.DataFrame) -> list[list[str]]:
        dados_hover = []
        for linha in parte.itertuples(index=False):
            if comparacao is not None and linha.ano in comparacao.index:
                resumo_ano = comparacao.loc[linha.ano]
                media_publica = _fmt_num(resumo_ano["media_publica"])
                media_privada = _fmt_num(resumo_ano["media_privada"])
                gap = resumo_ano["gap"]
                gap_texto = (
                    "—" if pd.isna(gap)
                    else f"{float(gap):+,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
                )
            else:
                media_publica = media_privada = gap_texto = "—"
            dados_hover.append([
                _fmt_int(linha.n_validos),
                media_publica,
                media_privada,
                gap_texto,
            ])
        return dados_hover

    def hovertemplate(rotulo: str, trecho: str) -> str:
        return (
            "%{x}<br>Média da rede: %{y:.1f}"
            "<br>Notas válidas: %{customdata[0]}"
            "<br><br><b>Comparação no ano</b>"
            "<br>Média pública: %{customdata[1]}"
            "<br>Média privada: %{customdata[2]}"
            "<br><b>Gap público − privado: %{customdata[3]} pontos</b>"
            f"<extra>{rotulo} · {trecho}</extra>"
        )

    for dependencia in DEPENDENCIAS:
        parte = agregado.loc[
            agregado["dependencia"].astype(str).eq(dependencia)
        ].sort_values("ano").copy()
        if parte.empty:
            continue
        rotulo = ROTULOS_DEPENDENCIA[dependencia]
        cor = CORES_DEPENDENCIA[rotulo]

        if normalizacao_historica:
            anos = pd.to_numeric(parte["ano"], errors="coerce")
            historica = parte.loc[anos.le(2008)]
            recente = parte.loc[anos.ge(2008)]

            # As linhas ficam em traces separados para permitir dois padrões
            # sem duplicar os pontos/tooltip no ano de transição.
            if not historica.empty:
                fig.add_trace(go.Scatter(
                    x=historica["ano"], y=historica["media"],
                    mode="lines", name=rotulo, legendgroup=rotulo,
                    showlegend=False, hoverinfo="skip",
                    line={"color": cor, "width": 2.5, "dash": "dash"},
                ))
            if recente["ano"].gt(2008).any():
                fig.add_trace(go.Scatter(
                    x=recente["ano"], y=recente["media"],
                    mode="lines", name=rotulo, legendgroup=rotulo,
                    showlegend=False, hoverinfo="skip",
                    line={"color": cor, "width": 2.5, "dash": "solid"},
                ))
            # Um único conjunto de marcadores mantém o tooltip sem duplicidade.
            fig.add_trace(go.Scatter(
                x=parte["ano"], y=parte["media"],
                mode="markers", name=rotulo, legendgroup=rotulo,
                showlegend=False, marker={"color": cor, "size": 6},
                customdata=criar_customdata(parte),
                hovertemplate=hovertemplate(rotulo, "desempenho por dependência"),
            ))
        else:
            fig.add_trace(go.Scatter(
                x=parte["ano"], y=parte["media"],
                mode="lines+markers", name=rotulo, legendgroup=rotulo,
                showlegend=False,
                line={"color": cor, "width": 2.5, "dash": "solid"},
                marker={"size": 6}, customdata=criar_customdata(parte),
                hovertemplate=hovertemplate(rotulo, "série histórica"),
            ))


    anos_disponiveis = (
        pd.to_numeric(agregado["ano"], errors="coerce")
        .dropna()
        .astype(int)
        .unique()
        .tolist()
    )
    anos_disponiveis = sorted(anos_disponiveis)

    # O ano de referência é um marcador, não um limite do eixo temporal.
    # Só o desenha quando pertence à série da disciplina selecionada.
    if int(ano_ref) in anos_disponiveis:
        fig.add_vline(
            x=int(ano_ref),
            line_dash="dot",
            line_color="#64748B",
            opacity=0.7,
        )

    fig.update_layout(
        title=None,
        xaxis_title="Ano",
        yaxis_title="Nota média",
        showlegend=False,
    )
    fig = _layout_figura(fig, 420)
    fig.update_layout(
        title=None,
        height=420,
        margin={"l": 62, "r": 24, "t": 18, "b": 55},
        showlegend=False,
    )
    if anos_disponiveis:
        x_min, x_max = min(anos_disponiveis), max(anos_disponiveis)
        margem_x = 0.45 if x_min == x_max else 0.35
        revisao = f"p2-dependencia-{disciplina}-{x_min}-{x_max}"
        fig.update_layout(uirevision=revisao, transition={"duration": 0})
        fig.update_xaxes(
            range=[x_min - margem_x, x_max + margem_x],
            autorange=False,
            uirevision=revisao,
        )
    return fig


def criar_layout_modulo4(
    desempenho_dep: pd.DataFrame,
    disciplina: str,
    ano: int,
    kpis_dep,
):
    """Monta os KPIs de desempenho e o gráfico de linhas em largura integral."""
    return _secao(
        "04",
        "Desempenho por dependência administrativa",
        "Evolução das médias nas redes federal, estadual, municipal e privada.",
        html.Div(
            [
                html.Div(
                    _conteudo_contexto_dependencia(desempenho_dep, disciplina),
                    id="p2-dependencia-contexto",
                    className="p2-dependencia-contexto",
                ),
                kpis_dep,
                html.Div(
                    [
                        html.Div(
                            [
                                html.Div(
                                    "Evolução do desempenho por rede",
                                    className="p2-dependencia-grafico-titulo",
                                ),
                                html.Div(
                                    "Médias ponderadas por notas válidas em cada dependência.",
                                    className="p2-dependencia-grafico-subtitulo",
                                ),
                                _legenda_dependencia_html("linha"),
                                html.Div(
                                    [
                                        html.Span(className="p2-serie-historica-amostra"),
                                        html.Span("Trecho tracejado: Redação/Prova Objetiva · 1998–2008 (escala harmonizada)"),
                                    ],
                                    className="p2-serie-historica-legenda",
                                ),
                            ],
                            className="p2-dependencia-grafico-cabecalho",
                        ),
                        dcc.Graph(
                            id="p2-desempenho-dependencia",
                            figure=_figura_desempenho_dependencia(
                                desempenho_dep, disciplina, ano
                            ),
                            config={"responsive": True},
                            animate=True,
                            style={"height": "420px", "width": "100%"},
                        ),
                        _nota(
                            "As médias são agregadas a partir dos municípios e ponderadas por n_validos. "
                            "Os KPIs representam todo o período comum disponível entre as redes pública e privada, "
                            "com médias ponderadas por n_validos. A rede pública reúne Federal, Estadual e Municipal; "
                            "o gap corresponde à média pública menos a média privada. O tooltip apresenta as duas "
                            "médias e o gap para cada ano. Em Redação e Prova Objetiva, médias e desvios-padrão de "
                            "1998–2008 foram multiplicados por 10; esse trecho aparece com linha tracejada. "
                            "A linha vertical pontilhada indica apenas o ano de referência.",
                            class_name="p2-dependencia-nota",
                        ),
                    ],
                    className="p2-dependencia-col",
                ),
            ],
            className="p2-dependencia-conteudo",
        ),
        class_name="p2-secao-dependencia",
    )
