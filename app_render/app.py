# update: 23/12/2026 - 18:47 (UTC-3)
"""Dashboard ENEM — Fase 2.

Aplicação única com navegação entre as três páginas analíticas.

Execução local (a partir de app_render/):
    ARROW_DEFAULT_MEMORY_POOL=system \
    ENEM_UFS_DISPONIVEIS=PA \
    python app.py

Deploy (exemplo):
    gunicorn app:server --bind 0.0.0.0:$PORT

As páginas são montadas sob demanda. Seus filtros permanecem separados,
pois cada página possui recortes e controles próprios.
update 15/12/2026 - 16:00
"""
from __future__ import annotations

import ctypes
import gc
import logging
import os
from functools import lru_cache
from pathlib import Path
from threading import RLock

from memory_bootstrap import (
    exportar_marcos as _exportar_marcos_bootstrap,
    registrar_marco as _registrar_marco_bootstrap,
)

_registrar_marco_bootstrap("00 | app.py após imports padrão, antes do ambiente")

os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")
os.environ.setdefault("ENEM_PERF_LOG", "logs/performance_dashboard_diagnostico.csv")
os.environ.setdefault("ENEM_PERF_INTERVAL", "0.05")
_registrar_marco_bootstrap("01 | ambiente configurado, antes de importar Pandas")

import pandas as pd
_registrar_marco_bootstrap("02 | após import Pandas")
from dash import Dash, Input, Output, State, ctx, dcc, html
from dash.exceptions import PreventUpdate
_registrar_marco_bootstrap("03 | após import Dash")


# -----------------------------------------------------------------------------
# Caminhos e configuração dos dados
# -----------------------------------------------------------------------------

APP_DIR = Path(__file__).resolve().parent
REPO_DIR = APP_DIR.parent
UFS_DISPONIVEIS = tuple(
    uf.strip().upper()
    for uf in os.environ.get("ENEM_UFS_DISPONIVEIS", "PA").split(",")
    if uf.strip()
)

DATA_DIR_CANDIDATAS = (APP_DIR / "data", REPO_DIR / "data")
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
        "Não encontrei os Parquets do Dashboard ENEM. Caminho esperado: "
        f"{esperado}. Verifique a pasta data/consumo da cópia app_render."
    )

from dash_utils import config as pipeline_config

# Os utilitários de processamento e as Páginas 2/3 devem apontar para a cópia
# de dados independente localizada em app_render/data.
pipeline_config.PROJECT_ROOT = APP_DIR
pipeline_config.DATA_DIR = DATA_DIR_DADOS
pipeline_config.CONSUMO_DIR = DATA_DIR_DADOS / "consumo"

# Pandas 2.x: manter o mesmo comportamento Copy-on-Write usado no protótipo P3.
if int(pd.__version__.split(".", 1)[0]) < 3:
    pd.options.mode.copy_on_write = True

from dash_utils.perf import (
    configurar_logs,
    etapa,
    medir_callback,
    registrar_marco,
    registrar_marco_bootstrap,
    instrumentar_requisicoes_flask,
)
from dash_utils.ufs import UFS, nome_uf

_registrar_marco_bootstrap("04 | após importar utilitários centrais")

if not UFS_DISPONIVEIS or any(uf not in UFS for uf in UFS_DISPONIVEIS):
    raise RuntimeError(
        "ENEM_UFS_DISPONIVEIS contém uma UF inválida ou está vazia. "
        f"Valores recebidos: {UFS_DISPONIVEIS!r}"
    )

UF_PADRAO = os.environ.get("ENEM_UF_PADRAO", UFS_DISPONIVEIS[0]).strip().upper()
if UF_PADRAO not in UFS_DISPONIVEIS:
    UF_PADRAO = UFS_DISPONIVEIS[0]

REF_PADRAO = os.environ.get("ENEM_REFERENCIA_PADRAO", "ESC").strip().upper()
if REF_PADRAO not in ("ESC", "PROVA"):
    REF_PADRAO = "ESC"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
