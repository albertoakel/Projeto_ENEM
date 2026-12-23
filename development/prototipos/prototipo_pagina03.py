"""Prévia integrada da Página 03 — Desempenho e desigualdades territoriais.

Execute a partir do diretório app_render (após copiar pages/ e assets/):
    ARROW_DEFAULT_MEMORY_POOL=system ENEM_UFS_DISPONIVEIS=PA python prototipo_pagina03.py

A prévia usa a porta 8055 e não altera app.py nem as Páginas 01 e 02.
"""
from __future__ import annotations

import gc
import logging
import os
import sys
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")
os.environ.setdefault("ENEM_PERF_LOG", "logs/performance_pagina03.csv")

import pandas as pd
# Pandas 3+ mantém Copy-on-Write permanentemente ativo. Em versões 2.x,
# habilitamos explicitamente o comportamento sem gerar warning de depreciação.
if int(pd.__version__.split(".", 1)[0]) < 3:
    pd.options.mode.copy_on_write = True

from dash import Dash, dcc, html

APP_DIR = Path(__file__).resolve().parent
REPO_DIR = APP_DIR.parent
SRC_DIR = REPO_DIR / "src"
if SRC_DIR.is_dir() and str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

DATA_DIR_CANDIDATAS = (APP_DIR / "data", REPO_DIR / "data")
UFS_DISPONIVEIS = tuple(
    uf.strip().upper()
    for uf in os.environ.get("ENEM_UFS_DISPONIVEIS", "PA").split(",")
    if uf.strip()
)
DATA_DIR_DADOS = next(
    (
        caminho.resolve()
        for caminho in DATA_DIR_CANDIDATAS
        if any(
            (caminho / "consumo" / f"uf={uf}" / "painel_municipal.parquet").is_file()
            for uf in UFS_DISPONIVEIS
        )
    ),
    None,
)
if DATA_DIR_DADOS is None:
    esperado = APP_DIR / "data" / "consumo" / "uf=<UF>" / "painel_municipal.parquet"
    raise FileNotFoundError(
        "Não encontrei os Parquets da Página 03. Caminho esperado: "
        f"{esperado}. Copie a pasta data/consumo da sua cópia app_render."
    )

try:
    from enem_pipeline import config as pipeline_config
except ImportError as exc:
    raise ImportError(
        f"Não foi possível importar enem_pipeline.config. Verifique {SRC_DIR}."
    ) from exc

pipeline_config.PROJECT_ROOT = APP_DIR
pipeline_config.DATA_DIR = DATA_DIR_DADOS
pipeline_config.CONSUMO_DIR = DATA_DIR_DADOS / "consumo"

from dash_utils.features_names import (
    read_selected_tables, carregar_geojson_municipal, limpar_cache_geografico,
)
from dash_utils.perf import configurar_logs, etapa
from dash_utils.ufs import UFS, nome_uf
from pages.pagina3_dados import (
    DISCIPLINAS, preparar_dados_pagina3, limpar_cache_relacoes_pagina3,
    LOCK_DADOS_PAGINA3,
)
from pages.pagina3_layout import criar_layout_pagina3
from pages.pagina3_callbacks import registrar_callbacks

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
configurar_logs()
LOG = logging.getLogger("enem.pagina03")
LOG.info("PÁGINA 03 | diretório de dados=%s", DATA_DIR_DADOS)

if not UFS_DISPONIVEIS or any(uf not in UFS for uf in UFS_DISPONIVEIS):
    raise RuntimeError("ENEM_UFS_DISPONIVEIS contém uma UF inválida ou está vazia.")

UF_PADRAO = os.environ.get("ENEM_UF_PADRAO", UFS_DISPONIVEIS[0]).strip().upper()
if UF_PADRAO not in UFS_DISPONIVEIS:
    UF_PADRAO = UFS_DISPONIVEIS[0]
REF_PADRAO = os.environ.get("ENEM_REFERENCIA_PADRAO", "ESC").strip().upper()
if REF_PADRAO not in ("ESC", "PROVA"):
    REF_PADRAO = "ESC"

_CACHE_LOCK = LOCK_DADOS_PAGINA3
_CHAVE_ANALISES_ATUAL: tuple[str, str] | None = None


@lru_cache(maxsize=1)
def _carregar_analises_cacheado(uf: str, referencia: str):
    LOG.info("PÁGINA 03 | leitura seletiva solicitada | UF=%s | referência=%s", uf, referencia)
    with etapa("P3 | leitura seletiva das quatro bases", uf=uf, referencia=referencia):
        fontes = read_selected_tables(
            uf, P=referencia,
            bases=("painel", "faixa", "grupo", "dsp"),
            mapear_municipios=True,
        )
    painel = fontes["painel"]["data"]
    faixa = fontes["faixa"]["data"]
    grupo = fontes["grupo"]["data"]
    dsp = fontes["dsp"]["data"]
    LOG.info(
        "PÁGINA 03 | fontes tabulares lidas | painel=%s | faixa=%s | grupo=%s | dsp=%s",
        len(painel), len(faixa), len(grupo), len(dsp),
    )
    with etapa("P3 | carregar GeoJSON da UF selecionada", uf=uf):
        geojson = carregar_geojson_municipal(uf)
    with etapa("P3 | preparar produtos analíticos principais", uf=uf, referencia=referencia):
        analises = preparar_dados_pagina3(
            painel=painel, faixa=faixa, grupo=grupo, dsp=dsp,
            shape=None, referencia=referencia, geojson=geojson,
        )
    # O cache mantém apenas produtos da página. As tabelas brutas são descartadas.
    del fontes, painel, faixa, grupo, dsp, geojson
    gc.collect()
    return analises


