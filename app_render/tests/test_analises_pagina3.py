from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from dash_utils import analises_pagina3 as dashboard


ROOT = Path(__file__).resolve().parents[1]
ORIGINAL_EDA2 = ROOT.parent / "src" / "utils" / "eda2.py"


def _load_original_eda2():
    """Carrega o módulo original quando o repositório completo está disponível."""
    if not ORIGINAL_EDA2.is_file():
        return None
    spec = importlib.util.spec_from_file_location("eda2_original_revisao", ORIGINAL_EDA2)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    try:
        spec.loader.exec_module(module)
    except ModuleNotFoundError as exc:
        pytest.skip(f"Dependência do EDA2 original indisponível para comparação: {exc.name}")
    return module


def _fontes_sinteticas():
    municipios = [f"150000{i}" for i in range(1, 11)]
    nomes = [f"Município {i}" for i in range(1, 11)]
    painel_rows = []
    dsp_rows = []
    grupo_rows = []
    for idx, (codigo, nome) in enumerate(zip(municipios, nomes), start=1):
        for ano in (2009, 2025):
            n = 150 + idx * 10 + (ano - 2009)
            painel_rows.append({
                "ano": ano,
                "CO_MUNICIPIO_TERRITORIO": codigo,
                "NO_MUNICIPIO_TERRITORIO": nome,
                "TIPO_REFERENCIA_TERRITORIAL": "ESC",
                "n_participantes": n,
                "n_escola_federal": idx,
                "n_escola_estadual": 50 + idx,
                "n_escola_municipal": 25 + idx,
                "n_escola_privada": 20 + idx,
                "n_validos_redacao": n - 5,
                "media_redacao": 500 + idx + (ano - 2009) * 0.4,
                "std_redacao": 70 + idx / 10,
                "q1_redacao": 450 + idx,
                "q3_redacao": 550 + idx,
                "n_validos_ch": n - 3,
                "media_ch": 510 + idx + (ano - 2009) * 0.3,
                "std_ch": 65 + idx / 10,
                "q1_ch": 460 + idx,
                "q3_ch": 560 + idx,
                "n_validos_cn": n - 4,
                "media_cn": 520 + idx + (ano - 2009) * 0.2,
                "std_cn": 66 + idx / 10,
                "q1_cn": 470 + idx,
                "q3_cn": 570 + idx,
                "n_validos_lc": n - 2,
                "media_lc": 530 + idx + (ano - 2009) * 0.25,
                "std_lc": 67 + idx / 10,
                "q1_lc": 480 + idx,
                "q3_lc": 580 + idx,
                "n_validos_mt": n - 1,
                "media_mt": 540 + idx + (ano - 2009) * 0.35,
                "std_mt": 68 + idx / 10,
                "q1_mt": 490 + idx,
                "q3_mt": 590 + idx,
            })
            # Dois estratos por município/ano verificam a ponderação por n_validos.
            for estrato, peso in (("F", 0.45), ("M", 0.55)):
                dsp_rows.append({
                    "ano": ano,
                    "disciplina": "REDACAO",
                    "n_validos": int((n - 5) * peso),
                    "media": 480 + idx + (ano - 2009) * 0.5 + (0 if estrato == "F" else 8),
                    "CO_MUNICIPIO_TERRITORIO": codigo,
                    "NO_MUNICIPIO_TERRITORIO": nome,
                    "TIPO_REFERENCIA_TERRITORIAL": "ESC",
                })
            for dep, media in (("ESTADUAL", 500 + idx), ("PRIVADA", 540 + idx)):
                grupo_rows.append({
                    "ano": ano,
                    "tipo_grupo": "ESCOLA",
                    "grupo": dep,
                    "disciplina": "REDACAO",
                    "n_validos": n // 2,
                    "media": media + (ano - 2009) * 0.4,
                    "CO_MUNICIPIO_TERRITORIO": codigo,
                    "NO_MUNICIPIO_TERRITORIO": nome,
                    "TIPO_REFERENCIA_TERRITORIAL": "ESC",
                })
    return (
        pd.DataFrame(painel_rows),
        pd.DataFrame(dsp_rows),
        pd.DataFrame(grupo_rows),
    )


def test_normalizacao_faixa_preserva_rotulos_e_codigos():
    valores = pd.Series(["1", "3", "11", "20", "NAO_INFORMADO", "17–20"])
    resultado = dashboard._normalizar_faixa_etaria_eixo6(valores)
    assert resultado.tolist() == ["<17", "17–20", "26–40", ">40", "NAO_INFORMADO", "17–20"]


def test_funcoes_migradas_equivalem_ao_eda2_original_quando_disponivel():
    original = _load_original_eda2()
    if original is None:
        # O ZIP de patch pode ser testado isoladamente; a comparação direta
        # ocorre quando o arquivo src/utils/eda2.py existe no checkout do usuário.
        return

    painel, dsp, grupo = _fontes_sinteticas()
    dsp_original = dsp.copy(deep=True)
    painel_original = painel.copy(deep=True)

    for nome, args, kwargs in [
        ("preparar_desempenho_territorial_dsp", (dsp, "ESC", 100, 2002, painel), {}),
    ]:
        esperado = getattr(original, nome)(*args, **kwargs)
        obtido = getattr(dashboard, nome)(*args, **kwargs)
        assert_frame_equal(obtido, esperado, check_dtype=True, check_exact=False, rtol=1e-12, atol=1e-12)

    desempenho = dashboard.preparar_desempenho_territorial_dsp(
        dsp, referencia="ESC", n_minimo_participantes=100,
        anos_inicio_comparavel=2002, painel=painel,
    )
    for nome, args, kwargs in [
        ("calcular_indicadores_desigualdade_territorial", (desempenho,), {"usar_elegiveis": True}),
        ("calcular_relacao_participacao_desempenho", (desempenho,), {}),
        ("preparar_painel_eixo7", (painel, "ESC"), {}),
    ]:
        esperado = getattr(original, nome)(*args, **kwargs)
        obtido = getattr(dashboard, nome)(*args, **kwargs)
        assert_frame_equal(obtido, esperado, check_dtype=True, check_exact=False, rtol=1e-12, atol=1e-12)

    desempenho_e7_original = original.preparar_painel_eixo7(painel, "ESC")
    desempenho_e7_novo = dashboard.preparar_painel_eixo7(painel, "ESC")
    for nome, args, kwargs in [
        ("analisar_r01_crescimento_participacao_desempenho", (painel, desempenho_e7_original), {"ano_inicial": 2009, "ano_final": 2025, "referencia": "ESC"}),
        ("analisar_r02_rede_publica_desempenho", (painel, desempenho_e7_original), {"referencia": "ESC"}),
        ("analisar_r05_gap_redes_desigualdade", (painel, grupo, desempenho_e7_original), {"referencia": "ESC"}),
    ]:
        esperado = getattr(original, nome)(*args, **kwargs)
        args_novos = list(args)
        if nome != "analisar_r05_gap_redes_desigualdade":
            args_novos[1] = desempenho_e7_novo
        else:
            args_novos[2] = desempenho_e7_novo
        obtido = getattr(dashboard, nome)(*args_novos, **kwargs)
        assert len(obtido) == len(esperado)
        for df_novo, df_original in zip(obtido, esperado):
            assert_frame_equal(df_novo, df_original, check_dtype=True, check_exact=False, rtol=1e-12, atol=1e-12)

    # Funções migradas não devem modificar as fontes originais recebidas.
    assert_frame_equal(dsp, dsp_original)
    assert_frame_equal(painel, painel_original)