configurar_logs()
LOG = logging.getLogger("enem.dashboard")
_exportar_marcos_bootstrap(registrar_marco_bootstrap)
registrar_marco("04a | após configurar logging")


def _solicitar_liberacao_heap_glibc() -> int | None:
    """Solicita ao alocador glibc a devolução de páginas livres ao sistema.

    É uma etapa diagnóstica após a limpeza dos caches. Retorna 1 quando a
    glibc informa que conseguiu liberar memória, 0 quando não liberou e None
    quando malloc_trim não está disponível (por exemplo, fora de glibc).
    Não altera objetos ainda referenciados pela aplicação.
    """
    try:
        libc = ctypes.CDLL("libc.so.6")
        malloc_trim = libc.malloc_trim
    except (OSError, AttributeError):
        return None

    malloc_trim.argtypes = [ctypes.c_size_t]
    malloc_trim.restype = ctypes.c_int
    try:
        return int(malloc_trim(0))
    except Exception:
        LOG.exception("MEMÓRIA | falha ao executar malloc_trim(0)")
        return None
LOG.info("DASHBOARD ENEM | diretório da aplicação=%s", APP_DIR)
LOG.info("DASHBOARD ENEM | diretório de dados=%s", DATA_DIR_DADOS)
LOG.info("DASHBOARD ENEM | UFs disponíveis=%s | padrão=%s | referência=%s",
         UFS_DISPONIVEIS, UF_PADRAO, REF_PADRAO)

# -----------------------------------------------------------------------------
# Página 1 — Participação e acesso
# -----------------------------------------------------------------------------

from pages.pagina1_callbacks import registrar_callbacks as registrar_callbacks_p1
from pages.pagina1_layout import criar_layout_pagina1
from dash_utils.participacao_acesso import carregar_base_acesso_anual
from dash_utils.territorio import (
    carregar_base_participacao_municipal,
    carregar_malha_municipal,
)
registrar_marco("05 | após importar módulos e dados da Página 1")


def criar_pagina1(uf_sel: str, ref_sel: str) -> html.Div:
    """Cria a estrutura inicial da Página 1 ao entrar nela pela navegação."""
    LOG.info("PÁGINA 01 | montando página | UF=%s | referência=%s", uf_sel, ref_sel)
    with etapa("P1 | carregar participação municipal", uf=uf_sel, referencia=ref_sel):
        base = carregar_base_participacao_municipal(uf_sel, ref_sel)
    with etapa("P1 | carregar malha municipal", uf=uf_sel):
        malha, geojson = carregar_malha_municipal(uf_sel)
    with etapa("P1 | carregar participação e acesso", uf=uf_sel, referencia=ref_sel):
        base_acesso = carregar_base_acesso_anual(uf_sel, ref_sel)

    conteudo_inicial = criar_layout_pagina1(
        base=base,
        malha=malha,
        geojson=geojson,
        base_acesso=base_acesso,
        uf=uf_sel,
        referencia=ref_sel,
    )
    anos = sorted(
        pd.to_numeric(base["ano"], errors="coerce")
        .dropna()
        .astype(int)
        .unique()
        .tolist()
    )
    opcoes_ano = [{"label": str(ano), "value": int(ano)} for ano in anos]
    ano_padrao = int(anos[-1]) if anos else None

    return html.Div(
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
                                value=uf_sel,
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
                                value=ref_sel,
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
                                options=opcoes_ano,
                                value=ano_padrao,
                                clearable=False,
                                placeholder="Sem anos disponíveis",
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
                    "position": "sticky",
                    "top": "0",
                    "zIndex": 1000,
                    "boxShadow": "0 4px 12px rgba(15, 23, 42, 0.08)",
                    "boxSizing": "border-box",
                    "width": "100%",
                },
            ),
            html.Div(conteudo_inicial, id="p1t-conteudo"),
        ],
        className="dash-app-container",
        style={
            "width": "100%",
            "maxWidth": "1600px",
            "boxSizing": "border-box",
            "margin": "0 auto",
        },
    )


