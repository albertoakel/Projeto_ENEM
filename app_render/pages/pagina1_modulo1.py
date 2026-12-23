# update: 19/12/2026 - 12:22 (UTC-3)
"""Módulo 1 — Participação e presença no ENEM.

Reúne em um único arquivo as visualizações e os KPIs da versão integrada.
A preparação dos dados de origem continua nos utilitários de dash_utils.
"""

from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html

from dash_utils.cores import CORES_NEUTRAS, CORES_SITUACAO
from dash_utils.participacao import (
    calcular_indicadores_participacao,
    calcular_serie_participacao,
)
from dash_utils.ufs import nome_uf
from pages.pagina1_componentes import (
    criar_cartao_kpi as _cartao,
    formatar_inteiro as _formatar_inteiro,
    formatar_inteiro as _inteiro,
    formatar_percentual as _percentual,
    formatar_variacao_percentual as _formatar_percentual,
)

_COR_TEXTO = CORES_NEUTRAS["Texto"]
_COR_GRADE = CORES_NEUTRAS["Grade"]
_COR_FUNDO = CORES_NEUTRAS["Fundo"]
_COR_PARTICIPANTES = CORES_SITUACAO["Inscritos"]
_COR_PRESENCA = CORES_SITUACAO["Presentes"]
_COR_AUSENCIA = CORES_SITUACAO["Ausentes"]



def _rgba(hexadecimal: str, alpha: float) -> str:
    """Converte hexadecimal em rgba para áreas de destaque discretas."""
    cor = hexadecimal.lstrip("#")
    vermelho, verde, azul = (
        int(cor[i:i + 2], 16) for i in (0, 2, 4)
    )
    return f"rgba({vermelho},{verde},{azul},{alpha})"

def criar_figura_evolucao_participacao(serie: pd.DataFrame) -> go.Figure:
    """Cria uma única visualização principal para a série anual de participantes."""
    customdata = [
        [
            (
                "—" if pd.isna(linha["variacao_absoluta"])
                else f"{float(linha['variacao_absoluta']):+,.0f}".replace(",", ".")
            ),
            _formatar_percentual(linha["variacao_percentual"]),
            _formatar_inteiro(linha["municipios"]),
        ]
        for _, linha in serie.iterrows()
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=serie["ano"],
            y=serie["participantes"],
            mode="lines+markers",
            name="Participantes registrados",
            line={"color": _COR_TEXTO, "width": 2.8},
            marker={
                "size": 8,
                "color": _COR_PARTICIPANTES,
                "line": {"color": _COR_TEXTO, "width": 1},
            },
            customdata=customdata,
            hovertemplate=(
                "<b>%{x}</b>"
                "<br>Participantes registrados: %{y:,.0f}"
                "<br>Variação absoluta: %{customdata[0]}"
                "<br>Variação percentual: %{customdata[1]}"
                "<br>Municípios com registros: %{customdata[2]}"
                "<extra></extra>"
            ),
        )
    )

    # O período da pandemia é apenas contextual: não se atribui causalidade
    # automática às variações observadas nesse intervalo.
    if serie["ano"].between(2020, 2022).any():
        fig.add_vrect(
            x0=2019.5,
            x1=2022.5,
            fillcolor=_rgba(_COR_TEXTO, 0.07),
            line_width=0,
            layer="below",
            annotation_text="2020–2022",
            annotation_position="top left",
            annotation_font={"size": 10, "color": _COR_TEXTO},
        )

    if serie["ano"].eq(2009).any():
        fig.add_vline(
            x=2009,
            line_width=1.2,
            line_dash="dot",
            line_color=_COR_GRADE,
            annotation_text="2009 · mudança do ENEM",
            annotation_position="top right",
            annotation_font={"size": 10, "color": _COR_TEXTO},
        )

    # Anotação de 2024 calculada a partir da série carregada, sem valor fixo.
    ponto_2024 = serie.loc[serie["ano"].eq(2024)]
    if not ponto_2024.empty:
        linha = ponto_2024.iloc[0]
        variacao = linha["variacao_percentual"]
        if pd.notna(variacao):
            texto = f"2024 · {_formatar_percentual(variacao)}"
            fig.add_annotation(
                x=2024,
                y=linha["participantes"],
                text=texto,
                showarrow=True,
                arrowhead=2,
                arrowsize=1,
                arrowwidth=1,
                ax=38,
                ay=-42,
                bgcolor=_COR_FUNDO,
                bordercolor=_COR_GRADE,
                borderwidth=1,
                borderpad=5,
                font={"size": 11, "color": _COR_TEXTO},
            )

    ano_inicio = int(serie["ano"].min())
    ano_fim = int(serie["ano"].max())
    anos_marcacao = list(range(ano_inicio, ano_fim + 1, 2))
    if ano_fim not in anos_marcacao:
        anos_marcacao.append(ano_fim)

    fig.update_layout(
        template="plotly_white",
        height=390,
        margin={"l": 20, "r": 20, "t": 45, "b": 35},
        paper_bgcolor=_COR_FUNDO,
        plot_bgcolor=_COR_FUNDO,
        hovermode="x unified",
        showlegend=False,
        xaxis={
            "title": None,
            "tickmode": "array",
            "tickvals": anos_marcacao,
            "ticktext": [str(ano) for ano in anos_marcacao],
            "range": [ano_inicio - 0.5, ano_fim + 0.5],
            "showgrid": False,
            "zeroline": False,
            "tickfont": {"color": _COR_TEXTO},
        },
        yaxis={
            "title": "Participantes registrados",
            "rangemode": "tozero",
            "tickformat": ",.0f",
            "gridcolor": _COR_GRADE,
            "zeroline": False,
            "title_font": {"color": _COR_TEXTO},
            "tickfont": {"color": _COR_TEXTO},
        },
        font={"family": "Arial, sans-serif", "color": _COR_TEXTO},
    )
    return fig

