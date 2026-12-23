# update: 22/12/2026 - 15:47 (UTC-3)
"""Leitura otimizada de Parquet para o Dashboard ENEM.

Implementação de produção baseada nos testes de otimização de memória
realizados para a UF PA:
- Memory Pool configurado pelo processo de inicialização (system);
- use_threads=False;
- read_dictionary=True para colunas textuais selecionadas;
- Parquets separados por referência e Row Groups de 100 mil linhas;
- downcasting numérico aprovado na tolerância do diagnóstico.

Para UFs sem variante separada, utiliza os Parquets convencionais e mantém
os filtros de referência do loader original.
"""

import json
import logging
import os
import time
import unicodedata
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")
from threading import RLock

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .config import CONSUMO_DIR, DATA_DIR
from .geografia import (
    carregar_atributos_municipais,
    carregar_geojson_municipal as _carregar_geojson_preparado,
)

_LOG = logging.getLogger("enem.dados.otimizado")

# Configuração selecionada no Diagnóstico 08.
USE_THREADS = False
READ_DICTIONARY = True
APPLY_DOWNCAST = os.environ.get("ENEM_APPLY_DOWNCAST", "1") == "1"
LAYOUT_OTIMIZADO = "otimizado"
NOME_MANIFESTO_OTIMIZACAO = "manifest.json"

POOL_BACKEND_SOLICITADO = os.environ.get("ARROW_DEFAULT_MEMORY_POOL", "system")
POOL_BACKEND_REAL = pa.default_memory_pool().backend_name
POOL_BACKEND_CONFIRMADO = POOL_BACKEND_SOLICITADO == POOL_BACKEND_REAL

if not POOL_BACKEND_CONFIRMADO:
    _LOG.warning(
        "Memory Pool divergente: solicitado=%s | real=%s. "
        "Confira ARROW_DEFAULT_MEMORY_POOL antes de iniciar o processo.",
        POOL_BACKEND_SOLICITADO,
        POOL_BACKEND_REAL,
    )
else:
    _LOG.info("Memory Pool Arrow confirmado: %s", POOL_BACKEND_REAL)

# Mesma lista de candidatas utilizada no Notebook 08. A seleção efetiva é
# conferida contra o schema de cada arquivo, para ignorar colunas não textuais.
CANDIDATAS_DICIONARIO = {
    "painel": ["TIPO_REFERENCIA_TERRITORIAL"],
    "faixa": ["TIPO_REFERENCIA_TERRITORIAL"],
    "grupo": ["TIPO_REFERENCIA_TERRITORIAL", "tipo_grupo", "grupo", "disciplina"],
    "dsp": ["TIPO_REFERENCIA_TERRITORIAL", "sexo", "faixa_etaria", "disciplina"],
}

COLUNAS = {
    "painel": [
        "ano", "CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL",
        "n_participantes", "n_presentes", "n_ausentes", "n_masculino", "n_feminino",
        "n_faixa_etaria_informada", "n_escola_federal",
        "n_escola_estadual", "n_escola_municipal", "n_escola_privada",
        "n_escola_nao_informada", "media_redacao", "n_validos_redacao",
        "media_objetiva", "n_validos_objetiva", "media_cn", "n_validos_cn",
        "media_ch", "n_validos_ch", "media_lc", "n_validos_lc",
        "media_mt", "n_validos_mt",
    ],
    "faixa": [
        "ano", "CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL",
        "TP_FAIXA_ETARIA", "n_participantes",
    ],
    "grupo": [
        "ano", "CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL",
        "tipo_grupo", "grupo", "disciplina", "media", "n_validos",
        "mediana", "std", "q1", "q3",
    ],
    "dsp": [
        "ano", "CO_MUNICIPIO_TERRITORIO", "TIPO_REFERENCIA_TERRITORIAL",
        "sexo", "faixa_etaria", "disciplina", "n_participantes",
        "n_validos", "media", "std",
    ],
}

NOMES_ARQUIVOS = {
    "painel": "painel_municipal.parquet",
    "faixa": "faixa_etaria_municipal.parquet",
    "grupo": "desempenho_grupos_municipal.parquet",
    "dsp": "desempenho_sexo_faixa_etaria_municipal.parquet",
}