def carregar_analises(uf: str, referencia: str):
    """Mantém apenas a combinação ativa e libera a anterior antes da nova carga."""
    global _CHAVE_ANALISES_ATUAL
    chave = (str(uf).strip().upper(), str(referencia).strip().upper())
    with _CACHE_LOCK:
        if _CHAVE_ANALISES_ATUAL != chave:
            # Não aguardar o término da nova leitura para evictar o conjunto antigo.
            _carregar_analises_cacheado.cache_clear()
            limpar_cache_relacoes_pagina3()
            if _CHAVE_ANALISES_ATUAL is not None and _CHAVE_ANALISES_ATUAL[0] != chave[0]:
                # Ao mudar de UF, libera também os atributos e a geometria da UF anterior.
                limpar_cache_geografico()
            gc.collect()
            _CHAVE_ANALISES_ATUAL = chave
        antes = _carregar_analises_cacheado.cache_info()
        resultado = _carregar_analises_cacheado(*chave)
        depois = _carregar_analises_cacheado.cache_info()
    from dash_utils.perf import registrar_evento
    hits = depois.hits - antes.hits
    misses = depois.misses - antes.misses
    registrar_evento(
        "P3 | cache análises principais",
        situacao="MISS" if misses else "HIT" if hits else "INDETERMINADO",
        hits_delta=hits, misses_delta=misses,
        tamanho=depois.currsize, limite=depois.maxsize,
        uf=chave[0], referencia=chave[1],
    )
    return resultado


with etapa("P3 | carga inicial das análises principais", uf=UF_PADRAO, referencia=REF_PADRAO):
    dados_iniciais = carregar_analises(UF_PADRAO, REF_PADRAO)
if not dados_iniciais["anos"]:
    raise RuntimeError(
        f"Não há dados elegíveis a partir de {2009} para UF={UF_PADRAO} e referência={REF_PADRAO}."
    )
ANO_PADRAO = dados_iniciais["anos"][-1]
DISCIPLINAS_DISPONIVEIS = dados_iniciais["disciplinas"]
DISCIPLINA_PADRAO = "MT" if "MT" in DISCIPLINAS_DISPONIVEIS else DISCIPLINAS_DISPONIVEIS[0]

app = Dash(
    __name__,
    title="Prévia Fase 2 — Página 03",
    suppress_callback_exceptions=False,
)
server = app.server

app.layout = html.Div(
    [
        html.Div(
            [
                html.Div(
                    [
                        html.Label("Unidade da Federação", htmlFor="p3-uf"),
                        dcc.Dropdown(
                            id="p3-uf",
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
                        html.Label("Referência territorial", htmlFor="p3-referencia"),
                        dcc.Dropdown(
                            id="p3-referencia",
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
                        html.Label("Disciplina", htmlFor="p3-disciplina"),
                        dcc.RadioItems(
                            id="p3-disciplina",
                            options=[
                                {"label": {"CH": "CH", "CN": "CN", "LC": "LC", "MT": "MT", "REDACAO": "Redação"}.get(d, d), "value": d}
                                for d in DISCIPLINAS_DISPONIVEIS
                            ],
                            value=DISCIPLINA_PADRAO,
                            inline=True,
                            className="p3-segmented-control p3-global-disciplina",
                        ),
                    ],
                    className="controle-prototipo",
                ),
                html.Div(
                    [
                        html.Label("Ano de referência", htmlFor="p3-ano"),
                        dcc.Dropdown(
                            id="p3-ano",
                            options=[{"label": str(a), "value": int(a)} for a in dados_iniciais["anos"]],
                            value=ANO_PADRAO,
                            clearable=False,
                            searchable=False,
                        ),
                    ],
                    className="controle-prototipo",
                ),
            ],
            className="barra-controles p3-barra-controles",
        ),
        html.Div(
            criar_layout_pagina3(
                dados_iniciais, UF_PADRAO, REF_PADRAO,
                ANO_PADRAO, DISCIPLINA_PADRAO,
            ),
            id="p3-conteudo",
        ),
    ],
    className="prototipo-container p3-prototipo-container",
)

# O cache unitário passa a ser o único dono dos dados preparados; não manter
# também uma referência global ao primeiro conjunto depois de montar o layout.
del dados_iniciais

registrar_callbacks(app, carregar_analises)

if __name__ == "__main__":
    LOG.info("PÁGINA 03 | iniciando servidor | http://127.0.0.1:8055")
    app.run(host="127.0.0.1", port=8055, debug=False)
