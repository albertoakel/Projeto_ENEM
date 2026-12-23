# update: 22/12/2026 - 15:47 (UTC-3)
"""Prepara atributos municipais e GeoJSON fora do runtime do Dashboard ENEM.

Exemplo, a partir de app_render/: 
    python preparar_geografia_dashboard.py --uf PA

Os artefatos são gravados em data/geografia/uf=<UF>/ e podem ser versionados
junto da cópia de dados usada pelo deploy. GeoPandas/Pyogrio são necessários
somente nesta etapa de preparação, não no carregamento normal do dashboard.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from datetime import datetime
from pathlib import Path

import geopandas as gpd

VERSAO_LAYOUT = 1
TOLERANCIA_PADRAO = 0.002


def normalizar_codigo(valor) -> str:
    if valor is None:
        return ""
    texto = str(valor).strip()
    if texto.endswith(".0"):
        texto = texto[:-2]
    return texto.zfill(7)


def escrever_json_atomico(caminho: Path, conteudo) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(caminho.suffix + ".tmp")
    temporario.write_text(
        json.dumps(conteudo, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    os.replace(temporario, caminho)


def gerar_geojson(gdf: gpd.GeoDataFrame, bounds: tuple[float, ...]) -> dict:
    geojson = json.loads(gdf[["codigo_municipio", "geometry"]].to_json())
    for feature in geojson.get("features", []):
        propriedades = feature.get("properties") or {}
        codigo = str(propriedades.get("codigo_municipio", "")).strip()
        feature["id"] = codigo
        feature["properties"] = {"codigo_municipio": codigo}
    geojson["bbox"] = [float(valor) for valor in bounds]
    return geojson


def preparar_uf(uf: str, data_dir: Path, tolerancia: float, *, force: bool) -> dict:
    codigo_uf = uf.strip().upper()
    if len(codigo_uf) != 2 or not codigo_uf.isalpha():
        raise ValueError(f"UF inválida: {uf!r}")
    if not math.isfinite(tolerancia) or tolerancia < 0:
        raise ValueError("A tolerância deve ser um número finito >= 0.")

    origem = (
        data_dir / "shapefiles" / f"{codigo_uf}_Municipios_2025" /
        f"{codigo_uf}_Municipios_2025.shp"
    )
    if not origem.is_file():
        raise FileNotFoundError(f"Shapefile municipal não encontrado: {origem}")

    destino = data_dir / "geografia" / f"uf={codigo_uf}"
    arquivos_saida = (
        destino / "municipios_atributos.json",
        destino / "municipios.geojson",
        destino / "municipios_p1.geojson",
        destino / "manifest.json",
    )
    if not force and any(caminho.exists() for caminho in arquivos_saida):
        raise FileExistsError(
            f"Já existem artefatos em {destino}. Use --force para substituir."
        )

    print(f"[{codigo_uf}] Lendo shapefile: {origem}")
    gdf = gpd.read_file(origem, engine="pyogrio", columns=["CD_MUN", "NM_MUN"])
    faltantes = {"CD_MUN", "NM_MUN", "geometry"} - set(gdf.columns)
    if faltantes:
        raise ValueError(f"Campos ausentes no shapefile: {sorted(faltantes)}")
    if gdf.crs is None:
        raise ValueError(
            f"O shapefile {origem.name} não possui CRS definido. "
            "Não é seguro aplicar a simplificação em graus sem conhecer o CRS."
        )

    if gdf.crs.to_epsg() != 4326:
        print(f"[{codigo_uf}] Reprojetando {gdf.crs} para EPSG:4326")
        gdf = gdf.to_crs(epsg=4326)

    gdf = gdf.copy()
    gdf["codigo_municipio"] = gdf["CD_MUN"].map(normalizar_codigo)
    invalidos = gdf["codigo_municipio"].eq("") | gdf["codigo_municipio"].str.fullmatch(r"0{7}")
    if invalidos.any():
        raise ValueError(f"Há {int(invalidos.sum())} códigos municipais inválidos.")
    if gdf["codigo_municipio"].duplicated().any():
        duplicados = gdf.loc[
            gdf["codigo_municipio"].duplicated(keep=False), "codigo_municipio"
        ].unique().tolist()
        raise ValueError(f"Códigos municipais duplicados: {duplicados[:10]}")
    if gdf.geometry.isna().any() or gdf.geometry.is_empty.any():
        raise ValueError("O shapefile contém geometria nula ou vazia.")

    bounds = tuple(float(valor) for valor in gdf.total_bounds)
    if len(bounds) != 4 or not all(math.isfinite(valor) for valor in bounds):
        raise ValueError("Não foi possível calcular os limites geográficos da UF.")

    nomes = gdf["NM_MUN"].astype("string").str.strip()
    com_nome = nomes.notna() & nomes.ne("")
    gdf_p1 = gdf.loc[com_nome, ["codigo_municipio", "NM_MUN", "geometry"]].copy()
    if gdf_p1.empty:
        raise ValueError("Nenhum município com nome válido foi encontrado.")

    print(f"[{codigo_uf}] Simplificando geometria (tolerância={tolerancia:.6f}°)")
    # Para P3, reutiliza exatamente o simplificador já usado pelo loader atual.
    # O preparador é executado offline, portanto a dependência geoespacial não
    # será carregada no processo do dashboard.
    from dash_utils.geojson_utils import simplificar_geometrias_municipais

    gdf_p3 = gdf[["CD_MUN", "geometry"]].copy()
    gdf_p3, vertices_antes, vertices_depois = simplificar_geometrias_municipais(
        gdf_p3, tolerancia
    )
    gdf_p3["codigo_municipio"] = gdf_p3["CD_MUN"].map(normalizar_codigo)
    gdf_geo = gdf_p3[["codigo_municipio", "geometry"]].copy()
    gdf_p1_geo = gdf_p1[["codigo_municipio", "geometry"]].copy()
    gdf_p1_geo["geometry"] = gdf_p1_geo.geometry.simplify(
        tolerancia, preserve_topology=True
    )

    atributos = [
        {"codigo_municipio": str(linha.codigo_municipio), "NM_MUN": str(linha.NM_MUN).strip()}
        for linha in gdf_p1[["codigo_municipio", "NM_MUN"]].itertuples(index=False)
    ]
    geojson_p3 = gerar_geojson(gdf_geo, bounds)
    geojson_p1 = gerar_geojson(gdf_p1_geo, bounds)

    destino.mkdir(parents=True, exist_ok=True)
    caminho_atributos, caminho_p3, caminho_p1, caminho_manifesto = arquivos_saida
    escrever_json_atomico(caminho_atributos, atributos)
    escrever_json_atomico(caminho_p3, geojson_p3)
    escrever_json_atomico(caminho_p1, geojson_p1)

    def resumo_arquivo(caminho: Path) -> dict:
        conteudo = caminho.read_bytes()
        return {
            "nome": caminho.name,
            "bytes": len(conteudo),
            "sha256": hashlib.sha256(conteudo).hexdigest(),
        }

    manifesto = {
        "schema_version": VERSAO_LAYOUT,
        "uf": codigo_uf,
        "crs": "EPSG:4326",
        "tolerancia_graus": tolerancia,
        "feature_count_p3": len(geojson_p3["features"]),
        "feature_count_p1": len(geojson_p1["features"]),
        "attribute_count": len(atributos),
        "vertices_antes_p3": vertices_antes,
        "vertices_depois_p3": vertices_depois,
        "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
        "arquivos": {
            "atributos": caminho_atributos.name,
            "geojson": caminho_p3.name,
            "geojson_p1": caminho_p1.name,
        },
        "integridade": {
            "atributos": resumo_arquivo(caminho_atributos),
            "geojson": resumo_arquivo(caminho_p3),
            "geojson_p1": resumo_arquivo(caminho_p1),
        },
    }
    escrever_json_atomico(caminho_manifesto, manifesto)

    print(
        f"[{codigo_uf}] Concluído: atributos={len(atributos)}, "
        f"feições_P1={len(geojson_p1['features'])}, "
        f"feições_P3={len(geojson_p3['features'])}, "
        f"vértices_P3={vertices_antes}->{vertices_depois}"
    )
    for caminho in arquivos_saida:
        print(f"  {caminho.relative_to(data_dir)} ({caminho.stat().st_size:,} bytes)")
    return manifesto


def main() -> None:
    app_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--uf", nargs="+", required=True,
        help="UFs a preparar, por exemplo: --uf PA ou --uf PA AM TO",
    )
    parser.add_argument(
        "--data-dir", type=Path, default=app_dir / "data",
        help="Diretório que contém shapefiles/ (padrão: ./data)",
    )
    parser.add_argument(
        "--tolerancia", type=float, default=TOLERANCIA_PADRAO,
        help=f"Tolerância de simplificação em graus (padrão: {TOLERANCIA_PADRAO})",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Substitui artefatos geográficos já existentes.",
    )
    args = parser.parse_args()
    data_dir = args.data_dir.expanduser().resolve()
    for uf in args.uf:
        preparar_uf(uf, data_dir, args.tolerancia, force=args.force)


if __name__ == "__main__":
    main()
