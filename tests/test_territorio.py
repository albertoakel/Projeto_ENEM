import sys
from pathlib import Path
from types import ModuleType

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1] / "app_render"
sys.path.insert(0, str(ROOT))

# Isola os testes das funções de cálculo dos caminhos de dados locais.
config = ModuleType("dash_utils.config")
config.CONSUMO_DIR = Path("/tmp/enem-consumo-teste")
config.DATA_DIR = Path("/tmp/enem-data-teste")
sys.modules.setdefault("dash_utils.config", config)

# O módulo territorial reutiliza funções de leitura do Módulo 1. Aqui elas são
# isoladas porque estes testes cobrem apenas agregações e indicadores puros.
participacao = ModuleType("dash_utils.participacao")
participacao.CONSUMO_DIR = config.CONSUMO_DIR
participacao.DATA_DIR = config.DATA_DIR
participacao._carregar_codigos_municipais_uf = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("leitura real não esperada no teste"))
participacao._ler_parquet_seletivo = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("leitura real não esperada no teste"))
participacao._manifesto_otimizado_valido = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("leitura real não esperada no teste"))
participacao.filtrar_municipios_da_uf = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("leitura real não esperada no teste"))
participacao.selecionar_referencia_territorial = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("leitura real não esperada no teste"))
sys.modules.setdefault("dash_utils.participacao", participacao)

from dash_utils.territorio import (  # noqa: E402
    agregar_participacao_municipal,
    calcular_resumo_territorial,
    preparar_mapa_municipal,
)


def _base():
    return pd.DataFrame([
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": "1500107", "n_participantes": 100},
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": "1500206", "n_participantes": 300},
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": "1500305", "n_participantes": 600},
        {"ano": 2024, "CO_MUNICIPIO_TERRITORIO": "1500107", "n_participantes": 80},
        {"ano": 2024, "CO_MUNICIPIO_TERRITORIO": "1500206", "n_participantes": 120},
    ])


def test_agrega_por_ano_e_codigo_municipal():
    dados = pd.concat([
        _base(),
        pd.DataFrame([{
            "ano": 2025,
            "CO_MUNICIPIO_TERRITORIO": 1500107.0,
            "n_participantes": 50,
        }]),
    ], ignore_index=True)

    resultado = agregar_participacao_municipal(dados)

    linha = resultado.loc[
        resultado["ano"].eq(2025) & resultado["codigo_municipio"].eq("1500107")
    ].iloc[0]
    assert linha["participantes"] == 150
    assert list(resultado.columns) == ["ano", "codigo_municipio", "participantes"]


def test_prepara_mapa_calcula_participacao_percentual_e_preserva_sem_dado():
    base = agregar_participacao_municipal(_base())
    malha = pd.DataFrame([
        {"codigo_municipio": "1500107", "NM_MUN": "Município A"},
        {"codigo_municipio": "1500206", "NM_MUN": "Município B"},
        {"codigo_municipio": "1500305", "NM_MUN": "Município C"},
        {"codigo_municipio": "1500404", "NM_MUN": "Município D"},
    ])

    mapa = preparar_mapa_municipal(base, malha, 2025)

    assert len(mapa) == 4
    assert round(mapa["participacao_percentual"].sum(), 6) == 100.0
    sem_registro = mapa.loc[mapa["codigo_municipio"].eq("1500404")].iloc[0]
    assert pd.isna(sem_registro["participantes"])
    assert pd.isna(sem_registro["participacao_percentual"])


def test_resumo_territorial_calcula_cobertura_top1_e_top10():
    base = agregar_participacao_municipal(_base())
    malha = pd.DataFrame([
        {"codigo_municipio": "1500107", "NM_MUN": "Município A"},
        {"codigo_municipio": "1500206", "NM_MUN": "Município B"},
        {"codigo_municipio": "1500305", "NM_MUN": "Município C"},
        {"codigo_municipio": "1500404", "NM_MUN": "Município D"},
    ])
    mapa = preparar_mapa_municipal(base, malha, 2025)

    resumo = calcular_resumo_territorial(mapa)

    assert resumo["total_municipios_malha"] == 4
    assert resumo["municipios_com_registro"] == 3
    assert resumo["cobertura_percentual"] == 75.0
    assert resumo["total_participantes"] == 1000
    assert resumo["municipio_maior_participacao"] == "Município C"
    assert resumo["percentual_maior_municipio"] == 60.0
    assert resumo["percentual_top10"] == 100.0


def test_ano_sem_observacao_nao_fabrica_participantes():
    base = agregar_participacao_municipal(_base())
    malha = pd.DataFrame([
        {"codigo_municipio": "1500107", "NM_MUN": "Município A"},
        {"codigo_municipio": "1500206", "NM_MUN": "Município B"},
    ])

    mapa = preparar_mapa_municipal(base, malha, 2022)
    resumo = calcular_resumo_territorial(mapa)

    assert mapa["participantes"].isna().all()
    assert resumo["municipios_com_registro"] == 0
    assert resumo["percentual_top10"] is None


def test_colunas_obrigatorias_sao_validadas():
    with pytest.raises(ValueError, match="Colunas necessárias"):
        agregar_participacao_municipal(pd.DataFrame({"ano": [2025]}))
