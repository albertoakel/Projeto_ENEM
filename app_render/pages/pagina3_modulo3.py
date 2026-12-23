"""Módulo 3 — desigualdade territorial e diferenças entre grupos.

Visualização territorial definitiva: distribuição das médias municipais (B).
Mantém as interfaces esperadas pelo callback atual.
update: 18/12/2026 - 15:44
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from dash import dcc, html

from dash_utils.cores import CORES_DEPENDENCIA, CORES_FAIXA_ETARIA, CORES_SEXO, CORES_DISCIPLINAS

from pages.pagina3_componentes import (
    figura_vazia, fmt_int, fmt_num, graph, padronizar_figura, secao,
    seletor_rotulado,
)

ROTULOS_DISCIPLINAS = {
    "CH": "Ciências Humanas",
    "CN": "Ciências da Natureza",
    "LC": "Linguagens",
    "MT": "Matemática",
    "REDACAO": "Redação",
}

DIMENSOES_GRUPOS = {
    "Sexo": "Sexo",
    "Faixa etária": "Faixa etária",
    "Dependência administrativa": "Dependência administrativa",
}


def _serie_cv(dados: dict, ano: int, disciplina: str) -> pd.DataFrame:
    base = dados.get("desigualdade", pd.DataFrame())
    if base.empty:
        return pd.DataFrame()
    s = base.loc[base["disciplina"].eq(disciplina)].copy()
    s["ano"] = pd.to_numeric(s["ano"], errors="coerce")
    s["cv_municipal_pct"] = pd.to_numeric(s["cv_municipal_pct"], errors="coerce")
    return s.loc[s["ano"].le(int(ano))].dropna(
        subset=["ano", "cv_municipal_pct"]
    ).sort_values("ano")


def resumo_kpis_desigualdade(dados: dict, ano: int, disciplina: str):
    s = _serie_cv(dados, ano, disciplina)
    if s.empty:
        return "—", "Sem dados suficientes", "—", "Não há observações válidas para este recorte."
    atual, primeiro = s.iloc[-1], s.iloc[0]
    delta = float(atual["cv_municipal_pct"] - primeiro["cv_municipal_pct"])
    direcao = "aumentou" if delta > 0.005 else "diminuiu" if delta < -0.005 else "ficou estável"
    periodo = f"{int(primeiro['ano'])}–{int(atual['ano'])}"
    leitura = (
        f"De {periodo}, a dispersão relativa das médias municipais {direcao} "
        f"{fmt_num(abs(delta), 2)} ponto(s) percentual(is). "
        "O CV compara a dispersão entre médias municipais; não mede desigualdade entre estudantes."
    )
    return (
        f"{fmt_num(atual['cv_municipal_pct'], 2)}%",
        f"Em {int(atual['ano'])} · {fmt_int(atual.get('n_municipios'))} municípios",
        f"{delta:+.2f} p.p.".replace(".", ","), leitura,
    )



def resumo_kpis_periodo(dados: dict, disciplina: str, dimensao: str) -> dict:
    """Indicadores agregados sobre todas as edições disponíveis."""
    resultado = {"cv": "—", "tendencia": "—", "p90p10": "—", "grupos": "—",
                 "grupos_desc": "Sem dados suficientes para esta dimensão."}
    base = dados.get("desigualdade", pd.DataFrame())
    if not base.empty and {"ano", "disciplina", "cv_municipal_pct"}.issubset(base.columns):
        s = base.loc[base["disciplina"].eq(disciplina)].copy()
        s["ano"] = pd.to_numeric(s["ano"], errors="coerce")
        s["cv_municipal_pct"] = pd.to_numeric(s["cv_municipal_pct"], errors="coerce")
        s = s.dropna(subset=["ano", "cv_municipal_pct"]).sort_values("ano")
        if not s.empty:
            x = s["ano"].to_numpy(dtype=float)
            y = s["cv_municipal_pct"].to_numpy(dtype=float)
            resultado["cv"] = f"{fmt_num(float(y.mean()), 2)}%"
            if len(s) > 1:
                inclinacao = float(np.polyfit(x, y, 1)[0])
                resultado["tendencia"] = (
                    f"+{fmt_num(inclinacao, 2)} p.p./ano"
                    if inclinacao > 0
                    else f"{fmt_num(inclinacao, 2)} p.p./ano"
                )
            if "p90_p10" in s.columns:
                p = pd.to_numeric(s["p90_p10"], errors="coerce").dropna()
                if not p.empty:
                    resultado["p90p10"] = fmt_num(float(p.mean()), 1)

    grupos = dados.get("medias_grupos", pd.DataFrame())
    obrigatorias = {"ano", "disciplina", "dimensao", "grupo", "media"}
    if not grupos.empty and obrigatorias.issubset(grupos.columns):
        g = grupos.loc[
            grupos["disciplina"].eq(disciplina) & grupos["dimensao"].eq(dimensao)
        ].copy()
        g["ano"] = pd.to_numeric(g["ano"], errors="coerce")
        g["media"] = pd.to_numeric(g["media"], errors="coerce")
        g = g.dropna(subset=["ano", "media", "grupo"])
        if not g.empty:
            amplitudes = g.groupby("ano")["media"].agg(lambda v: v.max() - v.min()).dropna()
            if not amplitudes.empty:
                resultado["grupos"] = fmt_num(float(amplitudes.mean()), 1)
                resultado["grupos_desc"] = f"Amplitude média anual · {dimensao.lower()}."
    return resultado


def _figura_a_cv_pontual(dados: dict, ano: int, disciplina: str) -> go.Figure:
    """A: um ponto por edição, com tendência linear tracejada."""
    s = _serie_cv(dados, ano, disciplina)
    if s.empty:
        return figura_vazia("Sem dados de CV para este recorte.", 340)
    cor = "#D97732"
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=s["ano"], y=s["cv_municipal_pct"], mode="markers",
        marker={"size": 10, "color": cor, "line": {"width": 1.5, "color": "white"}},
        customdata=s[["n_municipios"]].to_numpy(), name="CV anual",
        hovertemplate="<b>%{x}</b><br>CV: %{y:.2f}%<br>Municípios: %{customdata[0]}<extra></extra>",
    ))
    if len(s) > 1:
        x = s["ano"].astype(float).to_numpy()
        y = s["cv_municipal_pct"].astype(float).to_numpy()
        coef = np.polyfit(x, y, 1)
        xx = np.linspace(x.min(), x.max(), 100)
        fig.add_trace(go.Scatter(
            x=xx, y=np.polyval(coef, xx), mode="lines",
            line={"color": "#E7A77C", "width": 2, "dash": "dash"},
            name="Tendência linear", hoverinfo="skip",
        ))
    ultimo = s.iloc[-1]
    fig.add_annotation(
        x=ultimo["ano"], y=ultimo["cv_municipal_pct"],
        text=f"{ultimo['cv_municipal_pct']:.2f}%".replace(".", ","),
        showarrow=True, arrowhead=0, ax=0, ay=-25,
        font={"size": 10, "color": cor}, bgcolor="white",
    )
    fig.update_layout(
        height=340, margin={"l": 45, "r": 15, "t": 12, "b": 38},
        xaxis_title="Ano", yaxis_title="CV (%)", showlegend=False,
    )
    padronizar_figura(fig, altura=340, legenda=False)
    return fig


def _figura_b_pontos_municipais(dados: dict, ano: int, disciplina: str) -> go.Figure:
    """B: um ponto por município/ano e média estadual ponderada como referência."""
    base = dados.get("desempenho", pd.DataFrame())
    obrigatorias = {"ano", "disciplina", "media_ponderada", "CO_MUNICIPIO_TERRITORIO"}
    if base.empty or not obrigatorias.issubset(base.columns):
        return figura_vazia("Dados municipais necessários não estão disponíveis.", 340)
    d = base.loc[base["disciplina"].eq(disciplina)].copy()
    d["ano"] = pd.to_numeric(d["ano"], errors="coerce")
    d["media_ponderada"] = pd.to_numeric(d["media_ponderada"], errors="coerce")
    d = d.loc[d["ano"].le(int(ano))].dropna(
        subset=["ano", "media_ponderada", "CO_MUNICIPIO_TERRITORIO"]
    )
    if "elegivel_analise_principal" in d.columns:
        d = d.loc[d["elegivel_analise_principal"].fillna(False)]
    if d.empty:
        return figura_vazia("Não há médias municipais elegíveis neste recorte.", 340)

    # Pequeno deslocamento horizontal determinístico apenas para reduzir sobreposição.
    cod = d["CO_MUNICIPIO_TERRITORIO"].astype(str)
    desloc = cod.map(lambda v: ((sum(ord(c) for c in v) % 9) - 4) * 0.025)
    d["ano_jitter"] = d["ano"] + desloc
    nome = "NO_MUNICIPIO_TERRITORIO" if "NO_MUNICIPIO_TERRITORIO" in d.columns else "CO_MUNICIPIO_TERRITORIO"
    d["municipio_hover"] = d[nome].astype(str)

    cor_disciplina = CORES_DISCIPLINAS.get(ROTULOS_DISCIPLINAS.get(disciplina, disciplina), CORES_DISCIPLINAS.get(disciplina, "#FFA600"))
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=d["ano_jitter"], y=d["media_ponderada"], mode="markers",
        marker={"size": 6, "color": cor_disciplina, "line": {"width": 0}},
        customdata=d[["municipio_hover", "ano"]].to_numpy(), name="Municípios",
        hovertemplate="<b>%{customdata[0]}</b><br>Ano: %{customdata[1]}<br>Média: %{y:.1f}<extra></extra>",
    ))
    if "n_validos" in d.columns:
        d["n_validos"] = pd.to_numeric(d["n_validos"], errors="coerce").fillna(0)
        d["_produto"] = d["media_ponderada"] * d["n_validos"]
        resumo = d.groupby("ano", as_index=False).agg(soma=("_produto", "sum"), n=("n_validos", "sum"))
        resumo["media_estadual"] = resumo["soma"] / resumo["n"].replace(0, np.nan)
    else:
        resumo = d.groupby("ano", as_index=False)["media_ponderada"].mean().rename(columns={"media_ponderada": "media_estadual"})
    resumo = resumo.dropna(subset=["ano", "media_estadual"]).sort_values("ano")
    if len(resumo) > 1:
        x_tend = resumo["ano"].astype(float).to_numpy()
        y_tend = resumo["media_estadual"].astype(float).to_numpy()
        coef = np.polyfit(x_tend, y_tend, 1)
        xx = np.linspace(x_tend.min(), x_tend.max(), 100)
        fig.add_trace(go.Scatter(
            x=xx, y=np.polyval(coef, xx), mode="lines",
            line={"color": cor_disciplina, "width": 2.6, "dash": "dash"},
            name="Tendência linear da média estadual",
            hovertemplate="Ano: %{x:.0f}<br>Tendência: %{y:.1f}<extra></extra>",
        ))
    else:
        fig.add_trace(go.Scatter(
            x=resumo["ano"], y=resumo["media_estadual"], mode="markers",
            marker={"size": 7, "color": cor_disciplina}, name="Média estadual",
            hovertemplate="<b>%{x}</b><br>Média estadual: %{y:.1f}<extra></extra>",
        ))
    fig.update_layout(
        height=340, margin={"l": 45, "r": 15, "t": 12, "b": 38},
        xaxis_title="Ano", yaxis_title="Média municipal", showlegend=False,
    )
    padronizar_figura(fig, altura=340, legenda=False)
    return fig


def criar_figura_comparacao(dados: dict, ano: int, disciplina: str) -> go.Figure:
    """Duas alternativas lado a lado em uma única figura/ID de callback."""
    a = _figura_a_cv_pontual(dados, ano, disciplina)
    b = _figura_b_pontos_municipais(dados, ano, disciplina)
    if not a.data or not b.data:
        # Mantém a figura A se a base municipal não estiver disponível.
        return a
    fig = make_subplots(
        rows=1, cols=2, horizontal_spacing=0.13,
        subplot_titles=("A · CV anual e tendência", "B · Médias de cada município"),
    )
    for trace in a.data:
        fig.add_trace(trace, row=1, col=1)
    for trace in b.data:
        fig.add_trace(trace, row=1, col=2)
    fig.update_xaxes(title_text="Ano", row=1, col=1)
    fig.update_yaxes(title_text="CV (%)", row=1, col=1)
    fig.update_xaxes(title_text="Ano", row=1, col=2)
    fig.update_yaxes(title_text="Média municipal", row=1, col=2)
    fig.update_layout(
        height=390, margin={"l": 48, "r": 25, "t": 48, "b": 45},
        showlegend=False, hovermode="closest",
    )
    padronizar_figura(fig, altura=390, legenda=False)
    return fig




# Compatibilidade temporária com callbacks anteriores da Página 03.
INDICADORES_DESIGUALDADE = {"cv_municipal_pct": "Coeficiente de variação"}

def criar_figura_indicador(dados, ano, disciplina, indicador="cv_municipal_pct"):
    # Visualização definitiva escolhida: distribuição das médias municipais (B).
    return _figura_b_pontos_municipais(dados, ano, disciplina)

def criar_tabela_indicadores(dados, ano, disciplina):
    return html.Div()


def criar_figura_amplitudes(dados: dict, ano: int, disciplina: str, dimensao: str) -> go.Figure:
    """Dispersão categórica: um ponto por categoria e ano, colorido pela paleta oficial."""
    base = dados.get("medias_grupos", pd.DataFrame())
    if base.empty:
        return figura_vazia("Médias por categoria não disponíveis. Confira a preparação dos dados do Eixo 6.", 310)

    s = base.loc[
        base["disciplina"].eq(disciplina)
        & base["dimensao"].eq(dimensao)
        & pd.to_numeric(base["ano"], errors="coerce").le(int(ano))
    ].copy()
    if s.empty:
        return figura_vazia("Não há médias de categorias disponíveis para esta dimensão.", 310)

    s["ano"] = pd.to_numeric(s["ano"], errors="coerce")
    s["media"] = pd.to_numeric(s["media"], errors="coerce")
    s["n_validos"] = pd.to_numeric(s["n_validos"], errors="coerce")
    s["grupo"] = s["grupo"].astype("string").str.strip()
    s = s.dropna(subset=["ano", "media", "grupo"])

    if dimensao == "Faixa etária":
        paleta = CORES_FAIXA_ETARIA
        ordem = ["<17", "17–20", "21–25", "26–40", ">40"]
    elif dimensao == "Dependência administrativa":
        paleta = CORES_DEPENDENCIA
        ordem = ["Federal", "Estadual", "Municipal", "Privada", "Pública"]
    else:
        paleta = CORES_SEXO
        ordem = ["Feminino", "Masculino"]

    categorias_presentes = s["grupo"].dropna().unique().tolist()
    categorias = [c for c in ordem if c in categorias_presentes]
    categorias += sorted(c for c in categorias_presentes if c not in categorias)
    if not categorias:
        return figura_vazia("Não há categorias válidas para exibir.", 310)

    # Aceita diferenças de caixa/acentuação entre os rótulos da base e a paleta oficial.
    mapa_cores = {str(k).casefold(): v for k, v in paleta.items()}
    mapa_cores.update({
        "publica": CORES_DEPENDENCIA.get("Pública", "#345995"),
        "pública": CORES_DEPENDENCIA.get("Pública", "#345995"),
        "nao informado": "#A0A0A0",
        "não informado": "#A0A0A0",
    })

    fig = go.Figure()
    n_cat = len(categorias)
    offsets = np.linspace(-0.12, 0.12, n_cat) if n_cat > 1 else [0.0]
    for categoria, offset in zip(categorias, offsets):
        g = s.loc[s["grupo"].eq(categoria)].sort_values("ano")
        if g.empty:
            continue
        cor = mapa_cores.get(str(categoria).casefold(), "#A0A0A0")
        custom = np.column_stack([
            g["grupo"].astype(str).to_numpy(),
            g["n_validos"].fillna(0).to_numpy(),
            g["ano"].astype(int).to_numpy(),
        ])
        fig.add_trace(go.Scatter(
            x=g["ano"] + offset,
            y=g["media"],
            mode="markers",
            name=str(categoria),
            marker={
                "size": 9,
                "color": cor,
                "opacity": 0.88,
                "line": {"width": 1.1, "color": "#FFFFFF"},
                "symbol": "circle",
            },
            customdata=custom,
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>Ano: %{customdata[2]}"
                "<br>Média: %{y:.1f}<br>Notas válidas: %{customdata[1]:,.0f}<extra></extra>"
            ),
        ))

    fig.update_layout(
        height=310,
        margin={"l": 48, "r": 18, "t": 12, "b": 38},
        xaxis_title="Ano",
        yaxis_title="Média do grupo",
        showlegend=True,
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
            "title": {"text": ""},
        },
        hovermode="closest",
    )
    padronizar_figura(fig, altura=330, legenda=True)
    return fig


def resumo_qualitativo(dados: dict, ano: int, disciplina: str) -> str:
    return resumo_kpis_desigualdade(dados, ano, disciplina)[3]


def criar_layout_modulo3(dados: dict, ano: int, disciplina: str):
    kpis_periodo = resumo_kpis_periodo(dados, disciplina, "Faixa etária")
    return html.Section([
        html.Div([
            dcc.Dropdown(
                id="p3-indicador-desigualdade",
                options=[{"label": "CV", "value": "cv_municipal_pct"}],
                value="cv_municipal_pct",
                style={"display": "none"},
            ),
            html.Div(id="p3-tabela-desigualdade", style={"display": "none"}),
            html.Div([
                html.Div([
                    html.Div([
                        html.Div("03", className="p3-numero-secao"),
                        html.Div([
                            html.H2("Desigualdade e diferenças entre grupos"),
                            html.P("Distribuição das médias municipais e comparação do desempenho entre grupos."),
                        ], className="section-heading"),
                    ], className="p3-cabecalho-secao"),

                ], className="p3-m3-top-identificacao"),
                html.Div([
                    html.Div([
                        html.Span("01 · DISPERSÃO TERRITORIAL", className="p3-m3-kpi-group-title"),
                        html.Span("Indicadores do gráfico da esquerda", className="p3-m3-kpi-group-subtitle"),
                    ], className="p3-m3-kpi-group-heading"),
                    html.Div([
                        html.Div([
                            html.Div("CV médio do período", className="p3-m3-kpi-label"),
                            html.Div(kpis_periodo["cv"], id="p3-m3-kpi-cv-periodo", className="p3-m3-kpi-value"),
                            html.Div("Dispersão relativa municipal", className="p3-m3-kpi-help"),
                        ], className="p3-m3-kpi-card"),
                        html.Div([
                            html.Div("Tendência da dispersão", className="p3-m3-kpi-label"),
                            html.Div(kpis_periodo["tendencia"], id="p3-m3-kpi-tendencia", className="p3-m3-kpi-value"),
                            html.Div("Inclinação da série histórica do CV", className="p3-m3-kpi-help"),
                        ], className="p3-m3-kpi-card"),
                        html.Div([
                            html.Div("Amplitude municipal média", className="p3-m3-kpi-label"),
                            html.Div(kpis_periodo["p90p10"], id="p3-m3-kpi-p90p10", className="p3-m3-kpi-value"),
                            html.Div("P90–P10 das médias municipais", className="p3-m3-kpi-help"),
                        ], className="p3-m3-kpi-card"),
                    ], className="p3-m3-kpi-items"),
                ], className="p3-m3-kpi-group p3-m3-kpi-territorial"),
                html.Div([
                    html.Div([
                        html.Span("02 · DESEMPENHO POR GRUPOS", className="p3-m3-kpi-group-title"),
                        html.Span("Indicador do gráfico da direita", className="p3-m3-kpi-group-subtitle"),
                    ], className="p3-m3-kpi-group-heading"),
                    html.Div([
                        html.Div([
                            html.Div("Diferença média entre grupos", className="p3-m3-kpi-label"),
                            html.Div(kpis_periodo["grupos"], id="p3-m3-kpi-grupos", className="p3-m3-kpi-value"),
                            html.Div(kpis_periodo["grupos_desc"], id="p3-m3-kpi-grupos-desc", className="p3-m3-kpi-help"),
                        ], className="p3-m3-kpi-card p3-m3-kpi-card-purple"),
                    ], className="p3-m3-kpi-items p3-m3-kpi-items-single"),
                    html.Div("Acompanha a dimensão selecionada no gráfico.", className="p3-m3-kpi-group-foot"),
                ], className="p3-m3-kpi-group p3-m3-kpi-groups"),
            ], className="p3-m3-top-row"),
            html.Div([
                html.Div([
                    html.Div([
                        html.Div("01 · Dispersão territorial", className="p3-m3-eyebrow"),
                        html.Div(
                            f"Como as médias municipais de {ROTULOS_DISCIPLINAS.get(disciplina, disciplina)} se distribuem?",
                            id="p3-m3-titulo-municipal",
                            className="p3-grafico-titulo2",
                        ),
                        html.Div(
                            "Cada ponto representa um município. A reta tracejada mostra a tendência linear das médias estaduais anuais ponderadas.",
                            className="p3-grafico-subtitulo",
                        ),
                    ], className="p3-m3-card-header"),
                    graph("p3-grafico-desigualdade", _figura_b_pontos_municipais(dados, ano, disciplina), 330),
                    html.Div(
                        resumo_qualitativo(dados, ano, disciplina),
                        id="p3-resumo-desigualdade",
                        className="p3-m3-insight",
                    ),
                ], className="content-card p3-card p3-m3-card"),
                html.Div([
                    html.Div([
                        html.Div("02 · Desempenho por grupos", className="p3-m3-eyebrow purple"),
                        html.Div([
                            html.Div(
                                "Médias estaduais por faixa etária",
                                id="p3-m3-titulo-grupos",
                                className="p3-grafico-titulo2",
                            ),
                            dcc.RadioItems(
                                id="p3-dimensao-grupo",
                                options=[{"label": v, "value": k} for k, v in DIMENSOES_GRUPOS.items()],
                                value="Faixa etária",
                                inline=True,
                                className="p3-segmented-control p3-segmented-dimensao",
                            ),
                        ], className="p3-m3-titulo-controle-row"),
                        html.Div(
                            "Cada ponto representa a média estadual ponderada de uma categoria em cada edição.",
                            className="p3-grafico-subtitulo",
                        ),
                    ], className="p3-m3-card-header"),
                    graph("p3-grafico-amplitudes", criar_figura_amplitudes(dados, ano, disciplina, "Faixa etária"), 330),
                    html.Div(
                        "As cores identificam as categorias; pequenos deslocamentos horizontais evitam a sobreposição dos pontos.",
                        className="p3-m3-insight",
                    ),
                ], className="content-card p3-card p3-m3-card"),
            ], className="p3-m3-grid"),
            html.Div(
                "A dispersão municipal e as médias por grupo descrevem dimensões distintas do desempenho. As médias dos grupos não representam notas individuais.",
                className="p3-m3-method",
            ),
        ], className="p3-modulo-corpo p3-m3-body"),
    ], className="module-section p3-module-section")