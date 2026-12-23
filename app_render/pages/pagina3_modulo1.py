"""Módulo 1 — Evolução histórica do desempenho (Eixo Q5)
.update :15/12/2026
"""
from __future__ import annotations

import unicodedata

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from scipy import stats
from dash import dcc, html

from dash_utils.ufs import CAPITAIS_UFS

from pages.pagina3_componentes import (
    cartao_kpi, figura_vazia, fmt_int, fmt_num, fmt_pct,
    graph, nota, padronizar_figura, secao, seletor_rotulado, tabela_simples,
)

ANO_MUDANCA_METODOLOGICA = 2009
CORES_MUNICIPIOS = ["#009E73", "#E69F00", "#7A5195", "#56B4E9", "#D55E00"]


def _regressao_linear(x, y):
    """Retorna inclinação, intercepto, p-valor e R² de uma regressão simples."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mascara = np.isfinite(x) & np.isfinite(y)
    x, y = x[mascara], y[mascara]
    if len(x) < 2 or np.unique(x).size < 2:
        return None
    resultado = stats.linregress(x, y)
    return {
        "inclinacao": float(resultado.slope),
        "intercepto": float(resultado.intercept),
        "p_valor": float(resultado.pvalue),
        "r2": float(resultado.rvalue ** 2),
        "n": int(len(x)),
    }


def _modelo_segmentado(anos, valores):
    """Modelo y = b0 + b1*t + b2*pos2009 + b3*t_pos2009."""
    x = np.asarray(anos, dtype=float)
    y = np.asarray(valores, dtype=float)
    mascara = np.isfinite(x) & np.isfinite(y)
    x, y = x[mascara], y[mascara]
    if len(x) < 5 or np.unique(x).size < 4:
        return None

    t = x - ANO_MUDANCA_METODOLOGICA
    pos = (x >= ANO_MUDANCA_METODOLOGICA).astype(float)
    t_pos = t * pos
    matriz = np.column_stack([np.ones(len(x)), t, pos, t_pos])
    beta, _, _, _ = np.linalg.lstsq(matriz, y, rcond=None)
    residuos = y - matriz @ beta
    gl = len(y) - matriz.shape[1]
    if gl <= 0:
        return None
    mse = float(np.sum(residuos ** 2) / gl)
    cov = mse * np.linalg.pinv(matriz.T @ matriz)
    erro_b2 = float(np.sqrt(max(cov[2, 2], 0)))
    if erro_b2 > 0:
        t_b2 = float(beta[2] / erro_b2)
        p_b2 = float(2 * stats.t.sf(abs(t_b2), gl))
    else:
        p_b2 = float("nan")
    ss_total = float(np.sum((y - y.mean()) ** 2))
    r2 = 1 - float(np.sum(residuos ** 2)) / ss_total if ss_total > 0 else float("nan")
    return {
        "inclinacao_pre": float(beta[1]),
        "inclinacao_pos": float(beta[1] + beta[3]),
        "degrau_2009": float(beta[2]),
        "p_degrau": p_b2,
        "r2": r2,
    }


def _formatar_p(valor):
    if valor is None or not np.isfinite(valor):
        return "—"
    if valor < 0.001:
        return "< 0,001"
    return fmt_num(valor, 3)


def _serie_disciplina(dados: dict, disciplina: str) -> pd.DataFrame:
    serie = dados.get("serie", pd.DataFrame())
    if serie.empty:
        return pd.DataFrame()
    return (
        serie.loc[serie["disciplina"].eq(disciplina)]
        .sort_values("ano")
        .dropna(subset=["ano", "media_ponderada_estadual"])
        .copy()
    )


def _desempenho_disciplina(dados: dict, disciplina: str) -> pd.DataFrame:
    base = dados.get("desempenho", pd.DataFrame())
    if base.empty:
        return pd.DataFrame()
    base = base.loc[
        base["disciplina"].eq(disciplina)
        & base["elegivel_analise_principal"].fillna(False)
    ].copy()
    if base.empty:
        return base
    base["ano"] = pd.to_numeric(base["ano"], errors="coerce")
    base["media_ponderada"] = pd.to_numeric(base["media_ponderada"], errors="coerce")
    for coluna in ("n_validos", "n_participantes"):
        if coluna in base.columns:
            base[coluna] = pd.to_numeric(base[coluna], errors="coerce")
    return base.dropna(subset=["ano", "media_ponderada"]).sort_values("ano")


def _media_ponderada_periodo(df: pd.DataFrame, coluna_media: str, coluna_n: str) -> float:
    """Calcula média agregada ponderada pelo número de notas válidas."""
    if df.empty or coluna_media not in df or coluna_n not in df:
        return np.nan
    media = pd.to_numeric(df[coluna_media], errors="coerce")
    pesos = pd.to_numeric(df[coluna_n], errors="coerce")
    validos = media.notna() & pesos.notna() & pesos.gt(0)
    if not validos.any():
        return np.nan
    return float((media[validos] * pesos[validos]).sum() / pesos[validos].sum())


def _cartao_media_dupla(media_total: float, media_recente: float, periodo_total: str, periodo_recente: str):
    """Cartão único com média histórica principal e média recente secundária."""
    return html.Div(
        [
            html.P("Média estadual", className="kpi-titulo"),
            html.Div(
                [
                    html.Div(
                        [
                            html.Span("Todo o período", className="p3-kpi-periodo-label"),
                            html.Div(fmt_num(media_total), className="p3-kpi-valor-principal"),
                            html.Span(periodo_total, className="p3-kpi-periodo-data"),
                        ],
                        className="p3-kpi-media-bloco p3-kpi-media-historica",
                    ),
                    html.Div(className="p3-kpi-media-separador"),
                    html.Div(
                        [
                            html.Span("Últimos 4 anos", className="p3-kpi-periodo-label"),
                            html.Div(fmt_num(media_recente), className="p3-kpi-valor-recente"),
                            html.Span(periodo_recente, className="p3-kpi-periodo-data"),
                        ],
                        className="p3-kpi-media-bloco p3-kpi-media-recente",
                    ),
                ],
                className="p3-kpi-duas-medias",
            ),
            html.P("Médias ponderadas pelo número de notas válidas", className="kpi-descricao"),
        ],
        className="kpi-card p3-kpi-card-media",
    )


def _resumo_kpis(dados: dict, disciplina: str, ano_referencia: int | None = None):
    s = _serie_disciplina(dados, disciplina)
    if s.empty:
        return [
            _cartao_media_dupla(np.nan, np.nan, "Sem dados", "Sem dados"),
            cartao_kpi("Variação acumulada estadual", "—", "Sem dados disponíveis"),
            cartao_kpi("Inclinação estadual", "—", "Sem série histórica disponível"),
        ], "Sem cobertura histórica para a disciplina selecionada."

    s = s.sort_values("ano").copy()
    reg = _regressao_linear(s["ano"], s["media_ponderada_estadual"])
    inclinacao = reg["inclinacao"] if reg else np.nan
    media_periodo = _media_ponderada_periodo(s, "media_ponderada_estadual", "n_validos")

    ano_fim = int(ano_referencia) if ano_referencia is not None else int(s["ano"].max())
    inicio_janela = ano_fim - 3
    recente = s.loc[s["ano"].between(inicio_janela, ano_fim)].copy()
    media_recente = _media_ponderada_periodo(recente, "media_ponderada_estadual", "n_validos")
    if not recente.empty:
        periodo_recente = f"{inicio_janela}–{ano_fim}"
        if recente["ano"].nunique() < 4:
            periodo_recente += f" · {recente['ano'].nunique()}/4 edições"
    else:
        periodo_recente = f"{inicio_janela}–{ano_fim} · sem cobertura"

    primeiro, ultimo = s.iloc[0], s.iloc[-1]
    variacao = (
        (ultimo["media_ponderada_estadual"] / primeiro["media_ponderada_estadual"] - 1) * 100
        if primeiro["media_ponderada_estadual"] != 0 else np.nan
    )
    cards = [
        _cartao_media_dupla(
            media_periodo, media_recente,
            f"{int(s['ano'].min())}–{int(s['ano'].max())}", periodo_recente,
        ),
        cartao_kpi(
            "Variação acumulada estadual", fmt_pct(variacao, sinal=True),
            f"{int(primeiro['ano'])} → {int(ultimo['ano'])}",
        ),
        cartao_kpi(
            "Inclinação estadual", f"{'+' if np.isfinite(inclinacao) and inclinacao > 0 else ''}{fmt_num(inclinacao)}",
            "Pontos por ano · tendência linear no período",
        ),
    ]
    subtitulo = (
        f"Série histórica disponível: {int(s['ano'].min())}–{int(s['ano'].max())}. "
        "Média estadual ponderada pelo número de notas válidas em cada ano."
    )
    return cards, subtitulo


def criar_figura_evolucao(
    dados: dict, ano: int | None, disciplina: str, municipios: list[str] | None = None
) -> go.Figure:
    """Série estadual e municipal para todo o período disponível."""
    s = _serie_disciplina(dados, disciplina)
    if s.empty:
        return figura_vazia("Não há série histórica disponível para esta disciplina.", 410)

    fig = go.Figure()
    reg_estado = _regressao_linear(s["ano"], s["media_ponderada_estadual"])
    fig.add_trace(go.Scatter(
        x=s["ano"], y=s["media_ponderada_estadual"],
        mode="lines+markers", name="Média estadual",
        line={"color": "#111827", "width": 3},
        marker={"size": 6, "color": "#111827"},
        customdata=s[["n_validos", "n_municipios"]].to_numpy(),
        hovertemplate=(
            "<b>%{x}</b><br>Média estadual: %{y:.1f}"
            "<br>Notas válidas: %{customdata[0]:,.0f}"
            "<br>Municípios elegíveis: %{customdata[1]:.0f}<extra></extra>"
        ),
    ))
    if reg_estado:
        xfit = np.array([s["ano"].min(), s["ano"].max()], dtype=float)
        fig.add_trace(go.Scatter(
            x=xfit, y=reg_estado["intercepto"] + reg_estado["inclinacao"] * xfit,
            mode="lines", name="Tendência — estado", showlegend=False,
            line={"color": "#64748b", "width": 2, "dash": "dash"},
            hoverinfo="skip",
        ))

    selecionados = [str(x) for x in (municipios or [])][:5]
    # Sem municípios selecionados, a série estadual já atende ao gráfico;
    # evita filtrar/copiar o DataFrame municipal e construir o mapa de nomes.
    if selecionados:
        base = _desempenho_disciplina(dados, disciplina)
        if not base.empty:
            base["_codigo_str"] = base["CO_MUNICIPIO_TERRITORIO"].astype(str)
            opcoes_nome = (
                base[["_codigo_str", "NO_MUNICIPIO_TERRITORIO"]]
                .drop_duplicates().set_index("_codigo_str")["NO_MUNICIPIO_TERRITORIO"].to_dict()
            )
            for idx, codigo in enumerate(selecionados):
                mun = base.loc[base["_codigo_str"].eq(codigo)].sort_values("ano")
                if mun.empty:
                    continue
                cor = CORES_MUNICIPIOS[idx % len(CORES_MUNICIPIOS)]
                nome = str(opcoes_nome.get(codigo, codigo)).title()
                fig.add_trace(go.Scatter(
                    x=mun["ano"], y=mun["media_ponderada"],
                    mode="lines+markers", name=nome,
                    line={"color": cor, "width": 1.8},
                    marker={"size": 5, "color": cor},
                    customdata=mun[["n_participantes", "n_validos"]].to_numpy(),
                    hovertemplate=(
                        f"<b>{nome}</b> · %{{x}}<br>Média municipal: %{{y:.1f}}"
                        "<br>Participantes: %{customdata[0]:,.0f}"
                        "<br>Notas válidas: %{customdata[1]:,.0f}<extra></extra>"
                    ),
                ))
                reg = _regressao_linear(mun["ano"], mun["media_ponderada"])
                if reg:
                    xfit = np.array([mun["ano"].min(), mun["ano"].max()], dtype=float)
                    fig.add_trace(go.Scatter(
                        x=xfit, y=reg["intercepto"] + reg["inclinacao"] * xfit,
                        mode="lines", name=f"Tendência — {nome}", showlegend=False,
                        line={"color": cor, "width": 1.8, "dash": "dash"},
                        hoverinfo="skip",
                    ))

    anos_disponiveis = s["ano"].astype(int).tolist()
    if anos_disponiveis and min(anos_disponiveis) < ANO_MUDANCA_METODOLOGICA <= max(anos_disponiveis):
        fig.add_vline(
            x=ANO_MUDANCA_METODOLOGICA, line_dash="dot",
            line_width=1.4, line_color="#94a3b8",
        )
        fig.add_annotation(
            x=ANO_MUDANCA_METODOLOGICA, y=1, yref="paper",
            text="Mudança de metodologia · 2009", showarrow=False,
            xanchor="left", yanchor="bottom",
            font={"size": 10, "color": "#64748b"},
        )

    padronizar_figura(fig, altura=420, legenda=True)
    fig.update_layout(
        margin={"l": 48, "r": 20, "t": 64, "b": 42},
        hovermode="x unified",
        yaxis_title="Média", xaxis_title="Ano",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
    )
    return fig


def _normalizar_nome_municipio(valor: object) -> str:
    if pd.isna(valor):
        return ""
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    return " ".join(texto.upper().strip().split())


def criar_comparacao_inclinacoes(dados: dict, disciplina: str, municipios: list[str] | None):
    """Compara inclinações lineares e variações acumuladas dos municípios selecionados."""
    selecionados = [str(x) for x in (municipios or [])][:5]
    if not selecionados:
        return html.Div(
            "Selecione até cinco municípios no gráfico para comparar suas inclinações.",
            className="p3-sem-dados",
        )

    base = _desempenho_disciplina(dados, disciplina)
    if base.empty:
        return html.Div(
            "Não há desempenho municipal disponível para os municípios selecionados.",
            className="p3-sem-dados",
        )

    base["_codigo_str"] = base["CO_MUNICIPIO_TERRITORIO"].astype(str)
    nomes = (
        base[["_codigo_str", "NO_MUNICIPIO_TERRITORIO"]]
        .drop_duplicates().set_index("_codigo_str")["NO_MUNICIPIO_TERRITORIO"].to_dict()
    )
    linhas = []
    for idx, codigo in enumerate(selecionados):
        mun = base.loc[base["_codigo_str"].eq(codigo)].sort_values("ano").copy()
        if len(mun) < 2:
            continue
        reg = _regressao_linear(mun["ano"], mun["media_ponderada"])
        if not reg:
            continue
        primeiro, ultimo = mun.iloc[0], mun.iloc[-1]
        variacao = (
            (float(ultimo["media_ponderada"]) / float(primeiro["media_ponderada"]) - 1) * 100
            if float(primeiro["media_ponderada"]) != 0 else np.nan
        )
        linhas.append({
            "municipio": str(nomes.get(codigo, codigo)).title(),
            "inclinacao": reg["inclinacao"],
            "variacao": variacao,
            "cor": CORES_MUNICIPIOS[idx % len(CORES_MUNICIPIOS)],
        })
    if not linhas:
        return html.Div("Não há observações suficientes para calcular as inclinações.", className="p3-sem-dados")

    linhas.sort(key=lambda item: item["inclinacao"], reverse=True)
    minimo = min(0.0, min(item["inclinacao"] for item in linhas))
    maximo = max(0.0, max(item["inclinacao"] for item in linhas))
    amplitude = maximo - minimo
    zero_pct = (abs(minimo) / amplitude * 100) if amplitude > 0 else 0.0
    if minimo >= 0:
        zero_pct = 0.0
    elif maximo <= 0:
        zero_pct = 100.0

    filhos = [
        html.Div(
            [
                html.Div("Município", className="p3-barra-col-titulo p3-barra-municipio"),
                html.Div("Inclinação (pontos/ano)", className="p3-barra-col-titulo p3-barra-inclinacao"),
                html.Div("Variação no período", className="p3-barra-col-titulo p3-barra-variacao"),
            ],
            className="p3-comparacao-cabecalho",
        )
    ]
    for item in linhas:
        valor = item["inclinacao"]
        if amplitude > 0:
            largura = abs(valor) / amplitude * 100
            esquerda = zero_pct if valor >= 0 else zero_pct - largura
        else:
            largura, esquerda = 0, 0
        texto_valor = f"{'+' if valor > 0 else ''}{fmt_num(valor)}"
        barra = html.Div(
            [
                html.Div(
                    texto_valor,
                    className="p3-barra-valor",
                    style={"left": f"{esquerda}%", "width": f"{largura}%", "backgroundColor": item["cor"]},
                ),
                html.Div(className="p3-barra-zero", style={"left": f"{zero_pct}%"}),
            ],
            className="p3-barra-trilho",
        )
        filhos.append(
            html.Div(
                [
                    html.Div(item["municipio"], className="p3-barra-municipio"),
                    html.Div(barra, className="p3-barra-inclinacao"),
                    html.Div(fmt_pct(item["variacao"], sinal=True), className="p3-barra-variacao"),
                ],
                className="p3-comparacao-linha",
            )
        )
    return html.Div(filhos, className="p3-comparacao-inclinacoes")


def _comparacao_capital_dados(dados: dict, uf: str, disciplina: str):
    """Retorna médias da capital e do estado no mesmo conjunto de anos."""
    capital_info = CAPITAIS_UFS.get(str(uf).strip().upper())
    if not capital_info:
        return None
    capital_nomes = {_normalizar_nome_municipio(nome) for nome in capital_info}
    base = _desempenho_disciplina(dados, disciplina)
    serie = _serie_disciplina(dados, disciplina)
    if base.empty or serie.empty or "NO_MUNICIPIO_TERRITORIO" not in base:
        return None

    base = base.copy()
    base["_nome_normalizado"] = base["NO_MUNICIPIO_TERRITORIO"].map(_normalizar_nome_municipio)
    capital = base.loc[base["_nome_normalizado"].isin(capital_nomes)].copy()
    if capital.empty:
        return None

    capital["_soma"] = pd.to_numeric(capital["media_ponderada"], errors="coerce") * pd.to_numeric(capital["n_validos"], errors="coerce")
    capital_ano = capital.groupby("ano", as_index=False).agg(
        soma_ponderada=("_soma", "sum"), n_validos=("n_validos", "sum")
    )
    anos_comuns = set(capital_ano.loc[capital_ano["n_validos"].gt(0), "ano"].astype(int)) & set(serie["ano"].astype(int))
    if not anos_comuns:
        return None
    capital_ano = capital_ano.loc[capital_ano["ano"].astype(int).isin(anos_comuns)].copy()
    estado_anos = serie.loc[serie["ano"].astype(int).isin(anos_comuns)].copy()
    media_capital = float(capital_ano["soma_ponderada"].sum() / capital_ano["n_validos"].sum())
    media_estado = float(estado_anos["soma_ponderada"].sum() / estado_anos["n_validos"].sum())
    diferenca = media_capital - media_estado
    percentual = (diferenca / media_estado * 100) if media_estado else np.nan
    nome_capital = str(capital_info[0])
    return {
        "capital": nome_capital,
        "media_capital": media_capital,
        "media_estado": media_estado,
        "diferenca": diferenca,
        "percentual": percentual,
        "ano_inicio": min(anos_comuns),
        "ano_fim": max(anos_comuns),
    }


def criar_comparacao_capital(dados: dict, uf: str, disciplina: str):
    """Bloco descritivo Capital x Estado, sem geração de insights contextuais."""
    resumo = _comparacao_capital_dados(dados, uf, disciplina)
    if resumo is None:
        return html.Div(
            "Não há dados elegíveis suficientes para comparar a capital e a média estadual no período comum.",
            className="p3-sem-dados",
        )

    diferenca = resumo["diferenca"]
    percentual = resumo["percentual"]
    if diferenca > 0:
        direcao = "acima"
        cor = "p3-comparacao-positiva"
    elif diferenca < 0:
        direcao = "abaixo"
        cor = "p3-comparacao-negativa"
    else:
        direcao = "igual"
        cor = "p3-comparacao-neutra"
    if diferenca == 0:
        texto = f"{resumo['capital']} apresentou a mesma média estadual no período analisado."
    else:
        texto = (
            f"{resumo['capital']} apresentou média {direcao} da estadual no período analisado, "
            f"com diferença de {fmt_num(abs(diferenca))} pontos "
            f"({fmt_pct(abs(percentual))} {'acima' if diferenca > 0 else 'abaixo'} da média do estado)."
        )
    return html.Div(
        [
            html.Div(
                [
                    html.Div(
                        [html.Span(resumo["capital"] + " (capital)", className="p3-capital-label"),
                         html.Div(fmt_num(resumo["media_capital"]), className="p3-capital-valor")],
                        className="p3-capital-metrica",
                    ),
                    html.Div(className="p3-capital-separador"),
                    html.Div(
                        [html.Span("Média estadual", className="p3-capital-label"),
                         html.Div(fmt_num(resumo["media_estado"]), className="p3-capital-valor")],
                        className="p3-capital-metrica",
                    ),
                    html.Div(
                        [html.Div(fmt_pct(percentual, sinal=True), className=f"p3-capital-diferenca {cor}"),
                         html.Div(f"({fmt_num(diferenca)} pontos)", className="p3-capital-diferenca-absoluta")],
                        className="p3-capital-resultado",
                    ),
                ],
                className="p3-capital-metricas",
            ),
            html.Div(
                [html.Span("ⓘ", className="p3-capital-info-icone"), html.Span(texto)],
                className="p3-capital-texto",
            ),
            html.Div(
                f"Período comum: {resumo['ano_inicio']}–{resumo['ano_fim']} · médias ponderadas por notas válidas.",
                className="p3-capital-periodo",
            ),
        ],
        className="p3-capital-conteudo",
    )


def resumo_modulo1(dados: dict, ano: int | None, disciplina: str):
    """Mantém assinatura compatível com callbacks; o gráfico usa toda a série."""
    return _resumo_kpis(dados, disciplina, ano)


def criar_layout_modulo1(dados: dict, ano: int, disciplina: str, uf: str = "PA"):
    cards, subtitulo = _resumo_kpis(dados, disciplina, ano)
    return secao(
        "01", "Evolução histórica do desempenho",
        "Como evoluíram as médias da disciplina e quais tendências aparecem no estado e nos municípios?",
        html.Div(
            [
                html.Div(cards, id="p3-kpi-evolucao", className="kpi-grid p3-kpi-grid"),
                html.Div(
                    [
                        html.Div(
                            [
                                html.Div("Evolução das médias e tendências lineares", className="p3-grafico-titulo"),
                                html.Div(
                                    seletor_rotulado(
                                        "Municípios para comparação (até 5)",
                                        dcc.Dropdown(
                                            id="p3-municipios-comparacao",
                                            options=dados["municipios_opcoes"],
                                            value=[], multi=True, clearable=True,
                                            placeholder="Selecione até cinco municípios",
                                        ),
                                        "p3-controle-comparacao",
                                    ),
                                ),
                            ],
                            className="p3-m1-topo-grafico",
                        ),
                        graph("p3-evolucao-municipal", criar_figura_evolucao(dados, ano, disciplina), 420),
                        html.Div(subtitulo, id="p3-subtitulo-evolucao", className="p3-legenda-textual"),
                        html.Div(
                            [
                                html.Div(
                                    [
                                        html.Div(
                                            [
                                                html.Div("Comparação das trajetórias municipais", className="p3-grafico-titulo2"),
                                                html.Div("Inclinação linear das médias (pontos por ano) e variação no período.", className="p3-grafico-subtitulo"),
                                            ],
                                            className="p3-grafico-cabecalho",
                                        ),
                                        html.Div(
                                            criar_comparacao_inclinacoes(dados, disciplina, []),
                                            id="p3-inclinacoes-municipais",
                                        ),
                                    ],
                                    className="p3-m1-bloco-comparacao p3-m1-inclinacoes",
                                ),
                                html.Div(
                                    [
                                        html.Div("Comparação: Capital x Estado", className="p3-grafico-titulo2"),
                                        html.Div(
                                            criar_comparacao_capital(dados, uf, disciplina),
                                            id="p3-comparacao-capital",
                                        ),
                                    ],
                                    className="p3-m1-bloco-comparacao p3-m1-capital",
                                ),
                            ],
                            className="p3-m1-inferior-grid",
                        ),
                    ],
                    className="content-card p3-card",
                ),
                nota(
                    "A média estadual é ponderada pelo número de notas válidas. As médias municipais seguem o critério de elegibilidade Q5 (mais de 100 participantes por município/ano/disciplina). As retas representam tendências lineares estimadas sobre os anos disponíveis. A linha vertical em 2009 identifica a mudança metodológica; notas de 1998–2008 originalmente entre 0 e 100 são multiplicadas por 10 quando ainda não estiverem harmonizadas. A comparação Capital x Estado utiliza o mesmo conjunto de anos com dados elegíveis para ambos.",
                    "Leitura metodológica",
                ),
            ],
            className="p3-modulo-corpo",
        ),
    )
