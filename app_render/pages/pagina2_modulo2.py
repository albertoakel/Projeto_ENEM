"""Módulo 2 — Diferenças de desempenho por sexo.

Responsabilidade: série temporal das médias por sexo, bandas de IC95% e resumo
por sexo para o período disponível.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

from pages.pagina2_dados import (
    ANO_CORTE_ESCALA_ANTIGA, DISCIPLINAS_ESCALA_ANTIGA,
    ROTULOS_DISCIPLINA_CURTOS, SEXO_MAPA, _subtitulo_desempenho_sexo,
)
from pages.pagina2_componentes import _figura_vazia, _layout_figura, _nota, _secao


def _ano_disponivel_na_serie(agregado: pd.DataFrame, ano_ref: int) -> tuple[int | None, str | None]:
    """Retorna o ano selecionado ou o ano disponível mais próximo na série."""
    if agregado.empty or "ano" not in agregado.columns:
        return None, None
    anos = (
        pd.to_numeric(agregado["ano"], errors="coerce")
        .dropna()
        .astype(int)
        .unique()
        .tolist()
    )
    if not anos:
        return None, None
    anos = sorted(anos)
    solicitado = int(ano_ref)
    if solicitado in anos:
        return solicitado, None
    escolhido = min(anos, key=lambda ano: (abs(ano - solicitado), ano))
    if solicitado > anos[-1]:
        contexto = "última edição disponível"
    elif solicitado < anos[0]:
        contexto = "primeira edição disponível"
    else:
        contexto = "edição disponível mais próxima"
    return escolhido, contexto


def _figura_desempenho_sexo(agregado: pd.DataFrame, disciplina: str, ano_ref: int) -> go.Figure:
    """Série temporal por sexo com escala recalculada para a disciplina selecionada."""
    rotulo = ROTULOS_DISCIPLINA_CURTOS.get(disciplina, disciplina)
    if agregado.empty:
        fig = _figura_vazia(
            f"Desempenho por sexo indisponível para {rotulo}.", altura=430
        )
        fig.update_layout(
            title=None,
            xaxis_title="Ano", yaxis_title="Nota média",
            showlegend=False,
            uirevision=False,
        )
        return fig

    dados = agregado.copy()
    dados["ano"] = pd.to_numeric(dados["ano"], errors="coerce")
    dados["media"] = pd.to_numeric(dados["media"], errors="coerce")
    dados["n_validos"] = pd.to_numeric(dados["n_validos"], errors="coerce")
    dados = dados.dropna(subset=["ano", "media", "n_validos"])
    if dados.empty:
        return _figura_vazia(
            f"Desempenho por sexo indisponível para {rotulo}.", altura=430
        )

    fig = go.Figure()
    for sexo in ("FEMININO", "MASCULINO"):
        parte = dados.loc[dados["sexo"].eq(sexo)].sort_values("ano").copy()
        if parte.empty:
            continue
        rotulo_sexo, cor = SEXO_MAPA[sexo]
        preenchimento = (
            "rgba(255,0,127,0.13)" if sexo == "FEMININO"
            else "rgba(0,114,178,0.13)"
        )
        if parte[["ic95_inferior", "ic95_superior"]].notna().all(axis=1).any():
            fig.add_trace(go.Scatter(
                x=parte["ano"], y=parte["ic95_superior"], mode="lines",
                line={"width": 0}, showlegend=False, hoverinfo="skip",
                legendgroup=rotulo_sexo,
            ))
            fig.add_trace(go.Scatter(
                x=parte["ano"], y=parte["ic95_inferior"], mode="lines",
                line={"width": 0}, fill="tonexty", fillcolor=preenchimento,
                showlegend=False, hoverinfo="skip", legendgroup=rotulo_sexo,
            ))

        def adicionar_linha(serie: pd.DataFrame, dash: str) -> None:
            if serie.empty:
                return
            ic_inf = pd.to_numeric(serie["ic95_inferior"], errors="coerce")
            ic_sup = pd.to_numeric(serie["ic95_superior"], errors="coerce")
            fig.add_trace(go.Scatter(
                x=serie["ano"], y=serie["media"], mode="lines+markers",
                name=rotulo_sexo, legendgroup=rotulo_sexo, showlegend=False,
                line={"color": cor, "width": 2.6, "dash": dash},
                marker={"color": cor, "size": 6},
                customdata=np.column_stack([
                    serie["n_validos"], ic_inf, ic_sup,
                ]),
                hovertemplate=(
                    "%{x}<br>Média: %{y:.1f}<br>Notas válidas: %{customdata[0]:,.0f}"
                    "<br>IC95%: %{customdata[1]:.1f} a %{customdata[2]:.1f}"
                    "<extra>" + rotulo_sexo + "</extra>"
                ),
            ))

        if disciplina in DISCIPLINAS_ESCALA_ANTIGA:
            historica = parte.loc[parte["ano"].le(ANO_CORTE_ESCALA_ANTIGA)]
            atual = parte.loc[parte["ano"].gt(ANO_CORTE_ESCALA_ANTIGA)]
            adicionar_linha(historica, "dash")
            adicionar_linha(atual, "solid")
        else:
            adicionar_linha(parte, "solid")

    anos = sorted(dados["ano"].astype(int).unique().tolist())
    # A linha de referência só aparece quando o ano selecionado pertence à série.
    # Para Prova objetiva, por exemplo, não deslocamos artificialmente 2023 para 2008.
    if int(ano_ref) in anos:
        fig.add_vline(x=int(ano_ref), line_dash="dot", line_color="#64748B", opacity=0.7)

    # Limites explícitos derivados da seleção atual impedem que o zoom da disciplina
    # anterior mantenha xlim/ylim incompatíveis (caso observado em Prova objetiva).
    valores_y = [dados["media"]]
    if "ic95_inferior" in dados:
        valores_y.append(pd.to_numeric(dados["ic95_inferior"], errors="coerce"))
    if "ic95_superior" in dados:
        valores_y.append(pd.to_numeric(dados["ic95_superior"], errors="coerce"))
    y_unicos = pd.concat(valores_y, ignore_index=True).dropna()
    y_min = float(y_unicos.min())
    y_max = float(y_unicos.max())
    amplitude = max(y_max - y_min, 20.0)
    margem_y = max(amplitude * 0.12, 6.0)
    y_inferior = max(0.0, np.floor((y_min - margem_y) / 10.0) * 10.0)
    y_superior = np.ceil((y_max + margem_y) / 10.0) * 10.0
    if y_superior <= y_inferior:
        y_superior = y_inferior + 20.0

    x_min = float(min(anos))
    x_max = float(max(anos))
    margem_x = 0.45 if x_min == x_max else 0.35
    revisao = f"p2-sexo-{disciplina}-{x_min:g}-{x_max:g}-{y_inferior:g}-{y_superior:g}"

    fig.update_layout(
        title=None,
        xaxis_title="Ano", yaxis_title="Nota média",
    )
    fig = _layout_figura(fig, 430)
    fig.update_layout(
        # Título e legenda ficam no cabeçalho HTML do módulo; a área do plot
        # começa mais próxima dos controles e aproveita melhor a altura.
        margin={"l": 58, "r": 18, "t": 22, "b": 55},
        showlegend=False,
        # Não preservar zoom de uma disciplina na próxima seleção.
        uirevision=revisao,
        transition={"duration": 0},
    )
    fig.update_xaxes(
        range=[x_min - margem_x, x_max + margem_x],
        autorange=False,
        dtick=1 if (x_max - x_min) <= 10 else 2,
        uirevision=revisao,
    )
    fig.update_yaxes(
        range=[float(y_inferior), float(y_superior)],
        autorange=False,
        uirevision=revisao,
    )
    return fig


# -----------------------------------------------------------------------------
# Layout do Módulo 2 — desempenho por sexo
# -----------------------------------------------------------------------------

def criar_layout_modulo2(desempenho_sexo: pd.DataFrame, disciplina: str, ano: int, kpis_sexo):
    """Monta os KPIs e o gráfico por sexo; a disciplina é selecionada globalmente."""
    return _secao(
        "02",
        "Diferenças de desempenho por sexo",
        _subtitulo_desempenho_sexo(desempenho_sexo, disciplina),
        html.Div(
            [
                html.Div(kpis_sexo, className="p2-sexo-kpis-linha"),
                html.Div(
                    [
                        html.Div(
                            "Evolução das médias por sexo",
                            className="p2-grafico-titulo",
                        ),
                        html.Div(
                            [
                                html.Span(
                                    [
                                        html.Span(
                                            className="p2-legenda-ponto p2-legenda-feminino"
                                        ),
                                        "Feminino",
                                    ],
                                    className="p2-legenda-item",
                                ),
                                html.Span(
                                    [
                                        html.Span(
                                            className="p2-legenda-ponto p2-legenda-masculino"
                                        ),
                                        "Masculino",
                                    ],
                                    className="p2-legenda-item",
                                ),
                            ],
                            className="p2-grafico-legenda",
                        ),
                    ],
                    className="p2-sexo-grafico-cabecalho",
                ),
                dcc.Graph(
                    id="p2-desempenho-sexo",
                    figure=_figura_desempenho_sexo(desempenho_sexo, disciplina, ano),
                    config={"responsive": True},
                    animate=True,
                    style={"height": "430px", "width": "100%"},
                ),
                _nota(
                    "Os KPIs resumem as médias ponderadas de todo o período. A série mostra as médias anuais por sexo; "
                    "as bandas indicam IC95% estimado a partir das estatísticas municipais. A linha pontilhada marca "
                    "o ano de referência quando disponível. Redação e Prova objetiva de 1998–2008 foram normalizadas ×10; "
                    "o trecho histórico aparece tracejado. Os módulos 02 e 03 usam valores normalizados.",
                    class_name="p2-sexo-nota",
                    margin_top="auto",
                ),
            ],
            className="p2-secao-corpo p2-sexo-corpo",
        ),
        id_subtitulo="p2-subtitulo-sexo",
        class_name="p2-secao-sexo",
    )
