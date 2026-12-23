"""Componentes visuais reutilizados pelos módulos da Página 2.

Responsabilidade: legendas HTML, estados vazios, cartões, indicadores e seções.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import html

from dash_utils.cores import CORES_DEPENDENCIA, CORES_NEUTRAS
from pages.pagina2_dados import (
    DEPENDENCIAS, ROTULOS_DEPENDENCIA, SEXO_MAPA, _resumo_dependencia,
)

def _legenda_sexo_html():
    """Legenda HTML externa aos plots, usando as cores oficiais do projeto."""
    itens = []
    for sexo in ("FEMININO", "MASCULINO"):
        rotulo, cor = SEXO_MAPA[sexo]
        itens.append(
            html.Div(
                [
                    html.Span(className="p2-legenda-sexo-amostra", style={"backgroundColor": cor}),
                    html.Span(rotulo),
                ],
                className="p2-legenda-sexo-item",
            )
        )
    return html.Div(itens, className="p2-legenda-sexo")


def _legenda_dependencia_html(tipo: str = "linha") -> html.Div:
    """Legenda HTML externa aos gráficos do módulo 04."""
    itens = []
    for dependencia in DEPENDENCIAS:
        rotulo = ROTULOS_DEPENDENCIA[dependencia]
        cor = CORES_DEPENDENCIA[rotulo]
        itens.append(
            html.Span(
                [
                    html.Span(
                        className=f"p2-dependencia-amostra p2-dependencia-amostra-{tipo}",
                        style={"backgroundColor": cor},
                    ),
                    html.Span(rotulo),
                ],
                className="p2-dependencia-legenda-item",
            )
        )
    return html.Div(itens, className="p2-dependencia-legenda")


def _figura_vazia(mensagem: str, altura: int = 390) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=mensagem, x=0.5, y=0.5, xref="paper", yref="paper",
        showarrow=False, font={"size": 14, "color": CORES_NEUTRAS["Texto"]},
    )
    fig.update_layout(
        template="plotly_white", height=altura,
        margin={"l": 55, "r": 25, "t": 55, "b": 50},
    )
    return fig


def _layout_figura(fig: go.Figure, altura: int = 400) -> go.Figure:
    fig.update_layout(
        template="plotly_white", height=altura,
        margin={"l": 55, "r": 25, "t": 60, "b": 55},
        paper_bgcolor=CORES_NEUTRAS["Fundo"],
        plot_bgcolor=CORES_NEUTRAS["Fundo"],
        font={"color": CORES_NEUTRAS["Texto"]},
        hoverlabel={"font_size": 12},
        legend={"orientation": "h", "y": 1.08, "x": 0},
        uirevision="pagina02",
        transition={"duration": 220, "easing": "cubic-in-out"},
    )
    fig.update_xaxes(showgrid=True, gridcolor=CORES_NEUTRAS["Grade"], zeroline=False)
    fig.update_yaxes(showgrid=True, gridcolor=CORES_NEUTRAS["Grade"], zeroline=False)
    return fig


def _card(titulo: str, valor: str, subtitulo: str = "") -> html.Div:
    return html.Div(
        [
            html.Div(titulo, style={"fontSize": "12px", "color": "#64748b"}),
            html.Div(valor, style={"fontSize": "24px", "fontWeight": "700", "color": "#0f172a", "marginTop": "6px"}),
            html.Div(subtitulo, style={"fontSize": "10px", "color": "#94a3b8", "marginTop": "4px"}),
        ],
        style={
            "background": "white", "border": "1px solid #e2e8f0", "borderRadius": "9px",
            "padding": "13px 15px", "minWidth": "0",
        },
    )


def _fmt_num(valor: object, casas: int = 1) -> str:
    if valor is None or pd.isna(valor):
        return "—"
    return f"{float(valor):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_int(valor: object) -> str:
    if valor is None or pd.isna(valor):
        return "—"
    return f"{int(round(float(valor))):,}".replace(",", ".")


def _nota(texto: str, class_name: str | None = None, margin_top: str = "10px") -> html.Div:
    classes = ["p2-nota"]
    if class_name:
        classes.append(class_name)
    return html.Div(texto, className=" ".join(classes), style={
        "fontSize": "11px", "lineHeight": "1.5", "color": "#64748b",
        "borderLeft": "3px solid #cbd5e1", "paddingLeft": "10px", "marginTop": margin_top,
    })


def _secao(
    numero: str,
    titulo: str,
    subtitulo: str,
    conteudo,
    id_subtitulo: str | None = None,
    class_name: str | None = None,
) -> html.Section:
    # Dash não aceita id=None. Algumas seções não precisam de um ID no subtítulo.
    props_subtitulo = {
        "style": {"color": "#64748b", "marginTop": "0", "marginBottom": "16px"}
    }
    if id_subtitulo is not None:
        props_subtitulo["id"] = id_subtitulo
    if class_name in {"p2-secao-sexo", "p2-secao-faixa"}:
        props_subtitulo["className"] = "p2-secao-subtitulo-pareado"

    props_secao = {"className": class_name} if class_name else {}
    return html.Section(
        [
            html.Div(
                [html.Span(numero, className="p2-numero"), html.H3(titulo, style={"margin": "0"})],
                style={"display": "flex", "alignItems": "center", "gap": "10px", "marginBottom": "4px"},
            ),
            html.P(subtitulo, **props_subtitulo),
            conteudo,
        ],
        style={
            "background": "#ffffff", "border": "1px solid #e2e8f0", "borderRadius": "12px",
            "padding": "20px", "marginBottom": "18px", "boxShadow": "0 1px 2px rgba(15,23,42,.04)",
            "minHeight": "0", "overflow": "visible", "boxSizing": "border-box",
        },
        **props_secao,
    )


def _criar_kpis_sexo(desempenho_sexo: pd.DataFrame, ano: int | None = None) -> html.Div:
    """Exibe médias ponderadas de todo o período disponível, não apenas do ano."""
    if desempenho_sexo.empty:
        periodo = "Sem dados disponíveis para a disciplina"
        feminino = masculino = gap = np.nan
    else:
        base = desempenho_sexo.dropna(subset=["sexo", "media", "n_validos"]).copy()
        base = base.loc[base["n_validos"].gt(0)]
        base["soma_ponderada"] = base["media"] * base["n_validos"]
        resumo = base.groupby("sexo", observed=True).agg(
            soma_ponderada=("soma_ponderada", "sum"),
            n_validos=("n_validos", "sum"),
        )
        resumo["media_periodo"] = resumo["soma_ponderada"] / resumo["n_validos"]
        medias = resumo["media_periodo"].to_dict()
        feminino = medias.get("FEMININO", np.nan)
        masculino = medias.get("MASCULINO", np.nan)
        gap = masculino - feminino if pd.notna(masculino) and pd.notna(feminino) else np.nan
        anos = pd.to_numeric(desempenho_sexo["ano"], errors="coerce").dropna()
        periodo = (
            f"{int(anos.min())}–{int(anos.max())} · média ponderada"
            if not anos.empty else "Média ponderada do período"
        )

    return html.Div(
        [
            _card("Média feminina", _fmt_num(feminino), periodo),
            _card("Média masculina", _fmt_num(masculino), periodo),
            _card("Diferença (masculino − feminino)", _fmt_num(gap), "Pontos · período completo"),
        ],
        id="p2-kpis-sexo",
        className="p2-kpis-sexo",
    )


def _criar_kpis_dependencia(desempenho_dep: pd.DataFrame) -> html.Div:
    """Exibe médias ponderadas para todo o período comum entre as redes."""
    resumo = _resumo_dependencia(desempenho_dep)
    if resumo["n_anos"]:
        periodo = (
            f"Período comum · {resumo['ano_inicial']}–{resumo['ano_final']} "
            f"({resumo['n_anos']} edições)"
        )
        subtitulo_gap = f"Público − privado · pontos · {resumo['n_anos']} edições"
    else:
        periodo = "Sem período comum disponível"
        subtitulo_gap = "Público − privado · pontos"

    return html.Div(
        [
            html.Div("Desempenho médio · período completo", className="p2-kpi-grupo-titulo"),
            html.Div(
                [
                    _card(
                        "Média pública",
                        _fmt_num(resumo["media_publica"]),
                        f"{periodo} · ponderada por notas válidas",
                    ),
                    _card(
                        "Média privada",
                        _fmt_num(resumo["media_privada"]),
                        f"{periodo} · ponderada por notas válidas",
                    ),
                    _card(
                        "Gap público − privado",
                        _fmt_num(resumo["gap"]),
                        subtitulo_gap,
                    ),
                ],
                className="p2-kpi-grupo-cartoes",
            ),
        ],
        id="p2-kpis-dependencia",
        className="p2-kpis-dependencia",
    )
