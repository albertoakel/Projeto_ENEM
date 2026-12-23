"""Compositor da Página 03 — Desempenho e desigualdades territoriais.
update: 15/12/2026"""
# update: 18/12/2026 - 14:21 (UTC-3)
from __future__ import annotations

from dash import dcc, html

from dash_utils.perf import etapa

from pages.pagina3_modulo1 import criar_layout_modulo1
from pages.pagina3_modulo2 import criar_layout_modulo2
from pages.pagina3_modulo3 import criar_layout_modulo3
from pages.pagina3_modulo4 import criar_layout_modulo4


def _loading_modulo(conteudo, componentes_alvo: dict[str, str]):
    """Indicador local: atualiza visualmente apenas o módulo correspondente."""
    return dcc.Loading(
        children=conteudo,
        target_components=componentes_alvo,
        type="circle",
        color="#345995",
        delay_show=250,
        delay_hide=120,
        # Não esconde o módulo enquanto o callback calcula os novos resultados.
        overlay_style={
            "visibility": "visible",
            "opacity": 0.45,
            "backgroundColor": "white",
        },
        parent_style={"width": "100%"},
    )


def criar_layout_pagina3(dados: dict, uf: str, referencia: str, ano: int, disciplina: str) -> html.Div:
    """Monta os quatro módulos usando filtros globais e IDs estáveis para callbacks."""
    nome_ref = "Município da escola (ESC)" if referencia == "ESC" else "Local de prova (PROVA)"
    nome_disciplina = {
        "CH": "Ciências Humanas", "CN": "Ciências da Natureza",
        "LC": "Linguagens", "MT": "Matemática", "REDACAO": "Redação",
    }.get(disciplina, disciplina)
    with etapa("P3 | construir módulo 1 - evolução"):
        modulo1 = criar_layout_modulo1(dados, ano, disciplina, uf)
    with etapa("P3 | construir módulo 2 - território"):
        modulo2 = criar_layout_modulo2(dados, ano, disciplina)
    with etapa("P3 | construir módulo 3 - desigualdades"):
        modulo3 = criar_layout_modulo3(dados, ano, disciplina)
    with etapa("P3 | construir módulo 4 - relações"):
        modulo4 = criar_layout_modulo4(dados, ano, disciplina)

    conteudo = [
        html.Div(
            [
                html.Div(
                    [
                        html.Div("03 / DESEMPENHO E DESIGUALDADES TERRITORIAIS", className="eyebrow"),
                        html.H1("Desempenho e desigualdades territoriais"),
                        html.P(
                            f"Como o desempenho evolui, como as notas se distribuem e onde estão as desigualdades entre municípios e grupos? · {uf} · {nome_ref}",
                            id="p3-contexto",
                            className="subtitulo-pagina",
                        ),
                    ],
                    className="page-header p3-page-header",
                ),
                html.Div(
                    [
                        html.Div(
                            [
                                html.Div("ANO DE REFERÊNCIA", className="p3-ano-label"),
                                html.Div(str(ano), id="p3-ano-valor", className="p3-ano-valor"),
                            ],
                            className="p3-ano-destaque",
                        ),
                        html.Div(
                            [
                                html.Span("Disciplina selecionada", className="p3-meta-label"),
                                html.Strong(nome_disciplina, id="p3-disciplina-label"),
                            ],
                            className="p3-meta-disciplina",
                        ),
                    ],
                    className="p3-cabecalho-meta",
                ),
            ],
            className="p3-cabecalho-topo",
        ),
        _loading_modulo(
            modulo1,
            {
                "p3-kpi-evolucao": "children",
                "p3-evolucao-municipal": "figure",
                "p3-subtitulo-evolucao": "children",
                "p3-inclinacoes-municipais": "children",
                "p3-comparacao-capital": "children",
            },
        ),
        _loading_modulo(
            modulo2,
            {
                "p3-mapa-desempenho": "figure",
                "p3-mapa-titulo": "children",
                "p3-tabela-ranking": "children",
                "p3-ranking-subtitulo": "children",
            },
        ),
        _loading_modulo(
            modulo3,
            {
                "p3-grafico-desigualdade": "figure",
                "p3-m3-titulo-municipal": "children",
                "p3-resumo-desigualdade": "children",
                "p3-grafico-amplitudes": "figure",
                "p3-m3-titulo-grupos": "children",
                "p3-m3-kpi-cv-periodo": "children",
                "p3-m3-kpi-tendencia": "children",
                "p3-m3-kpi-p90p10": "children",
                "p3-m3-kpi-grupos": "children",
                "p3-m3-kpi-grupos-desc": "children",
            },
        ),
        modulo4,
        html.Div(
            [
                html.Strong("Nota metodológica geral"),
                html.P(
                    "As análises desta página utilizam a referência territorial selecionada. "
                    "O Módulo 1 apresenta toda a série histórica disponível. Para comparar as escalas, "
                    "notas de 1998–2008 originalmente registradas entre 0 e 100 são multiplicadas por 10 "
                    "quando ainda não estiverem harmonizadas. A linha vertical em 2009 identifica a mudança "
                    "metodológica do ENEM. Os demais módulos mantêm seus recortes analíticos a partir de 2009. "
                    "A elegibilidade Q5 considera N > 100 participantes por município/ano/disciplina."
                ),
                html.P(
                    "Os indicadores descrevem associações e distribuições observadas; não demonstram "
                    "relações causais. A cobertura territorial e o tamanho das amostras variam entre "
                    "anos, disciplinas e análises."
                ),
            ],
            className="nota-metodologica p3-nota-geral",
        ),
    ]
    with etapa("P3 | compor layout final"):
        layout = html.Div(conteudo, id="p3-conteudo-principal", className="pagina-fase2 pagina-desempenho")
    return layout
