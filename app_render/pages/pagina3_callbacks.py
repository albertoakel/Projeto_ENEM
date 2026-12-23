# update: 22/12/2026 - 11:31 (UTC-3)
"""Callbacks da Página 03. Mantém a página montada e atualiza apenas os gráficos."""
from __future__ import annotations

import logging

from dash import Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate

from dash_utils.perf import etapa, medir_callback

LOG = logging.getLogger(__name__)


def registrar_callbacks(app, carregar_analises):
    @app.callback(
        Output("p3-ano", "options"),
        Output("p3-ano", "value"),
        Output("p3-disciplina", "options"),
        Output("p3-disciplina", "value"),
        Input("p3-uf", "value"),
        Input("p3-referencia", "value"),
        State("p3-ano", "value"),
        State("p3-disciplina", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p3_atualizar_anos")
    def atualizar_anos(uf, referencia, ano_atual, disciplina_atual):
        if not uf or not referencia:
            raise PreventUpdate
        with etapa("P3 | obter análises para atualizar filtros", uf=uf, referencia=referencia):
            dados = carregar_analises(uf, referencia)
        anos = dados.get("anos", [])
        disciplinas = dados.get("disciplinas", [])
        opcoes_ano = [{"label": str(a), "value": int(a)} for a in anos]
        opcoes_disciplina = [
            {"label": {"CH": "Ciências Humanas", "CN": "Ciências da Natureza", "LC": "Linguagens", "MT": "Matemática", "REDACAO": "Redação"}.get(d, d), "value": d}
            for d in disciplinas
        ]
        if not anos:
            return opcoes_ano, None, opcoes_disciplina, None
        ano_valor = int(ano_atual) if ano_atual is not None and int(ano_atual) in anos else int(anos[-1])
        disciplina_valor = disciplina_atual if disciplina_atual in disciplinas else (disciplinas[0] if disciplinas else None)
        return opcoes_ano, ano_valor, opcoes_disciplina, disciplina_valor

    @app.callback(
        Output("p3-contexto", "children"),
        Output("p3-ano-valor", "children"),
        Output("p3-disciplina-label", "children"),
        Output("p3-kpi-evolucao", "children"),
        Output("p3-subtitulo-evolucao", "children"),
        Output("p3-comparacao-capital", "children"),
        Output("p3-tabela-desigualdade", "children"),
        # p3-ano.options indica que UF/referência já atualizaram os filtros.
        Input("p3-ano", "options"),
        Input("p3-ano", "value"),
        Input("p3-disciplina", "value"),
        State("p3-uf", "value"),
        State("p3-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p3_atualizar_pagina")
    def atualizar_pagina(_opcoes_ano, ano, disciplina, uf, referencia):
        from pages.pagina3_modulo1 import criar_comparacao_capital, resumo_modulo1
        from pages.pagina3_modulo3 import criar_tabela_indicadores

        if not all([uf, referencia, ano, disciplina]):
            raise PreventUpdate
        LOG.info(
            "PÁGINA 03 | atualização | UF=%s | ref=%s | ano=%s | disciplina=%s",
            uf, referencia, ano, disciplina,
        )
        with etapa("P3 | obter análises do callback principal", uf=uf, referencia=referencia):
            dados = carregar_analises(uf, referencia)
        with etapa("P3 | atualizar KPIs e resumo do Módulo 1", ano=ano, disciplina=disciplina):
            cards, subtitulo = resumo_modulo1(dados, int(ano), disciplina)

        # Capital × Estado depende da disciplina e da UF/referência, não do ano.
        # Em mudanças isoladas de ano, preserva o componente já exibido.
        propriedades_disparadas = ctx.triggered_prop_ids
        if any(
            propriedade in propriedades_disparadas
            for propriedade in ("p3-ano.options", "p3-disciplina.value")
        ):
            with etapa("P3 | atualizar comparação Capital × Estado", disciplina=disciplina):
                comparacao_capital = criar_comparacao_capital(dados, uf, disciplina)
        else:
            comparacao_capital = no_update

        with etapa("P3 | atualizar tabela de desigualdade", ano=ano, disciplina=disciplina):
            tabela_desigualdade = criar_tabela_indicadores(dados, int(ano), disciplina)
        nome_ref = "município da escola (ESC)" if referencia == "ESC" else "local de prova (PROVA)"
        contexto = (
            f"Como o desempenho evolui, como as notas se distribuem e onde estão as desigualdades "
            f"entre municípios e grupos? · {uf} · {nome_ref}"
        )
        nome_disc = {
            "CH": "Ciências Humanas", "CN": "Ciências da Natureza",
            "LC": "Linguagens", "MT": "Matemática", "REDACAO": "Redação",
        }.get(disciplina, disciplina)
        return (
            contexto, str(int(ano)), nome_disc, cards, subtitulo, comparacao_capital,
            tabela_desigualdade,
        )


    @app.callback(
        Output("p3-grafico-relacao", "figure"),
        Output("p3-relacao-correlacao", "children"),
        Output("p3-relacao-n", "children"),
        Output("p3-relacao-interpretacao", "children"),
        Input("p3-ano", "options"),
        Input("p3-ano", "value"),
        Input("p3-disciplina", "value"),
        Input("p3-relacao", "value"),
        State("p3-uf", "value"),
        State("p3-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p3_atualizar_relacao")
    def atualizar_relacao(_opcoes_ano, ano, disciplina, relacao, uf, referencia):
        import pandas as pd
        from pages.pagina3_dados import calcular_relacao_selecionada
        from pages.pagina3_componentes import fmt_int
        from pages.pagina3_modulo4 import RELACOES, renderizar_relacao

        if not all([uf, referencia, ano, disciplina]):
            raise PreventUpdate
        relacao = relacao if relacao in RELACOES else "Q5_N"
        with etapa("P3 | obter análises da relação", uf=uf, referencia=referencia):
            dados = carregar_analises(uf, referencia)
        if relacao in {"R01", "R02", "R04", "R05"}:
            with etapa("P3 | calcular relação selecionada sob demanda", relacao=relacao):
                resultado_relacao = calcular_relacao_selecionada(uf, referencia, relacao)
            dados_relacao = {**dados, "relacoes": {relacao: resultado_relacao}}
        else:
            dados_relacao = dados
        with etapa("P3 | construir análise de relação", relacao=relacao):
            figura, correlacao, n, interpretacao = renderizar_relacao(
                dados_relacao, int(ano), disciplina, relacao
            )
        return (
            figura,
            "—" if pd.isna(correlacao) else f"{float(correlacao):.3f}".replace(".", ","),
            f"Municípios pareados: {fmt_int(n)}", interpretacao,
        )


    @app.callback(
        Output("p3-grafico-desigualdade", "figure"),
        Output("p3-m3-titulo-municipal", "children"),
        Output("p3-resumo-desigualdade", "children"),
        Output("p3-grafico-amplitudes", "figure"),
        Output("p3-m3-titulo-grupos", "children"),
        Output("p3-m3-kpi-cv-periodo", "children"),
        Output("p3-m3-kpi-tendencia", "children"),
        Output("p3-m3-kpi-p90p10", "children"),
        Output("p3-m3-kpi-grupos", "children"),
        Output("p3-m3-kpi-grupos-desc", "children"),
        Input("p3-ano", "options"),
        Input("p3-ano", "value"),
        Input("p3-disciplina", "value"),
        Input("p3-dimensao-grupo", "value"),
        State("p3-uf", "value"),
        State("p3-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p3_atualizar_modulo3")
    def atualizar_modulo3(_opcoes_ano, ano, disciplina, dimensao, uf, referencia):
        from pages.pagina3_modulo3 import (
            DIMENSOES_GRUPOS,
            criar_figura_amplitudes,
            criar_figura_indicador,
            resumo_qualitativo,
            resumo_kpis_periodo,
        )

        if not all([uf, referencia, ano, disciplina]):
            raise PreventUpdate
        with etapa("P3 | obter análises do Módulo 3", uf=uf, referencia=referencia):
            dados = carregar_analises(uf, referencia)
        dimensao = dimensao if dimensao in DIMENSOES_GRUPOS else "Faixa etária"
        with etapa("P3 | construir indicador municipal do Módulo 3", ano=ano, disciplina=disciplina):
            figura_municipal = criar_figura_indicador(
                dados, int(ano), disciplina, "cv_municipal_pct"
            )
            resumo = resumo_qualitativo(dados, int(ano), disciplina)
        with etapa("P3 | construir amplitudes por grupo", ano=ano, dimensao=dimensao):
            figura_grupos = criar_figura_amplitudes(
                dados, int(ano), disciplina, dimensao
            )
        nome_disc = {
            "CH": "Ciências Humanas", "CN": "Ciências da Natureza",
            "LC": "Linguagens", "MT": "Matemática", "REDACAO": "Redação",
        }.get(disciplina, disciplina)
        titulo_municipal = (
            f"Como as médias municipais de {nome_disc} se distribuem?"
        )
        titulo_grupos = {
            "Faixa etária": "Médias estaduais por faixa etária",
            "Dependência administrativa": "Médias estaduais por dependência administrativa",
            "Sexo": "Médias estaduais por sexo",
        }[dimensao]
        kpis = resumo_kpis_periodo(dados, disciplina, dimensao)
        LOG.info(
            "PÁGINA 03 | Módulo 3 atualizado | UF=%s | ref=%s | ano=%s | disciplina=%s | dimensão=%s",
            uf, referencia, ano, disciplina, dimensao,
        )
        return (
            figura_municipal, titulo_municipal, resumo,
            figura_grupos, titulo_grupos,
            kpis["cv"], kpis["tendencia"], kpis["p90p10"],
            kpis["grupos"], kpis["grupos_desc"],
        )


    @app.callback(
        Output("p3-mapa-desempenho", "figure"),
        Output("p3-mapa-titulo", "children"),
        Output("p3-tabela-ranking", "children"),
        Output("p3-ranking-subtitulo", "children"),
        Input("p3-ano", "options"),
        Input("p3-disciplina", "value"),
        Input("p3-indicador-territorial", "value"),
        State("p3-uf", "value"),
        State("p3-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p3_atualizar_distribuicao_territorial")
    def atualizar_distribuicao_territorial(_opcoes_ano, disciplina, indicador, uf, referencia):
        from pages.pagina3_modulo2 import (
            INDICADORES_TERRITORIAIS,
            preparar_indicadores_municipais,
            criar_figura_mapa,
            criar_tabela_ranking,
            rotulo_periodo_ranking,
        )

        if not all([uf, referencia, disciplina]):
            raise PreventUpdate
        with etapa("P3 | obter análises do Módulo 2", uf=uf, referencia=referencia):
            dados = carregar_analises(uf, referencia)
        indicador = indicador if indicador in INDICADORES_TERRITORIAIS else "historica"
        with etapa(
            "P3 | preparar indicadores municipais do Módulo 2",
            disciplina=disciplina, indicador=indicador,
        ):
            preparado = preparar_indicadores_municipais(dados, disciplina)
        with etapa("P3 | construir mapa de desempenho", disciplina=disciplina, indicador=indicador):
            figura = criar_figura_mapa(
                dados, 0, disciplina, indicador, preparado=preparado
            )
        with etapa("P3 | construir ranking territorial", disciplina=disciplina, indicador=indicador):
            ranking = criar_tabela_ranking(
                dados, 0, disciplina, indicador, preparado=preparado
            )
        titulo = INDICADORES_TERRITORIAIS[indicador]
        subtitulo_rank = rotulo_periodo_ranking(
            dados, disciplina, indicador, preparado=preparado
        )
        LOG.info(
            "PÁGINA 03 | Módulo 2 atualizado | UF=%s | ref=%s | disciplina=%s | indicador=%s",
            uf, referencia, disciplina, indicador,
        )
        return figura, titulo, ranking, subtitulo_rank


    @app.callback(
        Output("p3-evolucao-municipal", "figure"),
        Output("p3-inclinacoes-municipais", "children"),
        Input("p3-ano", "options"),
        Input("p3-ano", "value"),
        Input("p3-disciplina", "value"),
        Input("p3-municipios-comparacao", "value"),
        State("p3-uf", "value"),
        State("p3-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p3_atualizar_comparacao_municipal")
    def atualizar_comparacao_municipal(_opcoes_ano, ano, disciplina, municipios, uf, referencia):
        from pages.pagina3_modulo1 import (
            criar_figura_evolucao,
            criar_comparacao_inclinacoes,
        )

        if not all([uf, referencia, ano, disciplina]):
            raise PreventUpdate
        with etapa("P3 | obter análises do Módulo 1", uf=uf, referencia=referencia):
            dados = carregar_analises(uf, referencia)
        with etapa("P3 | construir evolução municipal", ano=ano, disciplina=disciplina):
            figura = criar_figura_evolucao(dados, int(ano), disciplina, municipios)
        with etapa("P3 | comparar inclinações municipais", disciplina=disciplina):
            comparacao = criar_comparacao_inclinacoes(dados, disciplina, municipios)
        LOG.info(
            "PÁGINA 03 | Módulo 1 atualizado | UF=%s | ref=%s | disciplina=%s | municípios=%s",
            uf, referencia, disciplina, len(municipios or []),
        )
        return figura, comparacao