# -----------------------------------------------------------------------------
# Página 2 — Perfil dos participantes e redes escolares
# -----------------------------------------------------------------------------

from dash_utils.config_dash import DISCIPLINAS
from pages.pagina2_callbacks import registrar_callbacks as registrar_callbacks_p2
from pages.pagina2_dados import (
    carregar_fontes,
    anos_referencia,
)
from pages.pagina2_layout import criar_layout_pagina2
registrar_marco("06 | após importar módulos da Página 2")


def criar_pagina2(uf_sel: str, ref_sel: str) -> html.Div:
    """Carrega as fontes e monta a Página 2 somente quando ela é aberta."""
    LOG.info("PÁGINA 02 | montando página | UF=%s | referência=%s", uf_sel, ref_sel)
    with etapa("P2 | carregar fontes", uf=uf_sel, referencia=ref_sel):
        grupo, dsp = carregar_fontes(uf_sel, ref_sel)
        anos = anos_referencia(uf_sel, ref_sel)

    ano_padrao = anos[-1] if anos else 2023
    disciplina_padrao = "MT"
    if disciplina_padrao not in DISCIPLINAS.values():
        disciplina_padrao = next(iter(DISCIPLINAS.values()))

    conteudo_inicial = criar_layout_pagina2(
        grupo=grupo,
        dsp=dsp,
        uf=uf_sel,
        referencia=ref_sel,
        ano=ano_padrao,
        disciplina=disciplina_padrao,
    )

    rotulos_disciplina = {
        "CH": "CH",
        "CN": "CN",
        "LC": "LC",
        "MT": "MT",
        "REDACAO": "Redação",
    }
    opcoes_disciplina = [
        {"label": rotulos_disciplina.get(codigo, nome), "value": codigo}
        for nome, codigo in DISCIPLINAS.items()
    ]

    return html.Div(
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
                                value=uf_sel,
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
                                value=ref_sel,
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
                                options=opcoes_disciplina,
                                value=disciplina_padrao,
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
                                options=[{"label": str(ano), "value": ano} for ano in anos],
                                value=ano_padrao,
                                clearable=False,
                            ),
                        ],
                        className="controle-prototipo",
                    ),
                ],
                className="p2-barra-controles",
            ),
            html.Div(conteudo_inicial, id="p2-conteudo"),
        ],
        className="dash-app-container",
        style={
            "width": "100%",
            "maxWidth": "1600px",
            "boxSizing": "border-box",
            "margin": "0 auto",
            "minHeight": "100vh",
            "background": "#f8fafc",
            "fontFamily": "Arial, sans-serif",
        },
    )


# -----------------------------------------------------------------------------
# Página 3 — Desempenho e desigualdades territoriais
# -----------------------------------------------------------------------------

# O registro dos callbacks é leve e permanece na inicialização do Dash.
# Os módulos de dados, leitores Parquet/GeoJSON e visualizações são importados
# somente quando a Página 3 é efetivamente aberta.
from pages.pagina3_callbacks import registrar_callbacks as registrar_callbacks_p3
registrar_marco("07 | após registrar callbacks leves da Página 3")

_P3_IMPORT_LOCK = RLock()
_P3_DADOS_MOD = None
_P3_FONTES_MOD = None
_P3_LAYOUT_FN = None
_P3_MODULO2_MOD = None
_CHAVE_ANALISES_ATUAL_P3: tuple[str, str] | None = None


def _obter_modulos_dados_p3():
    """Importa uma única vez a camada analítica e os leitores da Página 3."""
    global _P3_DADOS_MOD, _P3_FONTES_MOD
    with _P3_IMPORT_LOCK:
        if _P3_DADOS_MOD is None:
            registrar_marco("P3 | antes do import da camada analítica")
            from pages import pagina3_dados as modulo_dados
            _P3_DADOS_MOD = modulo_dados
            registrar_marco("P3 | após import da camada analítica")

        if _P3_FONTES_MOD is None:
            registrar_marco("P3 | antes do import dos leitores Parquet/GeoJSON")
            from dash_utils import features_names as modulo_fontes
            _P3_FONTES_MOD = modulo_fontes
            registrar_marco("P3 | após import dos leitores Parquet/GeoJSON")

    return _P3_DADOS_MOD, _P3_FONTES_MOD


