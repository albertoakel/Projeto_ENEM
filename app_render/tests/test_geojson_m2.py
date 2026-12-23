from __future__ import annotations

import json
import os
import sys
import types
from pathlib import Path

os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import geopandas as gpd
import pandas as pd
import plotly.graph_objects as go
from shapely.geometry import Polygon, mapping

# Ambiente de validação sem Dash instalado: a figura Plotly é testada sem
# construir componentes HTML. Na aplicação real, usa o Dash já instalado.
if "dash" not in sys.modules:
    dash_stub = types.ModuleType("dash")
    class _Component:
        def __init__(self, *args, **kwargs):
            self.args, self.kwargs = args, kwargs
    dash_stub.html = types.SimpleNamespace(**{
        name: _Component for name in ("Div", "P", "Strong", "Span", "Small", "H1", "H2")
    })
    dash_stub.dcc = types.SimpleNamespace(**{
        name: _Component for name in ("Graph", "RadioItems", "Dropdown", "Loading", "Store")
    })
    sys.modules["dash"] = dash_stub

# Stub only the shared display helpers: tests exercise Plotly figures and do
# not need the HTML components of the production layout.
components_stub = types.ModuleType("pages.pagina3_componentes")
components_stub.COR_SEM_DADOS = "#D9DDE3"
components_stub.COR_TEXTO = "#333333"
components_stub.figura_vazia = lambda mensagem, altura=360: go.Figure()
components_stub.fmt_int = lambda valor: str(valor)
components_stub.fmt_num = lambda valor: str(valor)
components_stub.graph = lambda *args, **kwargs: None
components_stub.nota = lambda *args, **kwargs: None
components_stub.secao = lambda *args, **kwargs: None
sys.modules.setdefault("pages.pagina3_componentes", components_stub)

from dash_utils.geojson_utils import simplificar_geometrias_municipais
from pages.pagina3_modulo2 import (
    _CACHE_GEOMETRIA_M2,
    _obter_cache_geometria_m2,
    criar_figura_mapa,
)


def _feature(codigo: str, polygon: Polygon) -> dict:
    return {
        "type": "Feature",
        "id": codigo,
        "properties": {"codigo_municipio": codigo},
        "geometry": mapping(polygon),
    }


def _geojson_teste() -> dict:
    # Polígonos com vértices intermediários redundantes para testar a
    # simplificação; três municípios, sendo um sem dados.
    p1 = Polygon([
        (-50.0, -2.0), (-49.9, -2.0002), (-49.8, -2.0),
        (-49.8, -1.9), (-49.9, -1.8998), (-50.0, -1.9), (-50.0, -2.0),
    ])
    p2 = Polygon([
        (-49.8, -2.0), (-49.7, -2.0002), (-49.6, -2.0),
        (-49.6, -1.9), (-49.7, -1.8998), (-49.8, -1.9), (-49.8, -2.0),
    ])
    p3 = Polygon([
        (-49.6, -2.0), (-49.5, -2.0002), (-49.4, -2.0),
        (-49.4, -1.9), (-49.5, -1.8998), (-49.6, -1.9), (-49.6, -2.0),
    ])
    return {
        "type": "FeatureCollection",
        "bbox": [-50.0, -2.0, -49.4, -1.9],
        "features": [
            _feature("1500107", p1),
            _feature("1500131", p2),
            _feature("1500206", p3),
        ],
    }


