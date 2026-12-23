"""Callbacks interativos da Página 2.

Responsabilidade: atualizar somente o gráfico, KPI ou texto afetado pelos
filtros, preservando os IDs dos componentes e a separação funcional dos módulos.
"""
# update: 15/12/2026 - 17:20
from __future__ import annotations

import logging

from dash import Input, Output, State
from dash.exceptions import PreventUpdate

from dash_utils.perf import etapa, medir_callback

from pages.pagina2_dados import (
    anos_referencia,
    carregar_fontes,
    obter_desempenho_dependencia, obter_desempenho_faixa,
    obter_desempenho_sexo,
    _subtitulo_desempenho_faixa, _subtitulo_desempenho_sexo,
)
from pages.pagina2_componentes import _criar_kpis_dependencia, _criar_kpis_sexo
from pages.pagina2_modulo1 import _figura_composicao_temporal
from pages.pagina2_modulo2 import _figura_desempenho_sexo
from pages.pagina2_modulo3 import _figura_desempenho_faixa
from pages.pagina2_modulo4 import (
    _conteudo_contexto_dependencia, _figura_desempenho_dependencia,
)

LOG = logging.getLogger("enem.pagina02")


def registrar_callbacks(app, carregar_fontes, anos_referencia, nome_uf, log=LOG):
    """Registra os callbacks dos quatro módulos da Página 2."""
    @app.callback(
        Output("p2-ano", "options"),
        Output("p2-ano", "value"),
        Input("p2-uf", "value"),
        Input("p2-referencia", "value"),
        State("p2-ano", "value"),
        # Evita uma chamada redundante no carregamento inicial.
        prevent_initial_call=True,
    )
    @medir_callback("p2_atualizar_opcoes_ano")
    def atualizar_opcoes_ano(uf, referencia, ano_atual):
        if not uf or not referencia:
            raise PreventUpdate
        with etapa("P2 | atualizar lista de anos", uf=uf, referencia=referencia):
            anos = anos_referencia(uf, referencia)
        opcoes = [{"label": str(ano), "value": ano} for ano in anos]
        if not anos:
            return opcoes, None
        valor = int(ano_atual) if ano_atual in anos else anos[-1]
        log.info("PÁGINA 02 | opções de ano de referência | intervalo=%s–%s", anos[0], anos[-1])
        return opcoes, valor

    @app.callback(
        Output("p2-evolucao-composicao", "figure"),
        Input("p2-dimensao-composicao", "value"),
        Input("p2-uf", "value"),
        Input("p2-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p2_atualizar_composicao")
    def atualizar_composicao(dimensao, uf, referencia):
        if not all((dimensao, uf, referencia)):
            raise PreventUpdate
        _, dsp_p = carregar_fontes(uf, referencia)
        log.info(
            "PÁGINA 02 | composição sociodemográfica | dimensão=%s | UF=%s | ref=%s",
            dimensao, uf, referencia,
        )
        with etapa("P2 | construir figura de composição", dimensao=dimensao):
            return _figura_composicao_temporal(dsp_p, dimensao)

    @app.callback(
        Output("p2-contexto", "children"),
        Input("p2-uf", "value"),
        Input("p2-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p2_atualizar_contexto")
    def atualizar_contexto(uf, referencia):
        if not all((uf, referencia)):
            raise PreventUpdate
        contexto = (
            "Quem participa do ENEM e como sexo, idade e dependência administrativa "
            f"se relacionam ao desempenho? · {nome_uf(uf)} · {referencia}"
        )
        return contexto

    @app.callback(
        Output("p2-subtitulo-sexo", "children"),
        Output("p2-kpis-sexo", "children"),
        Output("p2-desempenho-sexo", "figure"),
        Output("p2-ano-valor", "children"),
        Input("p2-disciplina", "value"),
        Input("p2-ano", "value"),
        Input("p2-uf", "value"),
        Input("p2-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p2_atualizar_desempenho_sexo")
    def atualizar_desempenho_sexo(disciplina, ano, uf, referencia):
        if not all((disciplina, ano, uf, referencia)):
            raise PreventUpdate
        with etapa("P2 | obter agregação por sexo", disciplina=disciplina):
            desempenho_sexo = obter_desempenho_sexo(uf, referencia, disciplina)
        log.info(
            "PÁGINA 02 | desempenho por sexo | disciplina=%s | ano=%s | UF=%s | ref=%s",
            disciplina, ano, uf, referencia,
        )
        with etapa("P2 | construir KPIs e figura de sexo", disciplina=disciplina, ano=ano):
            subtitulo = _subtitulo_desempenho_sexo(desempenho_sexo, disciplina)
            kpis = _criar_kpis_sexo(desempenho_sexo, int(ano)).children
            figura = _figura_desempenho_sexo(desempenho_sexo, disciplina, int(ano))
        return subtitulo, kpis, figura, str(ano)

    @app.callback(
        Output("p2-subtitulo-faixa", "children"),
        Output("p2-desempenho-faixa", "figure"),
        Input("p2-disciplina", "value"),
        Input("p2-uf", "value"),
        Input("p2-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p2_atualizar_desempenho_faixa")
    def atualizar_desempenho_faixa(disciplina, uf, referencia):
        if not all((disciplina, uf, referencia)):
            raise PreventUpdate
        with etapa("P2 | obter agregação por faixa", disciplina=disciplina):
            desempenho_faixa = obter_desempenho_faixa(uf, referencia, disciplina)
        log.info(
            "PÁGINA 02 | desempenho por faixa etária | disciplina=%s | período=%s | UF=%s | ref=%s",
            disciplina,
            _subtitulo_desempenho_faixa(desempenho_faixa, disciplina),
            uf,
            referencia,
        )
        with etapa("P2 | construir figura de faixa etária", disciplina=disciplina):
            subtitulo = _subtitulo_desempenho_faixa(desempenho_faixa, disciplina)
            figura = _figura_desempenho_faixa(desempenho_faixa, disciplina)
        return subtitulo, figura

    @app.callback(
        Output("p2-dependencia-contexto", "children"),
        Output("p2-kpis-dependencia", "children"),
        Output("p2-desempenho-dependencia", "figure"),
        Input("p2-disciplina", "value"),
        Input("p2-ano", "value"),
        Input("p2-uf", "value"),
        Input("p2-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p2_atualizar_desempenho_dependencia")
    def atualizar_desempenho_dependencia(disciplina, ano, uf, referencia):
        if not all((disciplina, ano, uf, referencia)):
            raise PreventUpdate
        with etapa("P2 | obter agregação por dependência", disciplina=disciplina):
            desempenho_dep = obter_desempenho_dependencia(uf, referencia, disciplina)
        log.info(
            "PÁGINA 02 | desempenho por dependência | disciplina=%s | ano=%s | UF=%s | ref=%s",
            disciplina, ano, uf, referencia,
        )
        with etapa("P2 | construir KPIs e figura de dependência", disciplina=disciplina, ano=ano):
            contexto = _conteudo_contexto_dependencia(desempenho_dep, disciplina)
            kpis = _criar_kpis_dependencia(desempenho_dep).children
            figura = _figura_desempenho_dependencia(desempenho_dep, disciplina, int(ano))
        return contexto, kpis, figura