def _obter_modulos_visuais_p3():
    """Importa módulos gráficos da P3 somente após preparar os dados iniciais."""
    global _P3_LAYOUT_FN, _P3_MODULO2_MOD
    with _P3_IMPORT_LOCK:
        if _P3_LAYOUT_FN is None:
            registrar_marco("P3 | antes do import dos módulos de visualização")
            from pages.pagina3_layout import criar_layout_pagina3
            from pages import pagina3_modulo2 as modulo2
            _P3_LAYOUT_FN = criar_layout_pagina3
            _P3_MODULO2_MOD = modulo2
            registrar_marco("P3 | após import dos módulos de visualização")
    return _P3_LAYOUT_FN, _P3_MODULO2_MOD


@lru_cache(maxsize=1)
def _carregar_analises_p3_cacheado(uf: str, referencia: str) -> dict:
    """Lê as bases da P3 em sequência e retém apenas produtos analíticos."""
    dados_p3, fontes_p3 = _obter_modulos_dados_p3()
    LOG.info("PÁGINA 03 | leitura sequencial | UF=%s | referência=%s", uf, referencia)

    def _ler_base(base: str) -> pd.DataFrame:
        fontes = fontes_p3.read_selected_tables(
            uf,
            P=referencia,
            bases=(base,),
            # Apenas painel precisa dos nomes municipais nesta etapa. DSP e
            # grupo são recortados à UF sem replicar nomes em todas as linhas.
            mapear_municipios=(base == "painel"),
            filtrar_uf=True,
            colunas_por_base={base: dados_p3.COLUNAS_P3_INICIAIS[base]},
            filtros_por_base=(
                {base: dados_p3.FILTROS_P3_INICIAIS[base]}
                if base in dados_p3.FILTROS_P3_INICIAIS
                else None
            ),
        )
        dados = fontes[base]["data"]
        del fontes
        return dados

    # 1. O painel fornece o número de participantes por município/ano.
    with etapa("P3 | leitura seletiva painel", uf=uf, referencia=referencia):
        painel = _ler_base("painel")

    # 2. Lê DSP e o consolida imediatamente em município/ano/disciplina.
    with etapa("P3 | leitura seletiva DSP", uf=uf, referencia=referencia):
        dsp = _ler_base("dsp")

    with etapa("P3 | consolidar DSP em desempenho municipal", uf=uf, referencia=referencia):
        desempenho_preparado = dados_p3.preparar_desempenho_pagina3(
            painel=painel,
            dsp=dsp,
            referencia=referencia,
            # read_selected_tables já garante o filtro territorial nas duas
            # fontes; não repetir conversão de strings e máscaras nesta etapa.
            referencia_ja_filtrada=True,
            incluir_colunas_auxiliares=False,
        )

    # Libera as duas fontes brutas antes de ler grupo.
    del painel, dsp
    gc.collect()

    # 3. Lê grupo e prepara apenas o produto inicial usado pela P3.
    with etapa("P3 | leitura seletiva grupo", uf=uf, referencia=referencia):
        grupo = _ler_base("grupo")

    with etapa("P3 | preparar médias da base grupo", uf=uf, referencia=referencia):
        medias_grupos_preparadas = dados_p3.preparar_produtos_grupos_pagina3(
            grupo=grupo,
            referencia=referencia,
        )

    del grupo
    gc.collect()

    # 4. Finaliza a P3 somente com os DataFrames reduzidos.
    with etapa("P3 | carregar GeoJSON da UF", uf=uf):
        geojson = fontes_p3.carregar_geojson_municipal(uf)

    with etapa("P3 | montar produtos analíticos da Página 3", uf=uf, referencia=referencia):
        analises = dados_p3.preparar_dados_pagina3(
            referencia=referencia,
            geojson=geojson,
            desempenho_preparado=desempenho_preparado,
            medias_grupos_preparadas=medias_grupos_preparadas,
        )

    del desempenho_preparado, medias_grupos_preparadas, geojson
    gc.collect()
    return analises