def _nota_cobertura(serie: pd.DataFrame, uf: str, referencia: str):
    inicio = int(serie["ano"].min())
    fim = int(serie["ano"].max())

    if referencia == "ESC":
        texto = (
            "A referência ESC representa o município da escola. Registros de "
            "participantes vinculados a escolas localizadas fora da UF selecionada "
            "não integram esta cobertura municipal. Ao selecionar PROVA, esses "
            "participantes podem ser localizados no município da UF onde realizaram "
            "o exame."
        )
    else:
        texto = (
            "A referência PROVA representa o município de realização do exame. "
            "Assim, participantes vinculados a escolas de outras UFs podem integrar "
            "esta análise quando realizaram a prova na UF selecionada."
        )

    if uf == "PA" and referencia == "ESC" and inicio <= 1998 and fim >= 2003:
        texto += (
            " No Pará, a cobertura municipal foi reduzida nos primeiros anos: "
            "5 municípios em 1998, 60 em 1999 e 78 em 2000. Em 2003, "
            "alcançou 140 municípios. Por isso, a comparação de longo prazo "
            "deve ser interpretada com cautela."
        )

    return html.Div(
        [
            html.Strong("Atenção à cobertura histórica"),
            html.P(texto),
            html.P(
                "A variação anual é exibida somente quando há registros em anos consecutivos. "
                "O total representa os registros de participação da base, não uma estimativa "
                "da população jovem ou da demanda potencial pelo exame."
            ),
        ],
        className="dash-method-note",
    )