@contextmanager
def _tempo(nome):
    """Envia as etapas internas do loader ao monitor compartilhado de memória."""
    from dash_utils.perf import etapa as medir_etapa

    with medir_etapa(f"P3 loader | {nome}"):
        yield


def normalizar_nome(nome):
    if not isinstance(nome, str):
        return nome
    return (
        unicodedata.normalize("NFKD", nome)
        .encode("ascii", "ignore")
        .decode("ascii")
        .upper()
        .strip()
    )


def _criar_mapa_nomes(df_shape):
    base = df_shape[["CD_MUN", "NM_MUN"]]
    codigos = base["CD_MUN"].astype(str)
    nomes = base["NM_MUN"].map(normalizar_nome)
    mapa = pd.DataFrame({"CD_MUN": codigos, "NM_MUN": nomes})
    return (
        mapa.drop_duplicates(subset=["CD_MUN"])
        .set_index("CD_MUN")["NM_MUN"]
        .to_dict()
    )


def _aplicar_mapa_nomes(df, mapa_nomes):
    df["NO_MUNICIPIO_TERRITORIO"] = (
        df["CO_MUNICIPIO_TERRITORIO"].astype(str).map(mapa_nomes)
    )
    return df


def update_nomes(df, df_shape):
    # Mantém a função pública sem alterar o DataFrame recebido.
    return _aplicar_mapa_nomes(df.copy(), _criar_mapa_nomes(df_shape))


@lru_cache(maxsize=128)
def _colunas_dictionary(caminho_str, base):
    caminho = Path(caminho_str)
    schema = pq.read_schema(caminho)
    saida = []
    for coluna in CANDIDATAS_DICIONARIO[base]:
        if coluna not in schema.names:
            continue
        tipo = str(schema.field(coluna).type)
        if tipo in ("string", "large_string", "binary", "large_binary"):
            saida.append(coluna)
    return tuple(saida)