def carregar_analises_p3(uf: str, referencia: str) -> dict:
    """Mantém apenas uma combinação UF/referência, conforme o protótipo validado."""
    global _CHAVE_ANALISES_ATUAL_P3
    dados_p3, fontes_p3 = _obter_modulos_dados_p3()
    chave = (str(uf).strip().upper(), str(referencia).strip().upper())
    with dados_p3.LOCK_DADOS_PAGINA3:
        if _CHAVE_ANALISES_ATUAL_P3 != chave:
            _carregar_analises_p3_cacheado.cache_clear()
            dados_p3.limpar_cache_relacoes_pagina3()
            if (
                _CHAVE_ANALISES_ATUAL_P3 is not None
                and _CHAVE_ANALISES_ATUAL_P3[0] != chave[0]
            ):
                fontes_p3.limpar_cache_geografico()
            gc.collect()
            _CHAVE_ANALISES_ATUAL_P3 = chave

        antes = _carregar_analises_p3_cacheado.cache_info()
        resultado = _carregar_analises_p3_cacheado(*chave)
        depois = _carregar_analises_p3_cacheado.cache_info()

    # A versão recente de perf.py registra eventos de cache; manter compatibilidade
    # com a versão local caso essa função auxiliar não esteja disponível.
    try:
        from dash_utils.perf import registrar_evento
    except ImportError:
        registrar_evento = None

    if registrar_evento is not None:
        hits = depois.hits - antes.hits
        misses = depois.misses - antes.misses
        registrar_evento(
            "P3 | cache análises principais",
            situacao="MISS" if misses else "HIT" if hits else "INDETERMINADO",
            hits_delta=hits,
            misses_delta=misses,
            tamanho=depois.currsize,
            limite=depois.maxsize,
            uf=chave[0],
            referencia=chave[1],
        )
    return resultado


def limpar_cache_pagina(pagina: str) -> None:
    """Preserva os dados principais preparados e descarta apenas caches transitórios.

    Cada página já mantém um cache limitado a uma única UF/referência. Limpar
    esses caches a cada navegação força releituras e novas alocações, elevando
    progressivamente o patamar de RSS. A troca de UF/referência continua
    substituindo a entrada anterior nas próprias funções de carregamento.

    Ao sair da P3, são descartados apenas os resultados sob demanda do Módulo 4
    e os índices auxiliares do Módulo 2. O conjunto analítico principal da P3
    permanece em cache para reutilização ao retornar à página.
    """
    caches_auxiliares = "nenhum"

    if pagina == "pagina3" and _P3_DADOS_MOD is not None:
        with _P3_DADOS_MOD.LOCK_DADOS_PAGINA3:
            _P3_DADOS_MOD.limpar_cache_relacoes_pagina3()
            if _P3_MODULO2_MOD is not None:
                _P3_MODULO2_MOD.limpar_caches_modulo2()
        caches_auxiliares = "relações P3 e índices auxiliares M2"

    with etapa("APP | gc.collect após limpeza de caches", pagina_anterior=pagina):
        coletados = gc.collect()
    with etapa("APP | malloc_trim após limpeza de caches", pagina_anterior=pagina):
        trim = _solicitar_liberacao_heap_glibc()
    registrar_marco(
        "APP | após limpeza de caches e coleta de lixo",
        pagina_anterior=pagina,
        gc_coletados=coletados,
        glibc_malloc_trim=trim,
    )
    LOG.info(
        "DASHBOARD ENEM | navegação | página_anterior=%s "
        "| caches_principais=preservados | caches_auxiliares_liberados=%s "
        "| gc_coletados=%s | glibc_malloc_trim=%s",
        pagina,
        caches_auxiliares,
        coletados,
        "indisponível" if trim is None else trim,
    )



