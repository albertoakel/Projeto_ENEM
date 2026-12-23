"""Utilitários leves de geometria GeoJSON para o Dashboard ENEM."""
from __future__ import annotations


def simplificar_geometrias_municipais(gdf, tolerancia: float):
    """Simplifica geometrias em EPSG:4326 e retorna contagem de vértices.

    A operação deve ser executada antes de serializar o GeoDataFrame para
    GeoJSON, evitando materializar primeiro um JSON completo e depois uma
    segunda cópia simplificada. A tolerância é expressa nas unidades do CRS.
    """
    vertices_antes = vertices_depois = None
    try:
        from shapely import get_num_coordinates
        vertices_antes = int(get_num_coordinates(gdf.geometry.array).sum())
    except (ImportError, AttributeError, TypeError, ValueError):
        pass

    if tolerancia > 0:
        gdf["geometry"] = gdf.geometry.simplify(
            tolerancia, preserve_topology=True
        )

    try:
        from shapely import get_num_coordinates
        vertices_depois = int(get_num_coordinates(gdf.geometry.array).sum())
    except (ImportError, AttributeError, TypeError, ValueError):
        pass
    return gdf, vertices_antes, vertices_depois
