"""Ponto de entrada da prévia integrada da Página 1.

Execute a partir de app_render:
    ARROW_DEFAULT_MEMORY_POOL=system ENEM_UFS_DISPONIVEIS=PA python prototipo_pagina01.py

Os callbacks e a composição dos módulos ficam em pages/pagina1_*.py.
"""

from __future__ import annotations

import logging
import os

os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")
os.environ.setdefault("ENEM_PERF_LOG", "logs/performance_pagina01.csv")

import pandas as pd
pd.options.mode.copy_on_write = True

from dash import Dash, dcc, html

from dash_utils.perf import configurar_logs
from dash_utils.ufs import UFS, nome_uf
from pages.pagina1_callbacks import registrar_callbacks

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
configurar_logs()
LOG = logging.getLogger("enem.pagina1")

UFS_DISPONIVEIS = tuple(
    uf.strip().upper()
    for uf in os.environ.get("ENEM_UFS_DISPONIVEIS", "PA").split(",")
    if uf.strip()
)
if not UFS_DISPONIVEIS or any(uf not in UFS for uf in UFS_DISPONIVEIS):
    raise RuntimeError("ENEM_UFS_DISPONIVEIS contém uma UF inválida ou está vazia.")

UF_PADRAO = os.environ.get("ENEM_UF_PADRAO", UFS_DISPONIVEIS[0]).strip().upper()
if UF_PADRAO not in UFS_DISPONIVEIS:
    UF_PADRAO = UFS_DISPONIVEIS[0]

REF_PADRAO = os.environ.get("ENEM_REFERENCIA_PADRAO", "ESC").strip().upper()
if REF_PADRAO not in ("ESC", "PROVA"):
    REF_PADRAO = "ESC"

app = Dash(
    __name__,
    title="Prévia Fase 2 — Página 01 completa",
    suppress_callback_exceptions=True,
)
server = app.server

app.layout = html.Div(
    [
        html.Div(
            [
                html.Div(
                    [
                        html.Label("Unidade da Federação", htmlFor="p1t-uf"),
                        dcc.Dropdown(
                            id="p1t-uf",
                            options=[
                                {"label": f"{nome_uf(uf)} ({uf})", "value": uf}
                                for uf in UFS_DISPONIVEIS
                            ],
                            value=UF_PADRAO,
                            clearable=False,
                        ),
                    ],
                    className="dash-control",
                ),
                html.Div(
                    [
                        html.Label("Referência territorial", htmlFor="p1t-referencia"),
                        dcc.Dropdown(
                            id="p1t-referencia",
                            options=[
                                {"label": "Município da escola (ESC)", "value": "ESC"},
                                {"label": "Local de prova (PROVA)", "value": "PROVA"},
                            ],
                            value=REF_PADRAO,
                            clearable=False,
                        ),
                    ],
                    className="dash-control",
                ),
                html.Div(
                    [
                        html.Label("Ano de referência", htmlFor="p1t-ano"),
                        dcc.Dropdown(
                            id="p1t-ano",
                            options=[],
                            value=None,
                            clearable=False,
                            placeholder="Carregando anos...",
                        ),
                    ],
                    className="dash-control",
                ),
            ],
            className="dash-global-controls p1-global-controls",
            style={
                "display": "grid",
                "gridTemplateColumns": "repeat(auto-fit, minmax(190px, 1fr))",
                "gap": "14px",
                "maxWidth": "1800px",
                "margin": "0 auto",
                "padding": "16px 22px",
                "background": "#ffffff",
                "borderBottom": "1px solid #e2e8f0",
                # Barra flutuante: replica o comportamento sticky da Página 03.
                "position": "sticky",
                "top": "0",
                "zIndex": 1000,
                "boxShadow": "0 4px 12px rgba(15, 23, 42, 0.08)",
                "boxSizing": "border-box",
                "width": "100%",
            },
        ),
        html.Div(id="p1t-conteudo"),
    ],
    className="dash-app-container",
)

registrar_callbacks(app)

if __name__ == "__main__":
    LOG.info("Iniciando prévia integrada da Página 1 em http://127.0.0.1:8053/")
    app.run(host="127.0.0.1", port=8053, debug=False)
