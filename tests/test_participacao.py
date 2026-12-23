import sys
from pathlib import Path
from types import ModuleType

import pandas as pd

ROOT = Path(__file__).resolve().parents[1] / "app_render"
sys.path.insert(0, str(ROOT))

# A fixture mínima evita depender do caminho real do projeto nos testes puros.
config = ModuleType("dash_utils.config")
config.CONSUMO_DIR = Path("/tmp/enem-consumo-teste")
config.DATA_DIR = Path("/tmp/enem-data-teste")
sys.modules.setdefault("dash_utils.config", config)

from dash_utils.participacao import (  # noqa: E402
    calcular_serie_participacao,
    calcular_indicadores_participacao,
    selecionar_referencia_territorial,
    filtrar_municipios_da_uf,
)


def test_esc_normaliza_residencia_e_nao_inclui_prova():
    dados = pd.DataFrame([
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": "1500107", "TIPO_REFERENCIA_TERRITORIAL": "ESC", "n_participantes": 100},
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": "1500107", "TIPO_REFERENCIA_TERRITORIAL": "RESIDENCIA", "n_participantes": 20},
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": "1500107", "TIPO_REFERENCIA_TERRITORIAL": "PROVA", "n_participantes": 120},
    ])

    filtrados, diagnostico = selecionar_referencia_territorial(dados, "ESC")

    assert filtrados["n_participantes"].sum() == 120
    assert set(filtrados["TIPO_REFERENCIA_TERRITORIAL"]) == {"ESC"}
    assert diagnostico == {
        "registros_entrada": 3,
        "registros_referencia": 2,
        "registros_outra_referencia": 1,
    }


def test_prova_localiza_participante_na_cidade_do_exame_na_uf():
    # A escola fica no DF; a aplicação ocorreu em município do Pará.
    dados = pd.DataFrame([
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": "5300108", "TIPO_REFERENCIA_TERRITORIAL": "ESC", "n_participantes": 1},
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": "1500107", "TIPO_REFERENCIA_TERRITORIAL": "PROVA", "n_participantes": 1},
    ])

    esc, _ = selecionar_referencia_territorial(dados, "ESC")
    prova, _ = selecionar_referencia_territorial(dados, "PROVA")

    esc_pa, diag_esc = filtrar_municipios_da_uf(esc, {"1500107"})
    prova_pa, diag_prova = filtrar_municipios_da_uf(prova, {"1500107"})

    assert esc_pa.empty
    assert diag_esc["registros_fora_uf"] == 1
    assert prova_pa["n_participantes"].sum() == 1
    assert diag_prova["registros_fora_uf"] == 0


def test_codigo_municipal_float_e_normalizado():
    dados = pd.DataFrame([
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": 1500107.0, "n_participantes": 100},
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": 5300108.0, "n_participantes": 50},
    ])

    filtrados, diagnostico = filtrar_municipios_da_uf(dados, {"1500107"})

    assert filtrados["CO_MUNICIPIO_TERRITORIO"].tolist() == ["1500107"]
    assert filtrados["n_participantes"].sum() == 100
    assert diagnostico["registros_fora_uf"] == 1
    assert diagnostico["participantes_fora_uf"] == 50


def test_lacuna_temporal_nao_gera_variacao_anual():
    dados = pd.DataFrame([
        {"ano": 2020, "CO_MUNICIPIO_TERRITORIO": "1500107", "n_participantes": 100},
        {"ano": 2022, "CO_MUNICIPIO_TERRITORIO": "1500107", "n_participantes": 150},
        {"ano": 2023, "CO_MUNICIPIO_TERRITORIO": "1500107", "n_participantes": 180},
    ])

    serie = calcular_serie_participacao(dados)

    assert pd.isna(serie.loc[1, "variacao_absoluta"])
    assert pd.isna(serie.loc[1, "variacao_percentual"])
    assert serie.loc[2, "variacao_absoluta"] == 30
    assert round(float(serie.loc[2, "variacao_percentual"]), 1) == 20.0


def test_quatro_indicadores_de_participacao():
    dados = pd.DataFrame([
        {"ano": 2023, "CO_MUNICIPIO_TERRITORIO": "1500107", "n_participantes": 100},
        {"ano": 2023, "CO_MUNICIPIO_TERRITORIO": "1500206", "n_participantes": 200},
        {"ano": 2024, "CO_MUNICIPIO_TERRITORIO": "1500107", "n_participantes": 150},
        {"ano": 2024, "CO_MUNICIPIO_TERRITORIO": "1500206", "n_participantes": 250},
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": "1500107", "n_participantes": 180},
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": "1500206", "n_participantes": 270},
    ])

    serie = calcular_serie_participacao(dados)
    indicadores = calcular_indicadores_participacao(serie)

    assert indicadores["total_participacoes"] == 1150
    assert indicadores["participantes_ultimo_ano"] == 450
    assert round(indicadores["variacao_percentual_ultimo_ano"], 1) == 12.5
    assert indicadores["municipios_cobertura"] == 2
    assert indicadores["ano_cobertura"] == 2025


def test_q1_valores_de_referencia_sao_reproduziveis():
    # Valores publicados no estudo Q1 para a referência ESC no Pará.
    # Este teste valida os cálculos; a leitura dos Parquets é conferida no ambiente local.
    dados = pd.DataFrame([
        {"ano": 2023, "CO_MUNICIPIO_TERRITORIO": "1500107", "n_participantes": 34880},
        {"ano": 2024, "CO_MUNICIPIO_TERRITORIO": "1500107", "n_participantes": 71175},
        {"ano": 2025, "CO_MUNICIPIO_TERRITORIO": "1500107", "n_participantes": 76264},
    ])

    serie = calcular_serie_participacao(dados)

    assert int(serie.loc[serie["ano"].eq(2024), "participantes"].iloc[0]) == 71175
    assert int(serie.loc[serie["ano"].eq(2025), "participantes"].iloc[0]) == 76264
    assert round(float(serie.loc[serie["ano"].eq(2024), "variacao_percentual"].iloc[0]), 1) == 104.1
    assert round(float(serie.loc[serie["ano"].eq(2025), "variacao_percentual"].iloc[0]), 1) == 7.1