def criar_pagina3(uf_sel: str, ref_sel: str) -> html.Div:
    """Carrega e monta a Página 3 apenas quando ela é selecionada."""
    LOG.info("PÁGINA 03 | montando página | UF=%s | referência=%s", uf_sel, ref_sel)
    with etapa("P3 | carga inicial das análises", uf=uf_sel, referencia=ref_sel):
        dados = carregar_analises_p3(uf_sel, ref_sel)

    anos = dados.get("anos", [])
    disciplinas_disponiveis = dados.get("disciplinas", [])
    if not anos or not disciplinas_disponiveis:
        raise RuntimeError(
            f"Não há dados elegíveis a partir de 2009 para UF={uf_sel} "
            f"e referência={ref_sel}."
        )

    ano_padrao = int(anos[-1])
    disciplina_padrao = (
        "MT" if "MT" in disciplinas_disponiveis else disciplinas_disponiveis[0]
    )
    criar_layout, _ = _obter_modulos_visuais_p3()
    conteudo_inicial = criar_layout(
        dados,
        uf_sel,
        ref_sel,
        ano_padrao,
        disciplina_padrao,
    )

    # A referência dos dados fica somente no cache unitário da Página 3.
    del dados

    return html.Div(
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
                                value=uf_sel,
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
                                value=ref_sel,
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
                                    {
                                        "label": {
                                            "CH": "CH",
                                            "CN": "CN",
                                            "LC": "LC",
                                            "MT": "MT",
                                            "REDACAO": "Redação",
                                        }.get(d, d),
                                        "value": d,
                                    }
                                    for d in disciplinas_disponiveis
                                ],
                                value=disciplina_padrao,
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
                                options=[{"label": str(ano), "value": int(ano)} for ano in anos],
                                value=ano_padrao,
                                clearable=False,
                                searchable=False,
                            ),
                        ],
                        className="controle-prototipo",
                    ),
                ],
                className="barra-controles p3-barra-controles",
            ),
            html.Div(conteudo_inicial, id="p3-conteudo"),
        ],
        className="dash-app-container prototipo-container p3-prototipo-container",
        style={
            "width": "100%",
            "maxWidth": "1600px",
            "boxSizing": "border-box",
            "margin": "0 auto",
        },
    )


# -----------------------------------------------------------------------------
# Aplicação Dash e registro dos callbacks
# -----------------------------------------------------------------------------

app = Dash(
    __name__,
    title="Dashboard ENEM — Fase 2",
    assets_folder=str(APP_DIR / "assets"),
    suppress_callback_exceptions=True,
)
server = app.server
instrumentar_requisicoes_flask(server)
registrar_marco("08 | após criar aplicação Dash e instrumentar requisições")

app.layout = html.Div(
    [
        html.Header(
            [
                html.Div(
                    [
                        html.Div("ENEM · FASE 2", className="dashboard-eyebrow"),
                        html.H1("Painel de exploração dos resultados", className="dashboard-title"),
                    ],
                    className="dashboard-brand",
                ),
                dcc.Tabs(
                    id="navegacao-paginas",
                    value="pagina1",
                    children=[
                        dcc.Tab(label="01 · Participação e acesso", value="pagina1"),
                        dcc.Tab(label="02 · Perfil e redes escolares", value="pagina2"),
                        dcc.Tab(label="03 · Desempenho e desigualdades", value="pagina3"),
                    ],
                    parent_style={"borderBottom": "1px solid #dbe2ea"},
                    style={"maxWidth": "1100px"},
                ),
            ],
            className="dashboard-header",
            style={
                "background": "#ffffff",
                "padding": "18px 28px 0",
                "borderBottom": "1px solid #e2e8f0",
            },
        ),
        dcc.Loading(
            html.Div(
                id="conteudo-pagina",
                className="dashboard-content",
                children=html.Div("Carregando a Página 01...", className="dashboard-loading"),
            ),
            # O indicador global reage somente à troca/montagem da página.
            # Atualizações de gráficos, KPIs e tabelas internas não o acionam.
            target_components={"conteudo-pagina": "children"},
            type="circle",
            color="#345995",
            delay_show=200,
            delay_hide=120,
            # Mantém o conteúdo anterior perceptível durante a navegação.
            overlay_style={
                "visibility": "visible",
                "opacity": 0.45,
                "backgroundColor": "white",
            },
        ),
        dcc.Store(id="pagina-anterior-store", data="pagina1", storage_type="memory"),
        # Filtros compartilhados entre as páginas (mantidos na aba do navegador).
        dcc.Store(
            id="filtros-globais",
            data={"uf": UF_PADRAO, "referencia": REF_PADRAO},
            storage_type="session",
        ),
    ],
    className="dashboard-shell",
    style={
        "minHeight": "100vh",
        "background": "#f8fafc",
        "fontFamily": "Arial, sans-serif",
    },
)

