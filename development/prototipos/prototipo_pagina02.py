"""Prévia integrada da Página 02 — Perfil dos participantes e redes escolares.

Execute a partir de app_render:
    ARROW_DEFAULT_MEMORY_POOL=system ENEM_UFS_DISPONIVEIS=PA python prototipo_pagina02.py

A prévia usa a porta 8054. A estrutura visual é criada uma única vez; os callbacks
atualizam apenas os elementos afetados por cada seletor. Não altera app.py,
a Página 01 ou a produção.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")

from dash import Dash, dcc, html

APP_DIR = Path(__file__).resolve().parent
REPO_DIR = APP_DIR.parent
SRC_DIR = REPO_DIR / "src"
if SRC_DIR.is_dir() and str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# Os Parquets desta cópia de desenvolvimento ficam em app_render/data.
DATA_DIR_CANDIDATAS = (APP_DIR / "data", REPO_DIR / "data")
DATA_DIR_DADOS = next(
    (
        caminho.resolve()
        for caminho in DATA_DIR_CANDIDATAS
        if any(
            (caminho / "consumo" / f"uf={uf}" / "painel_municipal.parquet").is_file()
            for uf in os.environ.get("ENEM_UFS_DISPONIVEIS", "PA").split(",")
            if uf.strip()
        )
    ),
    None,
)
if DATA_DIR_DADOS is None:
    esperado = APP_DIR / "data" / "consumo" / "uf=<UF>" / "painel_municipal.parquet"
    raise FileNotFoundError(
        "Não encontrei os Parquets da Página 02. Caminho esperado nesta cópia: "
        f"{esperado}"
    )

try:
    from enem_pipeline import config as pipeline_config
except ImportError as exc:
    raise ImportError(
        "Não foi possível importar enem_pipeline.config a partir de src/. "
        f"Verifique o caminho {SRC_DIR}."
    ) from exc

pipeline_config.PROJECT_ROOT = APP_DIR
pipeline_config.DATA_DIR = DATA_DIR_DADOS
pipeline_config.CONSUMO_DIR = DATA_DIR_DADOS / "consumo"

from dash_utils.ufs import UFS, nome_uf
from dash_utils.config_dash import DISCIPLINAS
from pages.pagina2_dados import carregar_fontes, anos_referencia
from pages.pagina2_layout import criar_layout_pagina2
from pages.pagina2_callbacks import registrar_callbacks

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
LOG = logging.getLogger("enem.pagina02")
LOG.info("PÁGINA 02 | diretório de dados=%s", DATA_DIR_DADOS)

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

# Carga inicial única: os componentes e seus IDs permanecem montados no DOM.
grupo_inicial, dsp_inicial = carregar_fontes(UF_PADRAO, REF_PADRAO)
ANOS_INICIAIS = anos_referencia(UF_PADRAO, REF_PADRAO)
ANO_PADRAO = ANOS_INICIAIS[-1] if ANOS_INICIAIS else 2023
DISCIPLINA_PADRAO = "MT"
if DISCIPLINA_PADRAO not in DISCIPLINAS.values():
    DISCIPLINA_PADRAO = next(iter(DISCIPLINAS.values()))

app = Dash(
    __name__,
    title="Prévia Fase 2 — Página 02",
    suppress_callback_exceptions=False,
)
server = app.server

app.layout = html.Div(
    [
        html.Div(
            [
                html.Div(
                    [
                        html.Label("Unidade da Federação", htmlFor="p2-uf"),
                        dcc.Dropdown(
                            id="p2-uf",
                            options=[
                                {"label": f"{nome_uf(uf)} ({uf})", "value": uf}
                                for uf in UFS_DISPONIVEIS
                            ],
                            value=UF_PADRAO,
                            clearable=False,
                        ),
                    ],
                    className="controle-prototipo",
                ),
                html.Div(
                    [
                        html.Label("Referência territorial", htmlFor="p2-referencia"),
                        dcc.Dropdown(
                            id="p2-referencia",
                            options=[
                                {"label": "Município da escola (ESC)", "value": "ESC"},
                                {"label": "Local de prova (PROVA)", "value": "PROVA"},
                            ],
                            value=REF_PADRAO,
                            clearable=False,
                        ),
                    ],
                    className="controle-prototipo",
                ),
                html.Div(
                    [
                        html.Label("Disciplina", htmlFor="p2-disciplina"),
                        dcc.RadioItems(
                            id="p2-disciplina",
                            options=[
                                {
                                    "label": {
                                        "CH": "CH",
                                        "CN": "CN",
                                        "LC": "LC",
                                        "MT": "MT",
                                        "REDACAO": "Redação",
                                    }.get(codigo, nome),
                                    "value": codigo,
                                }
                                for nome, codigo in DISCIPLINAS.items()
                            ],
                            value=DISCIPLINA_PADRAO,
                            inline=True,
                            className="p2-segmented-control p2-global-disciplina",
                        ),
                    ],
                    className="controle-prototipo",
                ),
                html.Div(
                    [
                        html.Label("Ano de referência", htmlFor="p2-ano"),
                        dcc.Dropdown(
                            id="p2-ano",
                            options=[{"label": str(ano), "value": ano} for ano in ANOS_INICIAIS],
                            value=ANO_PADRAO,
                            clearable=False,
                        ),
                    ],
                    className="dash-control",
                ),
            ],
            className="p2-barra-controles",
        ),
        html.Div(
            criar_layout_pagina2(
                grupo=grupo_inicial,
                dsp=dsp_inicial,
                uf=UF_PADRAO,
                referencia=REF_PADRAO,
                ano=ANO_PADRAO,
                disciplina=DISCIPLINA_PADRAO,
            ),
            id="p2-conteudo",
        ),
    ],
    className="dash-app-container",
    style={"minHeight": "100vh", "background": "#f8fafc", "fontFamily": "Arial, sans-serif"},
)

registrar_callbacks(
    app,
    carregar_fontes=carregar_fontes,
    anos_referencia=anos_referencia,
    nome_uf=nome_uf,
    log=LOG,
)

if __name__ == "__main__":
    LOG.info("Iniciando prévia da Página 02 em http://127.0.0.1:8054/")
    app.run(host="127.0.0.1", port=8054, debug=False)
