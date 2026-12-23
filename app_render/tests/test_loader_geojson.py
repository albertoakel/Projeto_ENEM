from __future__ import annotations

import importlib
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")
os.environ["ENEM_GEOJSON_TOLERANCIA_GRAUS"] = "0.002"

import geopandas as gpd
from shapely.geometry import Polygon
from shapely import get_num_coordinates


def _instalar_stubs_pyarrow_se_necessario():
    try:
        import pyarrow  # noqa: F401
        import pyarrow.parquet  # noqa: F401
        return
    except ImportError:
        pa = types.ModuleType("pyarrow")
        pa.__path__ = []
        pa.default_memory_pool = lambda: types.SimpleNamespace(backend_name="system")
        pq = types.ModuleType("pyarrow.parquet")
        sys.modules["pyarrow"] = pa
        sys.modules["pyarrow.parquet"] = pq


def test_loader_simplifica_e_preserva_bbox_e_chaves():
    _instalar_stubs_pyarrow_se_necessario()

    with tempfile.TemporaryDirectory(prefix="enem_geojson_test_") as temp_dir:
        data_dir = Path(temp_dir)
        shape_dir = data_dir / "shapefiles" / "PA_Municipios_2025"
        shape_dir.mkdir(parents=True)
        (shape_dir / "PA_Municipios_2025.shp").touch()

        config = types.ModuleType("dash_utils.config")
        config.DATA_DIR = data_dir
        config.CONSUMO_DIR = data_dir / "consumo"
        sys.modules["dash_utils.config"] = config

        # Shapefile sintético com muitos vértices de pequena amplitude.
        exterior = [(-50.0, -2.0)]
        for i in range(1, 31):
            x = -50.0 + i * 0.003
            y = -1.9 + (0.00015 if i % 2 else -0.00015)
            exterior.append((x, y))
        exterior.extend([(-49.91, -2.0), (-50.0, -2.0)])
        polygon = Polygon(exterior)
        gdf = gpd.GeoDataFrame(
            {"CD_MUN": ["1500107"]},
            geometry=[polygon],
            crs="EPSG:4326",
        )
        vertices_original = int(get_num_coordinates(gdf.geometry.array).sum())
        bounds_original = [float(v) for v in gdf.total_bounds]

        pyogrio = types.ModuleType("pyogrio")
        pyogrio.read_dataframe = lambda *args, **kwargs: gdf.copy()
        sys.modules["pyogrio"] = pyogrio

        sys.modules.pop("dash_utils.features_names", None)
        features_names = importlib.import_module("dash_utils.features_names")
        features_names._carregar_geojson_municipal_cache.cache_clear()
        geojson = features_names._carregar_geojson_municipal_cache("PA")

        feature = geojson["features"][0]
        assert geojson["bbox"] == bounds_original
        assert feature["id"] == "1500107"
        assert feature["properties"] == {"codigo_municipio": "1500107"}
        assert "CD_MUN" not in feature["properties"]

        from shapely.geometry import shape
        geometria_simplificada = shape(feature["geometry"])
        vertices_simplificados = int(get_num_coordinates([geometria_simplificada]).sum())
        assert geometria_simplificada.is_valid
        assert vertices_simplificados < vertices_original


if __name__ == "__main__":
    test_loader_simplifica_e_preserva_bbox_e_chaves()
    print("GeoJSON loader tests: OK")
