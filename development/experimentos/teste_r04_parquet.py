#!/usr/bin/env python3
# update: 21/12/2026 - 21:07 (UTC-3)
"""Benchmark isolado da agregação R04 com os Parquets reais do projeto.

Compara a implementação antiga (groupby.transform) com a alternativa
(groupby.agg), executando cada uma em um processo separado para ESC e PROVA.
O projeto não é modificado.

Execute na raiz de app_render:
    ARROW_DEFAULT_MEMORY_POOL=system python teste_r04_parquet.py

Dependências: as mesmas do Dashboard ENEM (pandas, numpy, pyarrow, psutil).
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")
os.environ.setdefault("ENEM_PERF", "0")
APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import numpy as np
import pandas as pd
import psutil


def combinar_transform(
    dados: pd.DataFrame,
    chaves: list[str],
    coluna_n: str,
    coluna_media: str,
    coluna_std: str,
) -> pd.DataFrame:
    """Implementação de referência: reproduz transform() por registro."""
    colunas = list(dict.fromkeys([*chaves, coluna_n, coluna_media, coluna_std]))
    d = dados.loc[:, colunas].copy(deep=False)
    n = pd.to_numeric(d[coluna_n], errors="coerce").to_numpy(
        dtype="float64", na_value=np.nan
    )
    medias = pd.to_numeric(d[coluna_media], errors="coerce").to_numpy(
        dtype="float64", na_value=np.nan
    )
    desvios = pd.to_numeric(d[coluna_std], errors="coerce").to_numpy(
        dtype="float64", na_value=np.nan
    )

    base_valida = np.isfinite(n) & (n > 0) & np.isfinite(medias)
    dp_valido = base_valida & (
        (n <= 1) | (np.isfinite(desvios) & (desvios >= 0))
    )
    n_seguro = np.where(base_valida, n, 0.0)
    nm_seguro = np.where(base_valida, n * medias, 0.0)
    dp_seguro = np.where(np.isfinite(desvios) & (desvios >= 0), desvios, 0.0)

    d["_base_valida"] = base_valida
    d["_dp_valido"] = dp_valido
    d["_n_seguro"] = n_seguro
    d["_nm_seguro"] = nm_seguro
    d["_ss_intra"] = np.where(
        dp_valido & (n > 1), (n - 1.0) * dp_seguro**2, 0.0
    )

    agrupado = d.groupby(chaves, sort=False, observed=True)
    d["_n_total"] = agrupado["_n_seguro"].transform("sum")
    soma_nm = agrupado["_nm_seguro"].transform("sum")
    d["_media_total"] = np.divide(
        soma_nm,
        d["_n_total"],
        out=np.full(len(d), np.nan, dtype="float64"),
        where=d["_n_total"].to_numpy(dtype="float64") > 0,
    )
    d["_ss_entre"] = np.where(
        base_valida,
        n_seguro * (medias - d["_media_total"].to_numpy(dtype="float64")) ** 2,
        0.0,
    )

    resumo = d.groupby(chaves, as_index=False, sort=False, observed=True).agg(
        n_validos=("_n_seguro", "sum"),
        soma_nm=("_nm_seguro", "sum"),
        ss_intra=("_ss_intra", "sum"),
        ss_entre=("_ss_entre", "sum"),
        base_valida=("_base_valida", "all"),
        dp_valido=("_dp_valido", "all"),
    )
    total = resumo["n_validos"].to_numpy(dtype="float64")
    media_total = np.divide(
        resumo["soma_nm"].to_numpy(dtype="float64"),
        total,
        out=np.full(len(resumo), np.nan, dtype="float64"),
        where=total > 0,
    )
    denominador = total - 1.0
    variancia = np.divide(
        (resumo["ss_intra"] + resumo["ss_entre"]).to_numpy(dtype="float64"),
        denominador,
        out=np.full(len(resumo), np.nan, dtype="float64"),
        where=denominador > 0,
    )
    resumo["media"] = np.where(
        resumo["base_valida"].to_numpy(dtype=bool), media_total, np.nan
    )
    resumo["std"] = np.where(
        resumo["base_valida"].to_numpy(dtype=bool)
        & resumo["dp_valido"].to_numpy(dtype=bool)
        & (denominador > 0),
        np.sqrt(np.maximum(variancia, 0.0)),
        np.nan,
    )
    return resumo[chaves + ["n_validos", "media", "std"]]


def combinar_agg(
    dados: pd.DataFrame,
    chaves: list[str],
    coluna_n: str,
    coluna_media: str,
    coluna_std: str,
) -> pd.DataFrame:
    """Alternativa: soma estatísticas suficientes sem transform por linha.

    O centro 500 corresponde à escala das notas da R04 (anos a partir de
    2009, normalizados para 0–1000) e reduz cancelamento numérico.
    """
    centro = 500.0
    d = dados.loc[:, chaves].copy(deep=False)
    n = pd.to_numeric(dados[coluna_n], errors="coerce").to_numpy(
        dtype="float64", na_value=np.nan
    )
    medias = pd.to_numeric(dados[coluna_media], errors="coerce").to_numpy(
        dtype="float64", na_value=np.nan
    )
    desvios = pd.to_numeric(dados[coluna_std], errors="coerce").to_numpy(
        dtype="float64", na_value=np.nan
    )

    base_valida = np.isfinite(n) & (n > 0) & np.isfinite(medias)
    dp_valido = base_valida & (
        (n <= 1) | (np.isfinite(desvios) & (desvios >= 0))
    )
    n_seguro = np.where(base_valida, n, 0.0)

    deslocamento = np.zeros(len(dados), dtype="float64")
    deslocamento[base_valida] = medias[base_valida] - centro
    soma_nm_centrada = n_seguro * deslocamento
    soma_m2_centrada = n_seguro * np.square(deslocamento)

    ss_intra = np.zeros(len(dados), dtype="float64")
    possui_dp_interno = dp_valido & (n > 1)
    ss_intra[possui_dp_interno] = (
        (n[possui_dp_interno] - 1.0)
        * np.square(desvios[possui_dp_interno])
    )

    d["_n_seguro"] = n_seguro
    d["_nm_centrado"] = soma_nm_centrada
    d["_m2_centrado"] = soma_m2_centrada
    d["_ss_intra"] = ss_intra
    d["_base_valida"] = base_valida
    d["_dp_valido"] = dp_valido

    resumo = d.groupby(
        chaves, as_index=False, sort=False, observed=True
    ).agg(
        n_validos=("_n_seguro", "sum"),
        soma_nm=("_nm_centrado", "sum"),
        soma_m2=("_m2_centrado", "sum"),
        ss_intra=("_ss_intra", "sum"),
        base_valida=("_base_valida", "all"),
        dp_valido=("_dp_valido", "all"),
    )

    del d, n, medias, desvios, base_valida, dp_valido, n_seguro
    del deslocamento, soma_nm_centrada, soma_m2_centrada
    del ss_intra, possui_dp_interno

    total = resumo["n_validos"].to_numpy(dtype="float64")
    soma_nm = resumo["soma_nm"].to_numpy(dtype="float64")
    soma_m2 = resumo["soma_m2"].to_numpy(dtype="float64")
    ss_intra_total = resumo["ss_intra"].to_numpy(dtype="float64")
    denominador = total - 1.0

    media_total = np.divide(
        soma_nm,
        total,
        out=np.full(len(resumo), np.nan, dtype="float64"),
        where=total > 0,
    ) + centro
    ss_entre = soma_m2 - np.divide(
        np.square(soma_nm),
        total,
        out=np.zeros(len(resumo), dtype="float64"),
        where=total > 0,
    )
    ss_entre = np.maximum(ss_entre, 0.0)
    variancia = np.divide(
        ss_intra_total + ss_entre,
        denominador,
        out=np.full(len(resumo), np.nan, dtype="float64"),
        where=denominador > 0,
    )

    base_ok = resumo["base_valida"].to_numpy(dtype=bool)
    dp_ok = resumo["dp_valido"].to_numpy(dtype=bool) & (denominador > 0)
    resumo["media"] = np.where(base_ok, media_total, np.nan)
    resumo["std"] = np.where(
        base_ok & dp_ok,
        np.sqrt(np.maximum(variancia, 0.0)),
        np.nan,
    )
    return resumo[chaves + ["n_validos", "media", "std"]]


def medir(func, grupo: pd.DataFrame, referencia: str) -> tuple[pd.DataFrame, dict]:
    processo = psutil.Process(os.getpid())
    gc.collect()
    antes_info = processo.memory_full_info()
    rss_base, uss_base = antes_info.rss, antes_info.uss
    pico = {"rss": rss_base, "uss": uss_base}
    parar = threading.Event()
    amostras = {"n": 0}

    def amostrar() -> None:
        while not parar.wait(0.005):
            try:
                info = processo.memory_full_info()
                pico["rss"] = max(pico["rss"], info.rss)
                pico["uss"] = max(pico["uss"], info.uss)
                amostras["n"] += 1
            except psutil.Error:
                pass

    thread = threading.Thread(target=amostrar, daemon=True)
    thread.start()
    inicio = time.perf_counter()
    try:
        import pages.pagina3_dados as p3
        original = p3._combinar_estratos_vetorizado
        p3._combinar_estratos_vetorizado = func
        try:
            resultado = p3._calcular_dp_municipal_por_faixa(grupo, referencia)
        finally:
            p3._combinar_estratos_vetorizado = original
    finally:
        parar.set()
        thread.join()
    duracao = time.perf_counter() - inicio
    depois = processo.memory_full_info()
    pico["rss"] = max(pico["rss"], depois.rss)
    pico["uss"] = max(pico["uss"], depois.uss)
    metricas = {
        "tempo_s": round(duracao, 4),
        "rss_base_mb": round(rss_base / 1024**2, 2),
        "rss_pico_delta_mb": round((pico["rss"] - rss_base) / 1024**2, 2),
        "uss_pico_delta_mb": round((pico["uss"] - uss_base) / 1024**2, 2),
        "amostras": amostras["n"],
        "linhas_entrada": len(grupo),
        "linhas_saida": len(resultado),
    }
    return resultado, metricas


def worker(uf: str, referencia: str, metodo: str, saida: str) -> dict:
    # Replica a configuração de caminhos feita no app.py antes de importar P3.
    from dash_utils import config as pipeline_config

    ufs = (uf.strip().upper(),)
    candidatas = (APP_DIR / "data", APP_DIR.parent / "data")
    data_dir = next(
        (
            caminho.resolve()
            for caminho in candidatas
            if any(
                (caminho / "consumo" / f"uf={item}" / "painel_municipal.parquet").is_file()
                for item in ufs
            )
        ),
        None,
    )
    if data_dir is None:
        raise FileNotFoundError(
            "Não localizei os Parquets em app_render/data ou no diretório data do projeto pai."
        )
    pipeline_config.PROJECT_ROOT = APP_DIR
    pipeline_config.DATA_DIR = data_dir
    pipeline_config.CONSUMO_DIR = data_dir / "consumo"

    import pages.pagina3_dados as p3

    grupo = p3._ler_base_relacao_p3(
        uf,
        referencia,
        "grupo",
        p3.COLUNAS_GRUPO_R04,
        filtros=p3.FILTROS_GRUPO_R04,
    )
    gc.collect()
    func = combinar_transform if metodo == "transform" else combinar_agg
    resultado, metricas = medir(func, grupo, referencia)
    resultado.to_pickle(saida)
    dados = {
        "uf": uf,
        "referencia": referencia,
        "metodo": metodo,
        **metricas,
    }
    print(json.dumps(dados, ensure_ascii=False))
    return dados


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uf", default="PA")
    parser.add_argument("--worker", nargs=3, metavar=("REF", "METODO", "SAIDA"))
    args = parser.parse_args()

    if args.worker:
        referencia, metodo, saida = args.worker
        if referencia not in {"ESC", "PROVA"} or metodo not in {"transform", "agg"}:
            parser.error("REF deve ser ESC/PROVA e METODO deve ser transform/agg.")
        worker(args.uf.strip().upper(), referencia, metodo, saida)
        return

    script = str(Path(__file__).resolve())
    registros: dict[tuple[str, str], dict] = {}
    with tempfile.TemporaryDirectory(prefix="teste_r04_") as diretorio:
        for referencia in ("ESC", "PROVA"):
            for metodo in ("transform", "agg"):
                saida = str(Path(diretorio) / f"{referencia}_{metodo}.pkl")
                comando = [
                    sys.executable,
                    script,
                    "--uf", args.uf,
                    "--worker", referencia, metodo, saida,
                ]
                ambiente = os.environ.copy()
                ambiente["ARROW_DEFAULT_MEMORY_POOL"] = "system"
                ambiente["ENEM_PERF"] = "0"
                proc = subprocess.run(
                    comando,
                    cwd=Path.cwd(),
                    env=ambiente,
                    capture_output=True,
                    text=True,
                )
                if proc.returncode:
                    raise RuntimeError(
                        f"Falha no teste {referencia}/{metodo}:\n"
                        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
                    )
                linha_json = next(
                    (linha for linha in reversed(proc.stdout.splitlines()) if linha.startswith("{")),
                    None,
                )
                if linha_json is None:
                    raise RuntimeError(
                        f"Sem resultado JSON para {referencia}/{metodo}.\n{proc.stdout}\n{proc.stderr}"
                    )
                registro = json.loads(linha_json)
                registros[(referencia, metodo)] = registro
                print(
                    f"{referencia:5s} | {metodo:9s} | "
                    f"RSS pico +{registro['rss_pico_delta_mb']:7.2f} MB | "
                    f"USS pico +{registro['uss_pico_delta_mb']:7.2f} MB | "
                    f"{registro['tempo_s']:6.3f} s | "
                    f"linhas {registro['linhas_entrada']:,} → {registro['linhas_saida']:,}"
                )

            antigo = pd.read_pickle(Path(diretorio) / f"{referencia}_transform.pkl")
            novo = pd.read_pickle(Path(diretorio) / f"{referencia}_agg.pkl")
            chaves = [c for c in ("ano", "CO_MUNICIPIO_TERRITORIO", "disciplina") if c in antigo.columns]
            antigo = antigo.sort_values(chaves).reset_index(drop=True)
            novo = novo.sort_values(chaves).reset_index(drop=True)
            try:
                pd.testing.assert_frame_equal(
                    antigo,
                    novo,
                    check_dtype=False,
                    check_exact=False,
                    rtol=1e-10,
                    atol=1e-8,
                )
                equivalente = True
                detalhe = "equivalência numérica aprovada"
            except AssertionError as exc:
                equivalente = False
                detalhe = str(exc).splitlines()[0]
            print(f"{referencia:5s} | equivalência: {equivalente} ({detalhe})")
            if not equivalente:
                raise SystemExit(2)

            base = registros[(referencia, "transform")]["rss_pico_delta_mb"]
            alternativa = registros[(referencia, "agg")]["rss_pico_delta_mb"]
            ganho = base - alternativa
            percentual = (ganho / base * 100.0) if base else 0.0
            print(
                f"{referencia:5s} | ganho de pico RSS com agg: "
                f"{ganho:.2f} MB ({percentual:.1f}%)"
            )

    print("\nTeste concluído. Nenhum arquivo do projeto foi alterado.")


if __name__ == "__main__":
    main()