def criar_figura_presenca_anual(base: pd.DataFrame) -> go.Figure:
    """Mostra as taxas anuais e detalha contagens/método no tooltip."""
    obrigatorias = {
        "ano", "presentes", "ausentes", "informados",
        "pct_presenca", "pct_ausencia", "metodo_presenca",
    }
    faltantes = sorted(obrigatorias - set(base.columns))
    if faltantes:
        raise ValueError(
            "Colunas ausentes para a figura de presença: " + ", ".join(faltantes)
        )

    customdata = base[
        ["presentes", "ausentes", "informados", "metodo_presenca"]
    ].to_numpy()
    fig = go.Figure()
    for coluna, rotulo, cor in (
        ("pct_presenca", "Presença", _COR_PRESENCA),
        ("pct_ausencia", "Ausência", _COR_AUSENCIA),
    ):
        fig.add_trace(
            go.Scatter(
                x=base["ano"],
                y=base[coluna],
                mode="lines+markers",
                name=rotulo,
                connectgaps=False,
                line={"color": cor, "width": 2.3},
                marker={"size": 5},
                customdata=customdata,
                hovertemplate=(
                    "<b>%{x}</b>"
                    f"<br>{rotulo}: %{{y:.1f}}%"
                    "<br>Presentes: %{customdata[0]:,.0f}"
                    "<br>Ausentes: %{customdata[1]:,.0f}"
                    "<br>Denominador informado: %{customdata[2]:,.0f}"
                    "<br>Método: %{customdata[3]}"
                    "<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        template="plotly_white",
        height=280,
        margin=dict(l=44, r=16, t=14, b=44),
        hovermode="x unified",
        legend=dict(title="", orientation="h", y=-0.25, x=0),
        font=dict(color=_COR_TEXTO),
        paper_bgcolor=_COR_FUNDO,
        plot_bgcolor=_COR_FUNDO,
    )
    fig.update_xaxes(title="Ano", dtick=2, showgrid=False, zeroline=False)
    fig.update_yaxes(
        title="Participantes (%)",
        range=[0, 100],
        dtick=20,
        showgrid=True,
        gridcolor=_COR_GRADE,
        ticksuffix="%",
    )

    if base["ano"].between(2020, 2022).any():
        fig.add_vrect(
            x0=2019.5,
            x1=2022.5,
            fillcolor="rgba(120,130,140,0.08)",
            line_width=0,
            layer="below",
            annotation_text="2020–2022",
            annotation_position="top left",
            annotation_font={"size": 9, "color": _COR_TEXTO},
        )
    if base["ano"].eq(2009).any():
        fig.add_vline(
            x=2008.5,
            line_width=1,
            line_dash="dot",
            line_color=_COR_GRADE,
        )
    if base["ano"].eq(2017).any():
        fig.add_vline(
            x=2016.5,
            line_width=1,
            line_dash="dot",
            line_color=_COR_GRADE,
        )
    return fig

def _preparar_dados_kpi(serie: pd.DataFrame, base_acesso: pd.DataFrame) -> list[dict]:
    """Combina apenas os campos anuais necessários aos KPIs dinâmicos."""
    participacao = serie[
        ["ano", "participantes", "variacao_percentual", "municipios"]
    ].copy()
    presenca = base_acesso[
        ["ano", "presentes", "ausentes", "informados", "pct_presenca"]
    ].copy()
    dados = participacao.merge(presenca, on="ano", how="outer", validate="one_to_one")
    dados = dados.sort_values("ano")
    return json.loads(dados.to_json(orient="records"))

def criar_kpis_dinamicos(dados: list[dict] | None, ano: int | None, visao: str):
    """Cria os três KPIs correspondentes à aba e ao ano selecionados."""
    base = pd.DataFrame(dados or [])
    if base.empty or ano is None:
        return [_cartao("Indicador indisponível", "—", "Selecione um ano com informação")]

    base["ano"] = pd.to_numeric(base["ano"], errors="coerce")
    selecionado = base.loc[base["ano"].eq(int(ano))]
    if selecionado.empty:
        linha = None
    else:
        linha = selecionado.iloc[0]

    if visao == "presenca":
        if linha is None:
            presentes = ausentes = informados = taxa = None
        else:
            presentes = linha.get("presentes")
            ausentes = linha.get("ausentes")
            informados = linha.get("informados")
            taxa = linha.get("pct_presenca")

        return [
            _cartao("Presentes", _inteiro(presentes), f"Na aplicação de {ano}"),
            _cartao("Ausentes", _inteiro(ausentes), f"Na aplicação de {ano}"),
            _cartao(
                "Taxa de presença",
                _percentual(taxa),
                f"Denominador: {_inteiro(informados)}",
            ),
        ]

    if linha is None:
        participantes = variacao = municipios = None
        descricao_variacao = "Sem comparação anual disponível"
    else:
        participantes = linha.get("participantes")
        variacao = linha.get("variacao_percentual")
        municipios = linha.get("municipios")
        descricao_variacao = (
            f"{int(ano) - 1} → {int(ano)}"
            if pd.notna(variacao)
            else "Sem comparação anual consecutiva"
        )

    return [
        _cartao(
            f"Participantes · {ano}",
            _formatar_inteiro(participantes),
            "Total anual na base de participação",
        ),
        _cartao(
            "Variação anual",
            _formatar_percentual(variacao),
            descricao_variacao,
        ),
        _cartao(
            f"Municípios com registros · {ano}",
            _formatar_inteiro(municipios),
            "Municípios da UF com participação registrada",
        ),
    ]

def calcular_serie_da_base_municipal(base: pd.DataFrame) -> pd.DataFrame:
    """Deriva a série anual do P1.1 da base já carregada pelo módulo territorial.

    ``carregar_base_participacao_municipal`` já aplica a referência ESC/PROVA,
    filtra os códigos pertencentes à UF e agrega por município/ano. Renomear as
    colunas permite reaproveitar exatamente a função de cálculo do P1.1 sem
    chamar ``carregar_serie_participacao`` e reler o Parquet.
    """
    obrigatorias = {"ano", "codigo_municipio", "participantes"}
    faltantes = obrigatorias - set(base.columns)
    if faltantes:
        raise ValueError(
            "Base municipal incompatível com o P1.1. Colunas ausentes: "
            + ", ".join(sorted(faltantes))
        )

    base_p1 = base.rename(
        columns={
            "codigo_municipio": "CO_MUNICIPIO_TERRITORIO",
            "participantes": "n_participantes",
        }
    )
    return calcular_serie_participacao(base_p1)

def criar_layout_modulo1(
    serie: pd.DataFrame,
    base_acesso: pd.DataFrame,
    uf: str,
    referencia: str,
):
    """Monta o Módulo 1 segundo o desenho aprovado pelo usuário."""
    if serie.empty:
        raise ValueError("A série de participação está vazia.")
    if base_acesso.empty:
        raise ValueError("A base anual de presença está vazia.")

    indicadores = calcular_indicadores_participacao(serie)
    inicio = int(serie["ano"].min())
    fim = int(serie["ano"].max())
    ano_inicial = int(serie["ano"].max())
    uf_nome = nome_uf(uf)
    ref_legenda = "município da escola" if referencia == "ESC" else "local de prova"
    total = _formatar_inteiro(indicadores["total_participacoes"])
    descricao_total = (
        f"Soma dos registros anuais · {inicio}–{fim}; não são pessoas únicas"
    )

    dados_kpi = _preparar_dados_kpi(serie, base_acesso)
    kpis_iniciais = criar_kpis_dinamicos(dados_kpi, ano_inicial, "participacao")

    figura_participacao = criar_figura_evolucao_participacao(serie)
    figura_presenca = criar_figura_presenca_anual(base_acesso)
    figura_participacao.update_layout(height=390, margin={"l": 58, "r": 24, "t": 35, "b": 48})
    figura_presenca.update_layout(height=390, margin={"l": 58, "r": 24, "t": 35, "b": 48})

    nota_presenca = (
        "O denominador da taxa é a soma dos presentes e ausentes com informação disponível. "
        "A série utiliza contagens diretas em 1998–2008, notas válidas em Ciências da Natureza "
        "como referência em 2009–2016 e notas válidas em Redação em 2017–2025. O método "
        "utilizado em cada ano é informado no tooltip. Quando a fonte não oferece informação, "
        "o ano permanece sem valor, em vez de ser convertido em zero."
    )

    return html.Div(
        [
            # Cabeçalho principal da página: transparente, como na Página 03.
            html.Div(
                [
                    html.Div(
                        [
                            html.Div("01 / PARTICIPAÇÃO E ACESSO AO ENEM", className="dash-eyebrow"),
                            html.H1("Participação e acesso ao ENEM"),
                            html.P(
                                f"{uf_nome} · {inicio}–{fim} · referência territorial: {ref_legenda}",
                                className="dash-page-subtitle",
                            ),
                        ],
                        className="p1-m1-header-title",
                    ),
                    html.Div(
                        [
                            html.P("Total de participações", className="p1-m1-total-label"),
                            html.Div(total, className="p1-m1-total-value"),
                            html.P(descricao_total, className="p1-m1-total-description"),
                        ],
                        className="p1-m1-total-highlight",
                    ),
                ],
                className="p1-m1-header-row p1-m1-page-header",
            ),
            # Conteúdo analítico permanece em cartão, com cabeçalho no padrão da P3.
            html.Section(
                [
                    html.Div(
                        [
                            html.Span("01", className="p1-m1-section-number"),
                            html.Div(
                                [
                                    html.H2("Evolução da participação e presença"),
                                    html.P(
                                        "Como foi a participação e a presença no exame ao longo dos anos."
                                    ),
                                ],
                                className="p1-m1-section-heading-text",
                            ),
                        ],
                        className="p1-m1-section-heading",
                    ),
                    html.Div(
                        kpis_iniciais,
                        id="p1a-kpis-dinamicos",
                        className="dash-kpi-grid p1-m1-kpis",
                    ),
                    dcc.Tabs(
                        id="p1a-visao-historica",
                        value="participacao",
                        className="p1-m1-tabs",
                        parent_className="p1-m1-tabs-container",
                        children=[
                            dcc.Tab(
                                label="Trajetória anual",
                                value="participacao",
                                children=html.Div(
                                    [
                                        html.Div(
                                            [
                                                html.H2("Trajetória anual"),
                                                html.P(
                                                    "Inscrições registradas por ano. A variação absoluta, "
                                                    "a variação percentual e a cobertura municipal aparecem "
                                                    "no detalhe ao posicionar o cursor sobre cada ponto."
                                                ),
                                            ],
                                            className="dash-section-heading p1-m1-chart-header",
                                        ),
                                        dcc.Graph(
                                            id="p1a-grafico-participacao",
                                            figure=figura_participacao,
                                            config={"displayModeBar": False, "responsive": True},
                                            style={"height": "410px", "width": "100%"},
                                        ),
                                        _nota_cobertura(serie, uf, referencia),
                                    ],
                                    className="p1-m1-tab-panel",
                                ),
                            ),
                            dcc.Tab(
                                label="Presença na aplicação",
                                value="presenca",
                                children=html.Div(
                                    [
                                        html.Div(
                                            [
                                                html.H2("Presença na aplicação"),
                                                html.P(
                                                    "Proporção de participantes presentes e ausentes ao longo do tempo. "
                                                    "As contagens e o método utilizado em cada edição estão disponíveis no tooltip."
                                                ),
                                            ],
                                            className="dash-section-heading p1-m1-chart-header",
                                        ),
                                        dcc.Graph(
                                            id="p1a-grafico-presenca",
                                            figure=figura_presenca,
                                            config={"displayModeBar": False, "responsive": True},
                                            style={"height": "410px", "width": "100%"},
                                        ),
                                        html.P(nota_presenca, className="dash-method-note p1-method-note"),
                                    ],
                                    className="p1-m1-tab-panel",
                                ),
                            ),
                        ],
                    ),
                    dcc.Store(id="p1a-dados-kpi", data=dados_kpi),
                ],
                className="dash-content-card p1-module p1-module1",
            ),
        ],
        className="p1-module1-wrapper",
    )