# Os callbacks são registrados uma única vez. Como os IDs de cada página têm
# prefixos próprios (p1t-, p2- e p3-), não há colisão entre as três estruturas.
registrar_marco("08b | após construir app.layout")
registrar_callbacks_p1(app)
registrar_callbacks_p2(
    app,
    carregar_fontes=carregar_fontes,
    anos_referencia=anos_referencia,
    nome_uf=nome_uf,
    log=LOG,
)
registrar_callbacks_p3(app, carregar_analises_p3)
registrar_marco("09 | após registrar callbacks das três páginas")


def registrar_sincronizacao(prefixo: str) -> None:
    """Grava no Store o filtro que mudou na página de prefixo informado."""

    @app.callback(
        Output("filtros-globais", "data", allow_duplicate=True),
        Input(f"{prefixo}-uf", "value"),
        Input(f"{prefixo}-referencia", "value"),
        State("filtros-globais", "data"),
        prevent_initial_call=True,
    )
    def salvar_filtros(uf, referencia, filtros):
        # Na montagem da página não há um único filtro alterado: não gravar,
        # para não sobrescrever a escolha do usuário.
        if len(ctx.triggered_prop_ids) != 1:
            raise PreventUpdate
        campo = next(iter(ctx.triggered_prop_ids.values())).rsplit("-", 1)[1]
        valor = {"uf": uf, "referencia": referencia}[campo]
        if valor is None:
            raise PreventUpdate
        return {**(filtros or {}), campo: valor}


for _prefixo in ("p1t", "p2", "p3"):
    registrar_sincronizacao(_prefixo)


@app.callback(
    Output("conteudo-pagina", "children"),
    Output("pagina-anterior-store", "data"),
    Input("navegacao-paginas", "value"),
    State("pagina-anterior-store", "data"),
    State("filtros-globais", "data"),
)
@medir_callback("navegar_pagina")
def navegar_pagina(pagina: str, pagina_anterior: str | None, filtros: dict | None):
    """Libera caches transitórios e reutiliza os dados principais já preparados."""
    if pagina_anterior and pagina_anterior != pagina:
        with etapa(
            "APP | liberar cache da página anterior",
            pagina_anterior=pagina_anterior,
            pagina_atual=pagina,
        ):
            limpar_cache_pagina(pagina_anterior)

    filtros = filtros or {}
    uf = filtros.get("uf")
    if uf not in UFS_DISPONIVEIS:
        uf = UF_PADRAO
    referencia = filtros.get("referencia")
    if referencia not in ("ESC", "PROVA"):
        referencia = REF_PADRAO

    if pagina == "pagina2":
        conteudo = criar_pagina2(uf, referencia)
    elif pagina == "pagina3":
        conteudo = criar_pagina3(uf, referencia)
    else:
        pagina = "pagina1"
        conteudo = criar_pagina1(uf, referencia)
    return conteudo, pagina


if __name__ == "__main__":
    porta = int(os.environ.get("PORT", "8050"))
    host_padrao = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    host = os.environ.get("DASH_HOST", host_padrao)
    LOG.info("DASHBOARD ENEM | iniciando servidor | http://%s:%s", host, porta)
    registrar_marco("10 | imediatamente antes de iniciar servidor Dash")
    app.run(host=host, port=porta, debug=False)
