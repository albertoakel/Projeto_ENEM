"""Módulo 4 — Relações entre participação, perfil e desempenho (Q5/Q7).
update: 15/12/2026"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

from pages.pagina3_componentes import (
    PALETA_SERIES, fmt_int, fmt_num, figura_vazia, graph,
    padronizar_figura, secao, seletor_rotulado,
)

RELACOES = {
    "Q5_N": "Volume de participantes × desempenho (mesmo ano)",
    "R01": "Crescimento da participação × variação do desempenho (2009–2025)",
    "R02": "Participação da rede pública × desempenho",
    "R04": "Diversidade etária × dispersão interna das notas",
    "R05": "Gap público–privado × desigualdade territorial",
}


def _correlacao_texto(valor) -> str:
    return fmt_num(valor, 3) if pd.notna(valor) else "Não calculável"


def _scatter(
    base: pd.DataFrame,
    x: str,
    y: str,
    titulo_x: str,
    titulo_y: str,
    ano: int | None,
    disciplina: str,
    escala_log: bool = False,
    hover_name: str | None = "NO_MUNICIPIO_TERRITORIO",
) -> go.Figure:
    """Dispersão municipal: cor única e destaque dos extremos marginais P10/P90."""
    required = [x, y]
    if base.empty or any(c not in base.columns for c in required):
        return figura_vazia("Sem observações válidas para esta relação.", 390)

    b = base.copy()
    b[x] = pd.to_numeric(b[x], errors="coerce")
    b[y] = pd.to_numeric(b[y], errors="coerce")
    b = b.replace([np.inf, -np.inf], np.nan).dropna(subset=[x, y]).copy()
    if escala_log:
        b = b.loc[b[x].gt(0)].copy()
    if b.empty:
        return figura_vazia("Não há pares completos suficientes para construir o gráfico.", 390)

    # Extremos são os 10% inferiores/superiores de qualquer um dos dois eixos.
    # Isso destaca valores nas caudas, sem classificá-los como erros ou anomalias.
    x_p10, x_p90 = b[x].quantile([.10, .90])
    y_p10, y_p90 = b[y].quantile([.10, .90])
    extremo_x = (b[x].le(x_p10) | b[x].ge(x_p90)) if x_p10 < x_p90 else pd.Series(False, index=b.index)
    extremo_y = (b[y].le(y_p10) | b[y].ge(y_p90)) if y_p10 < y_p90 else pd.Series(False, index=b.index)
    b["_extremo"] = extremo_x | extremo_y
    b["_motivo_extremo"] = np.select(
        [extremo_x & extremo_y, extremo_x, extremo_y],
        ["Extremo nos dois eixos", "Extremo no eixo X", "Extremo no eixo Y"],
        default="",
    )

    nome_col = hover_name if hover_name in b.columns else None
    nomes = b[nome_col].fillna("Município").astype(str) if nome_col else pd.Series("Município", index=b.index)
    contagem = b.get("n_participantes", b.get("n_classificada", pd.Series(np.nan, index=b.index)))
    custom = np.column_stack([nomes.to_numpy(), contagem.to_numpy(), b["_motivo_extremo"].to_numpy()])

    fig = go.Figure()
    # Pontos regulares primeiro; extremos por cima para permanecerem visíveis.
    regular = ~b["_extremo"]
    fig.add_trace(go.Scatter(
        x=b.loc[regular, x], y=b.loc[regular, y], mode="markers",
        name="Municípios", legendgroup="municipios",
        marker={"size": 8, "color": "#345995", "opacity": .72,
                "line": {"width": .5, "color": "#ffffff"}},
        customdata=custom[regular.to_numpy()],
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>" + titulo_x + ": %{x:.2f}"
            "<br>" + titulo_y + ": %{y:.2f}"
            "<br>Participantes/registros: %{customdata[1]}<extra></extra>"
        ),
    ))
    extremos = b["_extremo"]
    if extremos.any():
        fig.add_trace(go.Scatter(
            x=b.loc[extremos, x], y=b.loc[extremos, y], mode="markers",
            name="Extremos (P10/P90)", legendgroup="extremos",
            marker={"size": 10, "color": "#E69F00", "opacity": .95,
                    "line": {"width": 1.2, "color": "#ffffff"}},
            customdata=custom[extremos.to_numpy()],
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>" + titulo_x + ": %{x:.2f}"
                "<br>" + titulo_y + ": %{y:.2f}"
                "<br><b>%{customdata[2]}</b>"
                "<br>Participantes/registros: %{customdata[1]}<extra></extra>"
            ),
        ))

    if b[x].nunique() > 1:
        try:
            xv = np.log10(b[x].to_numpy(dtype=float)) if escala_log else b[x].to_numpy(dtype=float)
            coef = np.polyfit(xv, b[y].to_numpy(dtype=float), 1)
            xx = np.linspace(xv.min(), xv.max(), 100)
            yy = np.polyval(coef, xx)
            xx_plot = 10 ** xx if escala_log else xx
            fig.add_trace(go.Scatter(
                x=xx_plot, y=yy, mode="lines", name="Tendência linear (visual)",
                line={"color": "#64748b", "width": 1.6, "dash": "dash"},
                hoverinfo="skip",
            ))
        except (ValueError, np.linalg.LinAlgError):
            pass

    y_min, y_max = float(b[y].min()), float(b[y].max())
    x_min, x_max = float(b[x].min()), float(b[x].max())
    if y_min < 0 < y_max:
        fig.add_hline(y=0, line_dash="dot", line_color="#94a3b8", line_width=1)
    if not escala_log and x_min < 0 < x_max:
        fig.add_vline(x=0, line_dash="dot", line_color="#94a3b8", line_width=1)

    padronizar_figura(fig, altura=390, legenda=True)
    fig.update_layout(
        margin={"l": 58, "r": 18, "t": 42, "b": 55},
        xaxis_title=titulo_x, yaxis_title=titulo_y,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02,
                "xanchor": "left", "x": 0, "title": {"text": ""}},
        hovermode="closest",
    )
    if escala_log:
        fig.update_xaxes(type="log")
    return fig


def renderizar_relacao(dados: dict, ano: int, disciplina: str, relacao: str):
    """Retorna figura, estatística, N e texto interpretativo da relação selecionada."""
    ano = int(ano)
    if relacao == "Q5_N":
        base = dados["desempenho"].loc[
            dados["desempenho"]["ano"].eq(ano)
            & dados["desempenho"]["disciplina"].eq(disciplina)
            & dados["desempenho"]["elegivel_analise_principal"]
        ].copy()
        resumo = dados["relacao_participacao"].loc[
            dados["relacao_participacao"]["ano"].eq(ano)
            & dados["relacao_participacao"]["disciplina"].eq(disciplina)
        ]
        corr = resumo.iloc[0]["spearman_n_media"] if not resumo.empty else np.nan
        n = int(base[["n_participantes", "media_ponderada"]].dropna().shape[0])
        fig = _scatter(base, "n_participantes", "media_ponderada", "Participantes no município", "Média municipal", ano, disciplina, True)
        interpretacao = (
            "Associação transversal entre volume anual de participantes e média municipal. "
            "Ela não indica efeito causal do tamanho do município sobre o desempenho."
        )
        return fig, corr, n, interpretacao

    rel = dados.get("relacoes", {})
    if relacao == "R01":
        base, resumo = rel.get("R01", (pd.DataFrame(), pd.DataFrame()))
        b = base.loc[base["disciplina"].eq(disciplina)] if not base.empty else base
        c = resumo.loc[resumo["disciplina"].eq(disciplina)] if not resumo.empty else resumo
        corr = c.iloc[0]["spearman"] if not c.empty else np.nan
        n = int(b[["crescimento_participacao_pct", "variacao_media_pontos"]].dropna().shape[0]) if not b.empty else 0
        fig = _scatter(b, "crescimento_participacao_pct", "variacao_media_pontos", "Crescimento da participação (%)", "Variação da média (pontos)", None, disciplina, False)
        interpretacao = (
            "Compara a variação percentual de participantes e a variação da média municipal entre 2009 e 2025. "
            "A relação é calculada nos municípios com os dois anos observados."
        )
        return fig, corr, n, interpretacao

    if relacao == "R02":
        base, resumo = rel.get("R02", (pd.DataFrame(), pd.DataFrame()))
        b = base.loc[base["ano"].eq(ano) & base["disciplina"].eq(disciplina)] if not base.empty else base
        c = resumo.loc[resumo["ano"].eq(ano) & resumo["disciplina"].eq(disciplina)] if not resumo.empty else resumo
        corr = c.iloc[0]["spearman"] if not c.empty else np.nan
        n = int(b[["pct_publica", "media"]].dropna().shape[0]) if not b.empty else 0
        fig = _scatter(b, "pct_publica", "media", "Participantes da rede pública (%)", "Média municipal", ano, disciplina, False)
        interpretacao = (
            "Relaciona a proporção de participantes de escolas públicas no município à média geral municipal. "
            "A média não representa somente participantes da rede pública."
        )
        return fig, corr, n, interpretacao

    if relacao == "R04":
        base, resumo = rel.get("R04", (pd.DataFrame(), pd.DataFrame()))
        b = base.loc[base["ano"].eq(ano) & base["disciplina"].eq(disciplina)] if not base.empty else base
        metric = "std"
        if b.empty or (metric not in b.columns or pd.to_numeric(b[metric], errors="coerce").notna().sum() == 0):
            metric = "iqr_interno"
        c = resumo.loc[
            resumo["ano"].eq(ano) & resumo["disciplina"].eq(disciplina)
            & resumo["indicador_dispersao"].eq(metric)
        ] if not resumo.empty and "indicador_dispersao" in resumo else pd.DataFrame()
        corr = c.iloc[0]["spearman"] if not c.empty else np.nan
        n = int(b[["shannon_normalizado", metric]].dropna().shape[0]) if not b.empty and metric in b else 0
        fig = _scatter(
            b, "shannon_normalizado", metric,
            "Diversidade etária (Shannon normalizado)",
            "Dispersão interna das notas (DP combinado)", ano, disciplina, False,
        )
        if n == 0:
            interpretacao = (
                "Não há municípios pareados com estatísticas suficientes no recorte selecionado. "
                "Verifique a cobertura das faixas etárias e o número de notas válidas por município."
            )
        else:
            interpretacao = (
                "O desvio-padrão municipal foi combinado a partir das médias, dos desvios-padrão "
                "e das quantidades de notas válidas em cada faixa etária. A diversidade usa o "
                "índice de Shannon normalizado. Quartis não são estimados a partir de dados agregados. "
                "A associação não indica causalidade."
            )
        return fig, corr, n, interpretacao

    if relacao == "R05":
        base, resumo = rel.get("R05", (pd.DataFrame(), pd.DataFrame()))
        b = base.loc[base["ano"].eq(ano) & base["disciplina"].eq(disciplina)] if not base.empty else base
        c = resumo.loc[resumo["ano"].eq(ano) & resumo["disciplina"].eq(disciplina)] if not resumo.empty else resumo
        corr = c.iloc[0]["spearman_gap_abs_desvio"] if not c.empty and "spearman_gap_abs_desvio" in c else np.nan
        n = int(b[["gap_absoluto", "desvio_territorial_absoluto"]].dropna().shape[0]) if not b.empty else 0
        fig = _scatter(
            b, "gap_absoluto", "desvio_territorial_absoluto",
            "Gap público–privado absoluto (pontos)", "Distância absoluta à média municipal média (pontos)",
            ano, disciplina, False,
        )
        interpretacao = (
            "Compara o tamanho do gap entre redes e a distância do município em relação à média das médias municipais. "
            "A disponibilidade de municípios pode ser menor porque requer dados nas duas redes."
        )
        return fig, corr, n, interpretacao

    return figura_vazia("Selecione uma relação válida.", 370), np.nan, 0, ""


def criar_layout_modulo4(dados: dict, ano: int, disciplina: str):
    fig, corr, n, interpretacao = renderizar_relacao(dados, ano, disciplina, "Q5_N")
    opcoes = [
        {"label": "Volume", "value": "Q5_N"},
        {"label": "Crescimento", "value": "R01"},
        {"label": "Rede pública", "value": "R02"},
        {"label": "Idade", "value": "R04"},
        {"label": "Gap", "value": "R05"},
    ]
    resultados = html.Div(
        [
            html.Div(
                [
                    html.Div("Associação municipal", className="p3-grafico-titulo"),
                    html.Div(
                        "Os eixos e os valores exibidos mudam conforme a relação selecionada.",
                        className="p3-grafico-subtitulo",
                    ),
                    graph("p3-grafico-relacao", fig, 390),
                    html.Div(
                        "Cada ponto representa um município. Azul indica os demais municípios; "
                        "laranja destaca valores nas faixas extremas (abaixo do P10 ou acima do P90) "
                        "em pelo menos um dos eixos.",
                        className="p3-m4-legenda-textual",
                    ),
                ],
                className="content-card p3-card p3-m4-grafico",
            ),
            html.Div(
                [
                    html.Div("Indicadores da associação", className="p3-m4-side-title"),
                    html.Div(
                        [
                            html.Div("Correlação de Spearman", className="p3-stat-label"),
                            html.Div(
                                _correlacao_texto(corr),
                                id="p3-relacao-correlacao",
                                className="p3-stat-valor",
                            ),
                            html.Div(
                                "Força e direção da associação monotônica",
                                className="p3-stat-descricao",
                            ),
                        ],
                        className="p3-m4-stat-card",
                    ),
                    html.Div(
                        [
                            html.Div("Municípios pareados", className="p3-stat-label"),
                            html.Div(fmt_int(n), id="p3-relacao-n", className="p3-stat-valor"),
                            html.Div(
                                "Observações válidas nos dois eixos",
                                className="p3-stat-descricao",
                            ),
                        ],
                        className="p3-m4-stat-card",
                    ),
                    html.Div(
                        [
                            html.Div("Como interpretar", className="p3-m4-side-title"),
                            html.Div(
                                interpretacao,
                                id="p3-relacao-interpretacao",
                                className="p3-m4-interpretacao",
                            ),
                        ],
                        className="p3-m4-interpretacao-wrap",
                    ),
                ],
                className="p3-m4-lateral",
            ),
        ],
        className="p3-m4-resultados",
    )
    resultados_com_loading = dcc.Loading(
        children=resultados,
        target_components={
            "p3-grafico-relacao": "figure",
            "p3-relacao-correlacao": "children",
            "p3-relacao-n": "children",
            "p3-relacao-interpretacao": "children",
        },
        type="circle",
        color="#345995",
        delay_show=250,
        delay_hide=120,
        # Mantém o gráfico anterior visível, levemente atenuado.
        overlay_style={
            "visibility": "visible",
            "opacity": 0.45,
            "backgroundColor": "white",
        },
        parent_style={"width": "100%"},
    )

    return secao(
        "04", "Relações entre participação, perfil e desempenho",
        "Explore associações territoriais que ajudam a contextualizar as diferenças de desempenho, sem atribuir causalidade.",
        html.Div(
            [
                html.Div(
                    [
                        html.Div("RELAÇÃO ANALISADA", className="p3-m4-eyeblue"),
                        dcc.RadioItems(
                            id="p3-relacao",
                            options=opcoes,
                            value="Q5_N",
                            inline=True,
                            className="p3-segmented-control p3-m4-segmented",
                        ),
                    ],
                    className="p3-m4-seletor",
                ),
                resultados_com_loading,
            ],
            className="p3-m4-body",
        ),
    )
