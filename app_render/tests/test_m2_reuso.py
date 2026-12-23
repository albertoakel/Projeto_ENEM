"""Teste sintético do reuso de indicadores do Módulo 2 sem exigir Dash instalado."""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

ROOT = Path(__file__).resolve().parents[1]


class DummyComponent:
    def __init__(self, *children, **props):
        self.children = children
        self.props = props


def _install_dash_stubs():
    dash = types.ModuleType("dash")
    dash.dcc = types.SimpleNamespace(RadioItems=DummyComponent)
    dash.html = types.SimpleNamespace(Div=DummyComponent, Span=DummyComponent)
    sys.modules["dash"] = dash

    pages = types.ModuleType("pages")
    pages.__path__ = []
    sys.modules["pages"] = pages

    componentes = types.ModuleType("pages.pagina3_componentes")
    componentes.COR_SEM_DADOS = "#eeeeee"
    componentes.COR_TEXTO = "#222222"
    componentes.figura_vazia = lambda mensagem, altura: go.Figure()
    componentes.fmt_int = lambda valor: f"{int(valor):,}" if pd.notna(valor) else "0"
    componentes.fmt_num = lambda valor: f"{float(valor):.1f}"
    componentes.graph = lambda *args, **kwargs: DummyComponent(*args, **kwargs)
    componentes.nota = lambda *args, **kwargs: DummyComponent(*args, **kwargs)
    componentes.secao = lambda *args, **kwargs: DummyComponent(*args, **kwargs)
    sys.modules["pages.pagina3_componentes"] = componentes


def _load_module():
    _install_dash_stubs()
    nome = "pages.pagina3_modulo2"
    spec = importlib.util.spec_from_file_location(
        nome, ROOT / "pages" / "pagina3_modulo2.py"
    )
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def _dados_sinteticos():
    linhas = []
    municipios = [1100015, 1100023, 1100031, 1100049, 1100056]
    for i, codigo in enumerate(municipios):
        for j, ano in enumerate(range(2009, 2015)):
            linhas.append({
                "CO_MUNICIPIO_TERRITORIO": codigo,
                "NO_MUNICIPIO_TERRITORIO": f"Municipio {i + 1}",
                "ano": ano,
                "disciplina": "CH",
                "elegivel_analise_principal": True,
                "media_ponderada": 500.0 + i * 4 + j * (i + 1),
                "n_validos": 100 + i * 10,
                "n_participantes": 130 + i * 10,
            })
    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"codigo_municipio": str(codigo).zfill(7)},
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
            }
            for codigo in municipios
        ],
    }
    return {"desempenho": pd.DataFrame(linhas), "geojson": geojson}


def test_preparacao_unica_e_cache():
    m2 = _load_module()
    dados = _dados_sinteticos()
    m2.limpar_cache_indicadores_municipais()

    chamadas = {"n": 0}
    original = m2._calcular_indicadores_municipais

    def contar(dados_arg, disciplina):
        chamadas["n"] += 1
        return original(dados_arg, disciplina)

    m2._calcular_indicadores_municipais = contar
    preparado = m2.preparar_indicadores_municipais(dados, "CH")

    # Mapa, ranking e subtítulo consomem a mesma preparação.
    mapa = m2.criar_figura_mapa(dados, 2023, "CH", "historica", preparado=preparado)
    ranking = m2.criar_tabela_ranking(dados, 2023, "CH", "historica", preparado=preparado)
    rotulo = m2.rotulo_periodo_ranking(dados, "CH", "historica", preparado=preparado)
    # Chamadas sem parâmetro explícito também acertam o cache.
    mapa_sem_preparado = m2.criar_figura_mapa(dados, 2023, "CH", "ultimos4")
    novamente = m2.preparar_indicadores_municipais(dados, "CH")

    assert chamadas["n"] == 1, f"esperava 1 cálculo, obtive {chamadas['n']}"
    assert novamente[0] is preparado[0]
    assert len(mapa.data) == 2
    assert len(mapa_sem_preparado.data) == 2
    assert isinstance(ranking, DummyComponent)
    assert rotulo.endswith("2009–2014")

    base = preparado[0]
    linha = base.loc[base["CO_MUNICIPIO_TERRITORIO"].eq(1100015)].iloc[0]
    assert abs(float(linha["media_inicial"]) - 501.5) < 1e-9
    assert abs(float(linha["media_final"]) - 503.5) < 1e-9
    assert abs(float(linha["variacao_pontos"]) - 2.0) < 1e-9


def test_layout_inicial_prepara_apenas_uma_vez():
    m2 = _load_module()
    dados = _dados_sinteticos()
    m2.limpar_cache_indicadores_municipais()
    chamadas = {"n": 0}
    original = m2._calcular_indicadores_municipais

    def contar(dados_arg, disciplina):
        chamadas["n"] += 1
        return original(dados_arg, disciplina)

    m2._calcular_indicadores_municipais = contar
    layout = m2.criar_layout_modulo2(dados, 2023, "CH")
    assert isinstance(layout, DummyComponent)
    assert chamadas["n"] == 1


def test_cache_invalida_ao_substituir_dataframe():
    m2 = _load_module()
    m2.limpar_cache_indicadores_municipais()
    dados_1 = _dados_sinteticos()
    base_1, _ = m2.preparar_indicadores_municipais(dados_1, "CH")

    dados_2 = {**dados_1, "desempenho": dados_1["desempenho"].copy()}
    base_2, _ = m2.preparar_indicadores_municipais(dados_2, "CH")
    assert base_1 is not base_2


if __name__ == "__main__":
    test_preparacao_unica_e_cache()
    test_layout_inicial_prepara_apenas_uma_vez()
    test_cache_invalida_ao_substituir_dataframe()
    print("M2 reuse synthetic tests: OK")
