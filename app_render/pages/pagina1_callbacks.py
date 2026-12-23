# update: 21/12/2026 - 11:33 (UTC-3)
"""Callbacks da Página 1 — carregamento e atualização dos módulos."""

from __future__ import annotations

import logging

import pandas as pd
from dash import Input, Output, State

from dash_utils import participacao_acesso as acesso_utils
from dash_utils import territorio as territorio_utils
from dash_utils.perf import etapa, medir_callback, registrar_evento

from dash_utils.participacao_acesso import carregar_base_acesso_anual
from dash_utils.territorio import (
    carregar_base_participacao_municipal,
    carregar_malha_municipal,
)
from pages.pagina1_layout import criar_layout_pagina1
from pages.pagina1_modulo1 import criar_kpis_dinamicos
from pages.pagina1_modulo2 import atualizar_visualizacoes
from pages.pagina1_modulo3 import criar_figura_concentracao
from pages.pagina1_modulo4 import criar_figura_dependencia

LOG = logging.getLogger("enem.pagina1.callbacks")


def _carregar_com_cache(nome, cache_func, etapa_nome, loader, *args):
    """Executa um loader e registra se o cache LRU teve hit ou miss."""
    antes = cache_func.cache_info()
    with etapa(etapa_nome, argumentos=args):
        resultado = loader(*args)
    depois = cache_func.cache_info()

    novos_hits = depois.hits - antes.hits
    novos_misses = depois.misses - antes.misses
    if novos_misses > 0 and novos_hits == 0:
        situacao = "MISS"
    elif novos_hits > 0 and novos_misses == 0:
        situacao = "HIT"
    else:
        situacao = "INDETERMINADO"

    registrar_evento(
        f"P1 | cache {nome}",
        situacao=situacao,
        hits_delta=novos_hits,
        misses_delta=novos_misses,
        tamanho=depois.currsize,
        limite=depois.maxsize,
    )
    return resultado


def registrar_callbacks(app) -> None:
    """Registra os callbacks da Página 1 na instância Dash recebida."""

    @app.callback(
        Output("p1t-conteudo", "children"),
        Output("p1t-ano", "options"),
        Output("p1t-ano", "value"),
        Input("p1t-uf", "value"),
        Input("p1t-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p1_renderizar_pagina")
    def renderizar_pagina(uf, referencia):
        """Carrega as bases, monta as seções e atualiza as opções do ano global."""
        LOG.info("PÁGINA 01 | iniciando | UF=%s | referência=%s", uf, referencia)
        base = _carregar_com_cache(
            "base municipal",
            territorio_utils._carregar_base_municipal_cache,
            "P1 | carregar base municipal",
            carregar_base_participacao_municipal,
            uf,
            referencia,
        )

        malha, geojson = _carregar_com_cache(
            "malha municipal",
            territorio_utils._carregar_malha_cache,
            "P1 | carregar malha e GeoJSON",
            carregar_malha_municipal,
            uf,
        )

        base_acesso = _carregar_com_cache(
            "base anual de acesso",
            acesso_utils._carregar_base_acesso_cache,
            "P1 | carregar base anual de acesso",
            carregar_base_acesso_anual,
            uf,
            referencia,
        )

        with etapa("P1 | montar layout dos módulos", uf=uf, referencia=referencia):
            layout = criar_layout_pagina1(
                base=base,
                malha=malha,
                geojson=geojson,
                base_acesso=base_acesso,
                uf=uf,
                referencia=referencia,
            )

        with etapa("P1 | preparar opções de ano", uf=uf):
            anos = sorted(pd.to_numeric(base["ano"], errors="coerce").dropna().astype(int).unique())
        opcoes_ano = [{"label": str(ano), "value": int(ano)} for ano in anos]
        ano_padrao = int(anos[-1]) if anos else None
        LOG.info(
            "PÁGINA 01 | módulos renderizados=M1(participação+presença),M2(distribuição territorial),M3(concentração),M4(dependência) "
            "| UF=%s | ref=%s | linhas_municipais=%s | linhas_acesso=%s",
            uf, referencia, len(base), len(base_acesso),
        )
        return layout, opcoes_ano, ano_padrao

    @app.callback(
        Output("p1a-kpis-dinamicos", "children"),
        Input("p1a-visao-historica", "value"),
        Input("p1t-ano", "value"),
        State("p1a-dados-kpi", "data"),
        prevent_initial_call=True,
    )
    @medir_callback("p1_atualizar_kpis")
    def atualizar_kpis_participacao_presenca(visao, ano, dados):
        with etapa("P1 | recalcular KPIs de participação/presença", visao=visao, ano=ano):
            return criar_kpis_dinamicos(dados, ano, visao or "participacao")

    @app.callback(
        Output("p1t-indicadores", "children"),
        Output("p1t-mapa", "figure"),
        Output("p1t-ranking", "figure"),
        Input("p1t-ano", "value"),
        Input("p1t-metrica", "value"),
        State("p1t-uf", "value"),
        State("p1t-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p1_atualizar_distribuicao_territorial")
    def atualizar_distribuicao(ano, metrica, uf, referencia):
        if ano is None or metrica is None:
            return [], {}, {}
        base = _carregar_com_cache(
            "base municipal",
            territorio_utils._carregar_base_municipal_cache,
            "P1 | callback territorial: carregar base",
            carregar_base_participacao_municipal,
            uf,
            referencia,
        )
        malha, geojson = _carregar_com_cache(
            "malha municipal",
            territorio_utils._carregar_malha_cache,
            "P1 | callback territorial: carregar malha",
            carregar_malha_municipal,
            uf,
        )
        with etapa("P1 | atualizar mapa, indicadores e ranking", ano=ano, metrica=metrica):
            return atualizar_visualizacoes(base, malha, geojson, uf, int(ano), metrica)

    @app.callback(
        Output("p1t-concentracao", "figure"),
        Input("p1t-concentracao-metrica", "value"),
        Input("p1t-concentracao-dados", "data"),
        State("p1t-uf", "value"),
        State("p1t-referencia", "value"),
        prevent_initial_call=True,
    )
    @medir_callback("p1_atualizar_concentracao")
    def atualizar_concentracao(metrica, dados, uf, referencia):
        if not metrica:
            return {}
        with etapa("P1 | reconstruir dados de concentração", uf=uf, referencia=referencia):
            indicadores = pd.DataFrame(dados or [])
        with etapa("P1 | construir figura de concentração", metrica=metrica):
            return criar_figura_concentracao(
                indicadores,
                metrica=metrica,
                uf=uf,
                referencia=referencia,
            )

    @app.callback(
        Output("p1d-grafico", "figure"),
        Input("p1d-agrupamento", "value"),
        Input("p1d-metrica", "value"),
        Input("p1d-dados", "data"),
        prevent_initial_call=True,
    )
    @medir_callback("p1_atualizar_dependencia")
    def atualizar_dependencia(agrupamento, metrica, dados):
        if not dados:
            return {}
        with etapa("P1 | reconstruir dados de dependência", agrupamento=agrupamento):
            base = pd.DataFrame(dados)
        with etapa("P1 | construir figura de dependência", metrica=metrica):
            return criar_figura_dependencia(
                base,
                agrupamento=agrupamento or "redes",
                metrica=metrica or "percentual",
            )
