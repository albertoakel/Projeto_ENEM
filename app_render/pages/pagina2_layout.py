"""Composição geral da Página 2 — Perfil dos participantes e redes escolares."""
from __future__ import annotations

import pandas as pd
from dash import html

from dash_utils.perf import etapa

# update: 21/12/2026 - 17:43 (UTC-3)
from pages.pagina2_dados import (
    obter_desempenho_dependencia,
    obter_desempenho_faixa,
    obter_desempenho_sexo,
)

from pages.pagina2_componentes import _criar_kpis_dependencia, _criar_kpis_sexo
from pages.pagina2_modulo1 import criar_layout_modulo1
from pages.pagina2_modulo2 import criar_layout_modulo2
from pages.pagina2_modulo3 import criar_layout_modulo3
from pages.pagina2_modulo4 import criar_layout_modulo4


def criar_layout_pagina2(
    grupo: pd.DataFrame,
    dsp: pd.DataFrame,
    uf: str,
    referencia: str,
    ano: int,
    disciplina: str,
    faixa_idade: str | None = None,
) -> html.Div:
    """Compõe os quatro módulos com bases já preparadas pelo cache da Página 2.

    `faixa_idade` é mantido apenas para compatibilidade com chamadas antigas;
    o Módulo 1 agora apresenta todas as faixas e não utiliza esse argumento.
    """
    _ = faixa_idade
    # O grupo já está disponível no cache compartilhado e é agregado sob demanda.
    del grupo
    dsp_p = dsp

    # As agregações históricas não dependem do ano selecionado. Os caches são
    # limitados a uma combinação UF/referência/disciplina por módulo.
    with etapa("P2 | obter agregação por sexo", disciplina=disciplina):
        desempenho_sexo = obter_desempenho_sexo(uf, referencia, disciplina)
    with etapa("P2 | obter agregação por faixa", disciplina=disciplina):
        desempenho_faixa = obter_desempenho_faixa(uf, referencia, disciplina)
    with etapa("P2 | obter agregação por dependência", disciplina=disciplina):
        desempenho_dep = obter_desempenho_dependencia(uf, referencia, disciplina)
    with etapa("P2 | calcular KPIs iniciais", disciplina=disciplina, ano=ano):
        kpis_sexo = _criar_kpis_sexo(desempenho_sexo, ano)
        kpis_dep = _criar_kpis_dependencia(desempenho_dep)

    cabecalho = html.Div(
        [
            html.Div(
                [
                    html.Div(
                        "02 / PERFIL DOS PARTICIPANTES E REDES ESCOLARES",
                        className="p2-page-eyebrow",
                    ),
                    html.H1(
                        "Perfil dos participantes e redes escolares",
                        className="p2-page-title",
                    ),
                    html.P(
                        f"Quem participa do ENEM e como sexo, idade e dependência administrativa se relacionam ao desempenho? · {uf} · {referencia}",
                        id="p2-contexto",
                        className="p2-page-subtitle",
                    ),
                ],
                className="p2-page-header-main",
            ),
            html.Div(
                [
                    html.Div("ANO DE REFERÊNCIA", className="p2-page-year-label"),
                    html.Div(str(ano), id="p2-ano-valor", className="p2-page-year-value"),
                ],
                className="p2-page-year",
            ),
        ],
        className="p2-page-header",
    )
    rodape = html.Div(
                "Rascunho funcional — visualizações, indicadores e disposição serão refinados após a primeira validação no navegador.",
                style={"fontSize": "11px", "color": "#64748b", "textAlign": "right", "padding": "2px 4px 18px"},
            )

    with etapa("P2 | construir módulo 1 - composição"):
        modulo1 = criar_layout_modulo1(dsp_p, dimensao="sexo")
    with etapa("P2 | construir módulo 2 - desempenho por sexo"):
        modulo2 = criar_layout_modulo2(desempenho_sexo, disciplina, ano, kpis_sexo)
    with etapa("P2 | construir módulo 3 - desempenho por faixa"):
        modulo3 = criar_layout_modulo3(desempenho_faixa, disciplina)
    with etapa("P2 | construir módulo 4 - dependência"):
        modulo4 = criar_layout_modulo4(desempenho_dep, disciplina, ano, kpis_dep)

    with etapa("P2 | compor layout final"):
        layout = html.Div(
            [cabecalho, modulo1, html.Div([modulo2, modulo3], className="p2-desempenho-grid"), modulo4, rodape],
            className="dash-page p2-page",
            style={"width": "100%", "maxWidth": "1800px", "margin": "0 auto", "padding": "0px", "boxSizing": "border-box", "background": "#f8fafc"},
        )
    return layout


# Compatibilidade temporária com a nomenclatura anterior.
criar_layout_pagina02 = criar_layout_pagina2
