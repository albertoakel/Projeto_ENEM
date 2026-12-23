# update: 21/12/2026 - 11:33 (UTC-3)
"""Composição geral dos quatro módulos da Página 1 — Participação e acesso ao ENEM."""

from __future__ import annotations

import pandas as pd
from dash import html

from dash_utils.perf import etapa

from pages.pagina1_modulo1 import (
    calcular_serie_da_base_municipal,
    criar_layout_modulo1,
)
from pages.pagina1_modulo2 import criar_layout_modulo2
from pages.pagina1_modulo3 import criar_layout_modulo3
from pages.pagina1_modulo4 import criar_layout_modulo4


def criar_layout_pagina1(
    base: pd.DataFrame,
    malha: pd.DataFrame,
    geojson: dict,
    base_acesso: pd.DataFrame,
    uf: str,
    referencia: str,
):
    """Monta os quatro módulos usando bases carregadas pelo ponto de entrada."""
    if base.empty:
        raise ValueError("A base municipal da Página 1 está vazia.")
    if base_acesso.empty:
        raise ValueError("A base complementar de participação e acesso está vazia.")

    with etapa("P1 | M1 calcular série de participação", uf=uf, referencia=referencia):
        serie_participacao = calcular_serie_da_base_municipal(base)

    with etapa("P1 | M1 construir layout e figuras", uf=uf):
        modulo1 = criar_layout_modulo1(
            serie=serie_participacao,
            base_acesso=base_acesso,
            uf=uf,
            referencia=referencia,
        )

    with etapa("P1 | M2 construir layout e figuras territoriais", uf=uf):
        modulo2 = criar_layout_modulo2(
            base=base,
            malha=malha,
            geojson=geojson,
            uf=uf,
            referencia=referencia,
        )

    with etapa("P1 | M3 construir layout e figura de concentração", uf=uf, referencia=referencia):
        modulo3 = criar_layout_modulo3(
            base=base,
            uf=uf,
            referencia=referencia,
        )

    with etapa("P1 | M4 construir layout e figura de dependência"):
        modulo4 = criar_layout_modulo4(base_acesso)

    with etapa("P1 | compor container final dos quatro módulos"):
        layout = html.Div(
            [modulo1, modulo2, modulo3, modulo4],
            className="dash-page p1-page",
        )
    return layout