def test_simplificacao_reduz_vertices_preservando_geometria():
    # Borda levemente ondulada, cuja variação fica abaixo da tolerância.
    coords = [(-50.0, -2.0)]
    for i in range(1, 21):
        x = -50.0 + i * 0.005
        y = -1.9 + (0.00015 if i % 2 else -0.00015)
        coords.append((x, y))
    coords.extend([(-49.9, -2.0), (-50.0, -2.0)])
    gdf = gpd.GeoDataFrame(
        {"CD_MUN": ["1500107"]},
        geometry=[Polygon(coords)],
        crs="EPSG:4326",
    )
    original_bounds = tuple(float(v) for v in gdf.total_bounds)
    original_vertices = sum(len(poly.exterior.coords) for poly in gdf.geometry)

    resultado, antes, depois = simplificar_geometrias_municipais(gdf, 0.002)

    vertices_resultado = sum(len(poly.exterior.coords) for poly in resultado.geometry)
    assert resultado.geometry.iloc[0].is_valid
    assert vertices_resultado < original_vertices
    assert antes is None or antes > 0
    assert depois is None or depois < antes
    simplified_bounds = tuple(float(v) for v in resultado.total_bounds)
    assert simplified_bounds[0] >= original_bounds[0] - 1e-12
    assert simplified_bounds[2] <= original_bounds[2] + 1e-12


def test_cache_geojson_reutiliza_indice_e_bounds():
    geojson = _geojson_teste()
    _CACHE_GEOMETRIA_M2.clear()
    primeira = _obter_cache_geometria_m2(geojson)
    segunda = _obter_cache_geometria_m2(geojson)
    assert primeira[0] is segunda[0]
    assert primeira[1] is segunda[1]
    assert primeira[2] == (-50.0, -2.0, -49.4, -1.9)
    assert primeira[3] == segunda[3]
    assert primeira[4] == segunda[4]


def test_mapa_particiona_geometrias_sem_duplicar_e_preserva_hover():
    geojson = _geojson_teste()
    base = pd.DataFrame(
        {
            "CO_MUNICIPIO_TERRITORIO": [1500107, 1500131],
            "NO_MUNICIPIO_TERRITORIO": ["Município A", "Município B"],
            "media_historica": [550.0, 610.0],
            "n_participantes_hist": [1200, 1400],
            "n_validos": [1100, 1300],
        }
    )
    figura = criar_figura_mapa(
        {"geojson": geojson},
        2023,
        "MT",
        "historica",
        preparado=(base, {"historica": "2009–2023"}),
    )

    assert len(figura.data) == 2
    sem_dados = figura.data[0]
    com_dados = figura.data[1]
    codigos_sem = {
        f["properties"]["codigo_municipio"] for f in sem_dados.geojson["features"]
    }
    codigos_com = {
        f["properties"]["codigo_municipio"] for f in com_dados.geojson["features"]
    }
    assert codigos_sem == {"1500206"}
    assert codigos_com == {"1500107", "1500131"}
    assert codigos_sem.isdisjoint(codigos_com)
    assert codigos_sem | codigos_com == {"1500107", "1500131", "1500206"}
    assert sem_dados.hoverinfo == "skip"
    assert com_dados.hovertemplate is not None
    assert figura.layout.geo.fitbounds is False
    assert list(figura.layout.geo.lonaxis.range) == list(_obter_cache_geometria_m2(geojson)[3])

    # O trace colorido mantém hover e customdata. O GeoJSON não é duplicado
    # entre os dois traces: a união das feições aparece exatamente uma vez.
    payload_otimizado = len(figura.to_json().encode("utf-8"))
    codigos_total = [
        f["properties"]["codigo_municipio"]
        for trace in figura.data
        for f in trace.geojson["features"]
    ]
    assert len(codigos_total) == len(set(codigos_total)) == 3
    assert payload_otimizado > 0

    # Compara especificamente os bytes do GeoJSON, sem misturar estilos,
    # customdata ou layout Plotly. No baseline anterior, a coleção completa
    # era enviada duas vezes, uma por trace.
    payload_geojson_otimizado = sum(
        len(json.dumps(trace.geojson, separators=(",", ":")).encode("utf-8"))
        for trace in figura.data
    )
    payload_geojson_legacy = 2 * len(
        json.dumps(geojson, separators=(",", ":")).encode("utf-8")
    )
    assert payload_geojson_otimizado < payload_geojson_legacy


if __name__ == "__main__":
    test_simplificacao_reduz_vertices_preservando_geometria()
    test_cache_geojson_reutiliza_indice_e_bounds()
    test_mapa_particiona_geometrias_sem_duplicar_e_preserva_hover()
    print("GeoJSON M2 tests: OK")