def _parquets_otimizados_disponiveis(uf, referencia):
    """Confirma que o conjunto completo de oito Parquets foi preparado."""
    if referencia not in ("ESC", "PROVA"):
        return False

    diretorio_uf = Path(CONSUMO_DIR) / f"uf={uf}"
    diretorio_layout = diretorio_uf / LAYOUT_OTIMIZADO
    esperados = [
        diretorio_layout / f"{base}_{ref}.parquet"
        for base in NOMES_ARQUIVOS
        for ref in ("ESC", "PROVA")
    ]
    manifesto = diretorio_layout / NOME_MANIFESTO_OTIMIZACAO
    existentes = [
        caminho for caminho in esperados
        if caminho.is_file() and caminho.stat().st_size > 0
    ]

    if not existentes and not manifesto.exists():
        _LOG.info(
            "VARIANTES OTIMIZADAS AUSENTES | UF=%s | esperado=%s | usando originais",
            uf, diretorio_layout,
        )
        return False

    ausentes = [
        caminho for caminho in esperados
        if not caminho.is_file() or caminho.stat().st_size == 0
    ]
    if ausentes or not manifesto.is_file():
        detalhes = [str(caminho) for caminho in ausentes]
        if not manifesto.is_file():
            detalhes.append(str(manifesto))
        raise FileNotFoundError(
            "O conjunto otimizado da UF está incompleto. Execute "
            f"`python preparar_consumo_dashboard.py --uf {uf} --force` para recriá-lo. "
            "Itens ausentes: " + "; ".join(detalhes)
        )

    try:
        dados_manifesto = json.loads(manifesto.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FileNotFoundError(
            f"Manifesto de preparação inválido: {manifesto}. "
            f"Recrie os arquivos com --force. Detalhe: {exc}"
        ) from exc

    validacao = dados_manifesto.get("validacao_geral", {})
    configuracao = dados_manifesto.get("configuracao", {})

    # A projeção precisa corresponder às colunas que o runtime atual exige.
    # Manifestos anteriores sem os novos campos de presença são tratados como
    # obsoletos e provocam fallback seguro para os Parquets originais.
    colunas_manifesto = dados_manifesto.get("colunas_projetadas")
    if colunas_manifesto != COLUNAS:
        _LOG.warning(
            "VARIANTES OTIMIZADAS DESATUALIZADAS | UF=%s | projeção do manifesto "
            "difere da projeção atual; usando originais até executar o preparador com --force",
            uf,
        )
        return False

    # Compatibilidade com manifestos da versão anterior do preparador.
    # A versão anterior registrava o identificador do formato em "formato",
    # enquanto a versão atual registra o diretório em "layout".
    configuracao_base_valida = (
        configuracao.get("row_group_size") == 100000
        and configuracao.get("compression") == "snappy"
        and configuracao.get("use_dictionary") is True
        and configuracao.get("use_threads") is False
        and configuracao.get("downcast_na_gravacao") is False
        and configuracao.get("referencias") == ["ESC", "PROVA"]
    )
    layout_atual = (
        configuracao.get("layout") == LAYOUT_OTIMIZADO
        and configuracao_base_valida
    )
    formato_anterior = (
        configuracao.get("formato") == "ESC_PROVA_RG100000"
        and configuracao_base_valida
    )

    manifesto_ok = (
        dados_manifesto.get("uf") == uf
        and (layout_atual or formato_anterior)
        and validacao.get("todos_validos", False)
        and validacao.get("quantidade_arquivos") == 8
    )
    if not manifesto_ok:
        raise FileNotFoundError(
            f"Manifesto não corresponde a um conjunto validado da UF {uf}: {manifesto}. "
            "Recrie os arquivos com --force."
        )

    _LOG.info(
        "VARIANTES OTIMIZADAS CONFIRMADAS | UF=%s | diretório=%s | arquivos=8",
        uf, diretorio_layout,
    )
    return True


def _caminho_entrada(uf, referencia, base, usar_otimizado=False):
    """Retorna (caminho, layout, aplicar_filtro) para uma tabela."""
    diretorio_uf = Path(CONSUMO_DIR) / f"uf={uf}"

    if usar_otimizado:
        caminho = diretorio_uf / LAYOUT_OTIMIZADO / f"{base}_{referencia}.parquet"
        return caminho, LAYOUT_OTIMIZADO, False

    caminho = diretorio_uf / NOMES_ARQUIVOS[base]
    if not caminho.is_file():
        raise FileNotFoundError(f"Parquet original ausente: {caminho}")
    return caminho, "original", referencia in ("ESC", "PROVA")


def _preparar_tabela(
    df,
    mapa_nomes,
    referencia=None,
    *,
    filtro_referencia_aplicado: bool = False,
):
    """Harmoniza a referência e os nomes sem repetir um filtro já aplicado.

    Para Parquets originais, ``_ler_parquet`` já aplica o filtro territorial
    no PyArrow. Para variantes otimizadas, a referência é filtrada aqui.
    """
    df["TIPO_REFERENCIA_TERRITORIAL"] = (
        df["TIPO_REFERENCIA_TERRITORIAL"].replace("RESIDENCIA", "ESC")
    )
    if referencia in ("ESC", "PROVA") and not filtro_referencia_aplicado:
        df = df.loc[df["TIPO_REFERENCIA_TERRITORIAL"].eq(referencia)]
    _aplicar_mapa_nomes(df, mapa_nomes)
    return df.dropna(subset=["NO_MUNICIPIO_TERRITORIO"]).reset_index(drop=True)


def _aplicar_downcast(df):
    """Aplica exatamente a regra aprovada no Diagnóstico 08."""
    for coluna in df.columns:
        serie = df[coluna]
        dtype_original = str(serie.dtype)
        if pd.api.types.is_integer_dtype(serie.dtype) and dtype_original in ("int64", "uint64"):
            df[coluna] = pd.to_numeric(serie, downcast="integer")
        elif pd.api.types.is_float_dtype(serie.dtype) and dtype_original == "float64":
            df[coluna] = serie.astype("float32")
    return df


# def _ler_parquet(caminho, base, referencia, aplicar_filtro):
#     valores_referencia = None
#     filtros = None
#     if aplicar_filtro and referencia == "ESC":
#         valores_referencia = ["ESC", "RESIDENCIA"]
#     elif aplicar_filtro and referencia == "PROVA":
#         valores_referencia = ["PROVA"]
#
#     if valores_referencia is not None:
#         filtros = [("TIPO_REFERENCIA_TERRITORIAL", "in", valores_referencia)]
#
#     kwargs = {
#         "engine": "pyarrow",
#         "columns": COLUNAS[base],
#         "use_threads": USE_THREADS,
#         "filters": filtros,
#     }
#     if READ_DICTIONARY:
#         selecionadas = _colunas_dictionary(str(caminho), base)
#         if selecionadas:
#             kwargs["read_dictionary"] = list(selecionadas)
#
#     return pd.read_parquet(caminho, **kwargs)

def _ler_parquet(
    caminho,
    base,
    referencia,
    aplicar_filtro,
    codigos_municipais=None,
    colunas=None,
    filtros_extra=None,
):
    filtros = []

    if aplicar_filtro and referencia == "ESC":
        filtros.append(
            ("TIPO_REFERENCIA_TERRITORIAL", "in", ["ESC", "RESIDENCIA"])
        )
    elif aplicar_filtro and referencia == "PROVA":
        filtros.append(
            ("TIPO_REFERENCIA_TERRITORIAL", "in", ["PROVA"])
        )

    if codigos_municipais is not None:
        codigos = list(codigos_municipais)

        if not codigos:
            raise ValueError(
                "A lista de códigos municipais está vazia."
            )

        filtros.append(
            ("CO_MUNICIPIO_TERRITORIO", "in", codigos)
        )

    for filtro in filtros_extra or ():
        if len(filtro) != 3:
            raise ValueError(f"Filtro adicional inválido para {base!r}: {filtro!r}")
        coluna, operador, valor = filtro
        if coluna not in COLUNAS[base]:
            raise ValueError(
                f"Coluna de filtro {coluna!r} não pertence à base {base!r}."
            )
        filtros.append((coluna, operador, valor))

    colunas_leitura = list(COLUNAS[base] if colunas is None else dict.fromkeys(colunas))
    colunas_invalidas = sorted(set(colunas_leitura) - set(COLUNAS[base]))
    if not colunas_leitura or colunas_invalidas:
        raise ValueError(
            f"Projeção inválida para a base {base!r}: "
            f"{colunas_invalidas or 'nenhuma coluna selecionada'}"
        )

    kwargs = {
        "engine": "pyarrow",
        "columns": colunas_leitura,
        "use_threads": USE_THREADS,
        "filters": filtros or None,
    }

    if READ_DICTIONARY:
        selecionadas = tuple(
            coluna
            for coluna in _colunas_dictionary(str(caminho), base)
            if coluna in colunas_leitura
        )
        if selecionadas:
            kwargs["read_dictionary"] = list(selecionadas)

    return pd.read_parquet(caminho, **kwargs)


_CACHE_GEO_LOCK = RLock()
_UF_CACHE_NOMES_ATUAL: str | None = None
_UF_CACHE_GEOJSON_ATUAL: str | None = None


@lru_cache(maxsize=1)
def _carregar_mapa_nomes_uf(uf: str) -> dict[str, str]:
    """Carrega o mapa código/nome dos atributos pré-processados da UF."""
    with _tempo(f"atributos municipais {uf} (JSON preparado)"):
        registros = carregar_atributos_municipais(uf)
        atributos = pd.DataFrame.from_records(
            registros, columns=["CD_MUN", "NM_MUN"]
        )
    return _criar_mapa_nomes(atributos)


def _obter_mapa_nomes_uf(uf: str) -> dict[str, str]:
    """Substitui o mapa de atributos anterior antes de carregar outra UF."""
    global _UF_CACHE_NOMES_ATUAL
    with _CACHE_GEO_LOCK:
        if _UF_CACHE_NOMES_ATUAL != uf:
            _carregar_mapa_nomes_uf.cache_clear()
            _UF_CACHE_NOMES_ATUAL = uf
        return _carregar_mapa_nomes_uf(uf)


@lru_cache(maxsize=1)
def _carregar_geojson_municipal_cache(uf: str) -> dict:
    """Carrega GeoJSON P3 previamente reprojetado e simplificado."""
    with _tempo(f"GeoJSON municipal {uf} (JSON preparado)"):
        geojson = _carregar_geojson_preparado(uf, perfil="p3")
    _LOG.info(
        "GEOJSON MUNICIPAL | UF=%s | feições=%s | origem=artefato pré-processado | bbox=%s",
        uf, len(geojson.get("features", [])), geojson.get("bbox"),
    )
    return geojson


def carregar_geojson_municipal(UF: str) -> dict:
    """Retorna GeoJSON com invalidação da UF anterior antes da nova leitura."""
    global _UF_CACHE_GEOJSON_ATUAL
    uf = str(UF).strip().upper()
    if len(uf) != 2 or not uf.isalpha():
        raise ValueError(f"UF inválida: {UF!r}")
    with _CACHE_GEO_LOCK:
        if _UF_CACHE_GEOJSON_ATUAL != uf:
            _carregar_geojson_municipal_cache.cache_clear()
            _UF_CACHE_GEOJSON_ATUAL = uf
        return _carregar_geojson_municipal_cache(uf)


def read_selected_tables(
    UF,
    P=None,
    *,
    bases=("painel", "faixa", "grupo", "dsp"),
    mapear_municipios: bool = True,
    filtrar_uf: bool | None = None,
    colunas_por_base: dict[str, list[str] | tuple[str, ...]] | None = None,
    filtros_por_base: dict[str, list[tuple] | tuple[tuple, ...]] | None = None,
):
    """Lê somente as bases solicitadas, sem carregar tabelas ou geometrias extras.

    ``mapear_municipios=False`` evita acrescentar nomes municipais aos registros.
    ``filtrar_uf`` controla separadamente o recorte pelos códigos da UF; quando
    omitido, preserva o comportamento anterior (igual a ``mapear_municipios``).
    ``colunas_por_base`` permite projetar colunas diferentes por operação sem
    alterar a projeção padrão das demais páginas.
    """
    uf = str(UF).strip().upper()
    if len(uf) != 2 or not uf.isalpha():
        raise ValueError(f"UF inválida: {UF!r}")
    referencia = P.strip().upper() if isinstance(P, str) else None
    if referencia not in ("ESC", "PROVA"):
        referencia = None

    bases_solicitadas = tuple(dict.fromkeys(str(base).strip().lower() for base in bases))
    invalidas = sorted(set(bases_solicitadas) - set(NOMES_ARQUIVOS))
    if not bases_solicitadas or invalidas:
        raise ValueError(f"Bases solicitadas inválidas: {invalidas or bases_solicitadas}")

    if colunas_por_base is not None:
        bases_projecao_invalidas = sorted(set(colunas_por_base) - set(bases_solicitadas))
        if bases_projecao_invalidas:
            raise ValueError(
                "Foram informadas projeções para bases não solicitadas: "
                f"{bases_projecao_invalidas}"
            )

    if filtros_por_base is not None:
        bases_filtros_invalidas = sorted(set(filtros_por_base) - set(bases_solicitadas))
        if bases_filtros_invalidas:
            raise ValueError(
                "Foram informados filtros para bases não solicitadas: "
                f"{bases_filtros_invalidas}"
            )

    if filtrar_uf is None:
        filtrar_uf = mapear_municipios

    mapa_nomes = _obter_mapa_nomes_uf(uf) if (mapear_municipios or filtrar_uf) else None
    usar_otimizado = _parquets_otimizados_disponiveis(uf, referencia)
    resultado = {}
    with _tempo(
        "leitura seletiva " + "+".join(bases_solicitadas),
    ):
        for base in bases_solicitadas:
            caminho, layout, aplicar_filtro = _caminho_entrada(
                uf, referencia, base, usar_otimizado=usar_otimizado
            )
            with _tempo(f"parquet seletivo {base} ({layout})"):

                codigos_municipais = tuple(mapa_nomes.keys()) if filtrar_uf else None
                colunas = (
                    colunas_por_base.get(base)
                    if colunas_por_base is not None and base in colunas_por_base
                    else None
                )
                filtros_extra = (
                    filtros_por_base.get(base, ())
                    if filtros_por_base is not None
                    else ()
                )
                if mapear_municipios and colunas is not None:
                    obrigatorias_mapeamento = {
                        "CO_MUNICIPIO_TERRITORIO",
                        "TIPO_REFERENCIA_TERRITORIAL",
                    }
                    faltantes = obrigatorias_mapeamento - set(colunas)
                    if faltantes:
                        raise ValueError(
                            f"A projeção de {base!r} precisa incluir as colunas "
                            f"{sorted(faltantes)} para harmonizar municípios."
                        )
                df = _ler_parquet(
                    caminho,
                    base,
                    referencia,
                    aplicar_filtro,
                    codigos_municipais=codigos_municipais,
                    colunas=colunas,
                    filtros_extra=filtros_extra,
                )

                #df = _ler_parquet(caminho, base, referencia, aplicar_filtro)
            if mapear_municipios:
                with _tempo(f"harmonizar municípios {base}"):
                    df = _preparar_tabela(
                        df,
                        mapa_nomes,
                        referencia,
                        filtro_referencia_aplicado=aplicar_filtro,
                    )
            else:
                coluna_ref = "TIPO_REFERENCIA_TERRITORIAL"
                if coluna_ref in df.columns:
                    df[coluna_ref] = df[coluna_ref].replace("RESIDENCIA", "ESC")
                    # O filtro já foi aplicado pelo PyArrow no Parquet original.
                    # Nas variantes por referência, a leitura não filtra e esta
                    # etapa continua responsável pelo recorte.
                    if referencia in ("ESC", "PROVA") and not aplicar_filtro:
                        df = df.loc[df[coluna_ref].eq(referencia)]
                df = df.reset_index(drop=True)
            if APPLY_DOWNCAST:
                with _tempo(f"downcast runtime {base}"):
                    df = _aplicar_downcast(df)
            resultado[base] = {"caminho": caminho, "data": df}
            _LOG.info(
                "LEITURA SELETIVA | UF=%s | ref=%s | base=%s | layout=%s | linhas=%s | colunas=%s",
                uf, referencia or "ESC+PROVA", base, layout, len(df), len(df.columns),
            )

    resultado["ref"] = referencia or "ESC & PROVA"
    return resultado


def limpar_cache_geografico() -> None:
    """Libera os caches limitados de atributos e GeoJSON municipais."""
    global _UF_CACHE_NOMES_ATUAL, _UF_CACHE_GEOJSON_ATUAL
    with _CACHE_GEO_LOCK:
        _carregar_mapa_nomes_uf.cache_clear()
        _carregar_geojson_municipal_cache.cache_clear()
        _UF_CACHE_NOMES_ATUAL = None
        _UF_CACHE_GEOJSON_ATUAL = None
    from .geografia import limpar_cache_geografia
    limpar_cache_geografia()

def read_allfiles2(UF, P=None, *, incluir_geometria: bool = False):
    """Lê as bases e usa atributos geográficos preparados por padrão.

    ``incluir_geometria=True`` preserva o caminho legado que devolve um
    GeoDataFrame completo. O dashboard usa o padrão sem geometria, pois a
    Página 2 consome somente ``grupo`` e ``dsp``.
    """
    uf = str(UF).strip().upper()
    referencia = P.strip().upper() if isinstance(P, str) else None
    if referencia not in ("ESC", "PROVA"):
        referencia = None

    arquivo_shape = (
        Path(DATA_DIR) / "shapefiles" / f"{uf}_Municipios_2025" /
        f"{uf}_Municipios_2025.shp"
    )
    if incluir_geometria and not arquivo_shape.is_file():
        raise FileNotFoundError(f"Shapefile ausente para UF={uf}: {arquivo_shape}")

    usar_otimizado = _parquets_otimizados_disponiveis(uf, referencia)
    caminhos = {}
    layouts = {}
    filtros = {}
    for base in ("painel", "faixa", "grupo", "dsp"):
        caminhos[base], layouts[base], filtros[base] = _caminho_entrada(
            uf, referencia, base, usar_otimizado=usar_otimizado
        )

    _LOG.info(
        "LEITURA OTIMIZADA | UF=%s | referência=%s | pool=%s | threads=%s "
        "| dictionary=%s | downcast=%s | layout=%s",
        uf, referencia or "ESC+PROVA", POOL_BACKEND_REAL,
        USE_THREADS, READ_DICTIONARY, APPLY_DOWNCAST,
        sorted(set(layouts.values())),
    )
    for base in ("painel", "faixa", "grupo", "dsp"):
        _LOG.info(
            "ARQUIVO DE ENTRADA | base=%s | layout=%s | caminho=%s | filtro=%s",
            base, layouts[base], caminhos[base], filtros[base],
        )

    tabelas = {}
    for base in ("painel", "faixa", "grupo", "dsp"):
        with _tempo(f"parquet {base} ({layouts[base]})"):
            tabelas[base] = _ler_parquet(
                caminhos[base], base, referencia, filtros[base]
            )

    if incluir_geometria:
        # Caminho legado opcional para consumidores que realmente precisem
        # de um GeoDataFrame. Não é utilizado pelo dashboard atual.
        import geopandas as gpd

        with _tempo(f"shapefile {uf} (caminho legado com geometria)"):
            shape = gpd.read_file(arquivo_shape)
        with _tempo("criar mapa de nomes municipais"):
            mapa_nomes = _criar_mapa_nomes(shape)
        caminho_shape_saida = arquivo_shape
    else:
        # Página 2 utiliza somente os atributos para harmonizar grupos/DSP;
        # não precisa abrir shapefile nem inicializar GeoPandas/Pyogrio.
        with _tempo(f"atributos municipais {uf} (JSON preparado)"):
            registros = carregar_atributos_municipais(uf)
            shape = pd.DataFrame.from_records(
                registros, columns=["CD_MUN", "NM_MUN"]
            )
        with _tempo("criar mapa de nomes municipais preparado"):
            mapa_nomes = _criar_mapa_nomes(shape)
        caminho_shape_saida = Path(DATA_DIR) / "geografia" / f"uf={uf}" / "municipios_atributos.json"

    for base in ("painel", "faixa", "grupo", "dsp"):
        with _tempo(f"preparar tabela {base}"):
            tabelas[base] = _preparar_tabela(
                tabelas[base],
                mapa_nomes,
                referencia,
                filtro_referencia_aplicado=filtros[base],
            )
            if APPLY_DOWNCAST:
                tabelas[base] = _aplicar_downcast(tabelas[base])

    _LOG.info(
        "LINHAS APÓS PROCESSAMENTO | painel=%s faixa=%s grupo=%s dsp=%s "
        "| municípios=%s",
        len(tabelas["painel"]), len(tabelas["faixa"]),
        len(tabelas["grupo"]), len(tabelas["dsp"]), len(shape),
    )

    ref_saida = referencia if referencia else "ESC & PROVA"
    return {
        "painel": {"caminho": caminhos["painel"], "data": tabelas["painel"]},
        "faixa": {"caminho": caminhos["faixa"], "data": tabelas["faixa"]},
        "grupo": {"caminho": caminhos["grupo"], "data": tabelas["grupo"]},
        "dsp": {"caminho": caminhos["dsp"], "data": tabelas["dsp"]},
        "shape": {"caminho": caminho_shape_saida, "data": shape},
        "ref": ref_saida,
    }


def codigo_como_texto(serie):
    return serie.astype("string").str.replace(r"\.0$", "", regex=True).str.strip()


def status_loader_otimizado():
    return {
        "memory_pool_solicitado": POOL_BACKEND_SOLICITADO,
        "memory_pool_real": POOL_BACKEND_REAL,
        "memory_pool_confirmado": POOL_BACKEND_CONFIRMADO,
        "use_threads": USE_THREADS,
        "read_dictionary": READ_DICTIONARY,
        "apply_downcast": APPLY_DOWNCAST,
        "layout": LAYOUT_OTIMIZADO,
        "diretorio_variantes": "data/consumo/uf=<UF>/" + LAYOUT_OTIMIZADO,
    }
