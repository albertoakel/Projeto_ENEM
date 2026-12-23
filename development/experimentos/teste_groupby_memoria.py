#!/usr/bin/env python3
# update: 21/12/2026 - 21:03 (UTC-3)
"""Teste isolado: groupby().transform() versus agregação sem transform().

Gera dados sintéticos, mede o pico de RSS/USS de cada método em processos
separados e verifica a equivalência numérica dos resultados.

Dependências: numpy, pandas e psutil.
Exemplo:
    python teste_groupby_memoria.py --rows 1500000 --groups 30000 --repeats 3
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psutil


def combinar_transform(dados: pd.DataFrame) -> pd.DataFrame:
    """Reproduz a estratégia atual: transform para obter totais por linha."""
    chaves = ["grupo"]
    d = dados.copy(deep=False)
    n = pd.to_numeric(d["n"], errors="coerce").to_numpy(dtype="float64")
    medias = pd.to_numeric(d["media"], errors="coerce").to_numpy(dtype="float64")
    desvios = pd.to_numeric(d["std"], errors="coerce").to_numpy(dtype="float64")

    base_valida = np.isfinite(n) & (n > 0) & np.isfinite(medias)
    dp_valido = base_valida & ((n <= 1) | (np.isfinite(desvios) & (desvios >= 0)))
    n_seguro = np.where(base_valida, n, 0.0)
    nm_seguro = np.where(base_valida, n * medias, 0.0)
    dp_seguro = np.where(np.isfinite(desvios) & (desvios >= 0), desvios, 0.0)

    d["_base_valida"] = base_valida
    d["_dp_valido"] = dp_valido
    d["_n_seguro"] = n_seguro
    d["_nm_seguro"] = nm_seguro
    d["_ss_intra"] = np.where(dp_valido & (n > 1), (n - 1.0) * dp_seguro**2, 0.0)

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
    resumo["media"] = np.where(resumo["base_valida"].to_numpy(dtype=bool), media_total, np.nan)
    resumo["std"] = np.where(
        resumo["base_valida"].to_numpy(dtype=bool)
        & resumo["dp_valido"].to_numpy(dtype=bool)
        & (denominador > 0),
        np.sqrt(np.maximum(variancia, 0.0)),
        np.nan,
    )
    return resumo[chaves + ["n_validos", "media", "std"]]


def combinar_agg(dados: pd.DataFrame) -> pd.DataFrame:
    """Alternativa: agrega somas suficientes sem replicar totais por linha."""
    chaves = ["grupo"]
    d = dados.copy(deep=False)
    n = pd.to_numeric(d["n"], errors="coerce").to_numpy(dtype="float64")
    medias = pd.to_numeric(d["media"], errors="coerce").to_numpy(dtype="float64")
    desvios = pd.to_numeric(d["std"], errors="coerce").to_numpy(dtype="float64")

    base_valida = np.isfinite(n) & (n > 0) & np.isfinite(medias)
    dp_valido = base_valida & ((n <= 1) | (np.isfinite(desvios) & (desvios >= 0)))
    n_seguro = np.where(base_valida, n, 0.0)
    nm_seguro = np.where(base_valida, n * medias, 0.0)
    dp_seguro = np.where(np.isfinite(desvios) & (desvios >= 0), desvios, 0.0)

    d["_base_valida"] = base_valida
    d["_dp_valido"] = dp_valido
    d["_n_seguro"] = n_seguro
    d["_nm_seguro"] = nm_seguro
    d["_ss_intra"] = np.where(dp_valido & (n > 1), (n - 1.0) * dp_seguro**2, 0.0)
    # Identidade: sum(n * (media - media_total)^2)
    # = sum(n * media^2) - sum(n * media)^2 / sum(n).
    d["_n_media2"] = np.where(base_valida, n_seguro * medias**2, 0.0)

    resumo = d.groupby(chaves, as_index=False, sort=False, observed=True).agg(
        n_validos=("_n_seguro", "sum"),
        soma_nm=("_nm_seguro", "sum"),
        soma_n_media2=("_n_media2", "sum"),
        ss_intra=("_ss_intra", "sum"),
        base_valida=("_base_valida", "all"),
        dp_valido=("_dp_valido", "all"),
    )
    total = resumo["n_validos"].to_numpy(dtype="float64")
    soma_nm = resumo["soma_nm"].to_numpy(dtype="float64")
    media_total = np.divide(
        soma_nm,
        total,
        out=np.full(len(resumo), np.nan, dtype="float64"),
        where=total > 0,
    )
    ss_entre = resumo["soma_n_media2"].to_numpy(dtype="float64") - np.divide(
        soma_nm**2,
        total,
        out=np.zeros(len(resumo), dtype="float64"),
        where=total > 0,
    )
    denominador = total - 1.0
    variancia = np.divide(
        (resumo["ss_intra"].to_numpy(dtype="float64") + ss_entre),
        denominador,
        out=np.full(len(resumo), np.nan, dtype="float64"),
        where=denominador > 0,
    )
    resumo["media"] = np.where(resumo["base_valida"].to_numpy(dtype=bool), media_total, np.nan)
    resumo["std"] = np.where(
        resumo["base_valida"].to_numpy(dtype=bool)
        & resumo["dp_valido"].to_numpy(dtype=bool)
        & (denominador > 0),
        np.sqrt(np.maximum(variancia, 0.0)),
        np.nan,
    )
    return resumo[chaves + ["n_validos", "media", "std"]]


def gerar_dados(n_linhas: int, n_grupos: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "grupo": rng.integers(0, n_grupos, size=n_linhas, dtype=np.int32),
        "n": rng.integers(2, 500, size=n_linhas).astype(np.float64),
        "media": rng.uniform(0, 100, size=n_linhas),
        "std": rng.uniform(0, 30, size=n_linhas),
    })


def medir(func, dados: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    processo = psutil.Process(os.getpid())
    gc.collect()
    antes_info = processo.memory_full_info()
    antes = antes_info.rss
    uss_antes = antes_info.uss
    pico = {"rss": antes, "uss": uss_antes}
    contador = {"n": 0}
    parar = threading.Event()

    def amostrar():
        while not parar.wait(0.005):
            try:
                info = processo.memory_full_info()
                pico["rss"] = max(pico["rss"], info.rss)
                pico["uss"] = max(pico["uss"], info.uss)
                contador["n"] += 1
            except psutil.Error:
                pass

    thread = threading.Thread(target=amostrar, daemon=True)
    thread.start()
    inicio = time.perf_counter()
    try:
        resultado = func(dados)
    finally:
        parar.set()
        thread.join()
    duracao = time.perf_counter() - inicio
    depois = processo.memory_full_info()
    pico["rss"] = max(pico["rss"], depois.rss)
    pico["uss"] = max(pico["uss"], depois.uss)
    metricas = {
        "tempo_s": round(duracao, 3),
        "rss_base_mb": round(antes / 1024**2, 2),
        "rss_pico_mb": round(pico["rss"] / 1024**2, 2),
        "rss_delta_pico_mb": round((pico["rss"] - antes) / 1024**2, 2),
        "uss_base_mb": round(uss_antes / 1024**2, 2),
        "uss_pico_mb": round(pico["uss"] / 1024**2, 2),
        "uss_delta_pico_mb": round((pico["uss"] - uss_antes) / 1024**2, 2),
        "amostras": contador["n"],
    }
    return resultado, metricas


def worker(metodo: str, n_linhas: int, n_grupos: int, seed: int) -> dict:
    dados = gerar_dados(n_linhas, n_grupos, seed)
    func = combinar_transform if metodo == "transform" else combinar_agg
    resultado, metricas = medir(func, dados)

    # Validação depois da medição: compara a saída cronometrada com a outra
    # implementação. A validação não entra no pico reportado.
    outra = combinar_agg(dados) if metodo == "transform" else combinar_transform(dados)
    comparacao = resultado.merge(outra, on="grupo", suffixes=("_teste", "_ref"), validate="one_to_one")
    max_diff_media = float(np.nanmax(np.abs(comparacao["media_teste"] - comparacao["media_ref"])))
    max_diff_std = float(np.nanmax(np.abs(comparacao["std_teste"] - comparacao["std_ref"])))
    equivalente = np.allclose(
        comparacao[["n_validos_teste", "media_teste", "std_teste"]].to_numpy(dtype=float),
        comparacao[["n_validos_ref", "media_ref", "std_ref"]].to_numpy(dtype=float),
        rtol=1e-10,
        atol=1e-8,
        equal_nan=True,
    )
    return {
        "metodo": metodo,
        **metricas,
        "grupos_resultado": len(resultado),
        "equivalente": bool(equivalente),
        "diff_max_media": max_diff_media,
        "diff_max_std": max_diff_std,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=1_500_000)
    parser.add_argument("--groups", type=int, default=30_000)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261221)
    parser.add_argument("--worker", choices=["transform", "agg"])
    args = parser.parse_args()

    if args.worker:
        print(json.dumps(worker(args.worker, args.rows, args.groups, args.seed)))
        return

    if args.rows < 10_000 or args.groups < 1 or args.groups >= args.rows:
        parser.error("Use rows >= 10000 e 1 <= groups < rows.")

    print(f"Pandas {pd.__version__} | NumPy {np.__version__} | linhas={args.rows:,} | grupos={args.groups:,}")
    print(f"Repetições: {args.repeats} | cada método executado em processo isolado\n")
    resultados = {"transform": [], "agg": []}
    script = str(Path(__file__).resolve())
    ordem = ["transform", "agg"] * args.repeats
    if args.repeats > 1:
        ordem[2:4] = ["agg", "transform"]
    for indice, metodo in enumerate(ordem, start=1):
        comando = [
            sys.executable, script, "--worker", metodo,
            "--rows", str(args.rows), "--groups", str(args.groups),
            "--seed", str(args.seed),
        ]
        saida = subprocess.run(comando, check=True, capture_output=True, text=True)
        registro = json.loads(saida.stdout.strip().splitlines()[-1])
        resultados[metodo].append(registro)
        print(
            f"{indice:02d}. {metodo:9s} | pico RSS +{registro['rss_delta_pico_mb']:7.2f} MB"
            f" | pico USS +{registro['uss_delta_pico_mb']:7.2f} MB"
            f" | tempo {registro['tempo_s']:6.3f} s"
            f" | equivalente={registro['equivalente']}"
        )

    print("\nMEDIANAS DOS PICOS (MB acima da memória-base de cada processo)")
    medianas = {}
    for metodo, itens in resultados.items():
        mediana = float(np.median([x["rss_delta_pico_mb"] for x in itens]))
        medianas[metodo] = mediana
        print(f"{metodo:9s}: {mediana:7.2f} MB")

    base = medianas["transform"]
    diferenca = medianas["agg"] - base
    percentual = (diferenca / base * 100.0) if base else 0.0
    print(f"\nDiferença agg - transform: {diferenca:+.2f} MB ({percentual:+.1f}%).")
    todos_equivalentes = all(x["equivalente"] for itens in resultados.values() for x in itens)
    print(f"Equivalência numérica em todas as execuções: {todos_equivalentes}")
    if not todos_equivalentes:
        print("ATENÇÃO: não considerar a alternativa sem investigar as diferenças numéricas.")
    elif diferenca < 0:
        print("Neste teste, agg teve menor pico de RSS. Repita no ambiente-alvo antes de decidir.")
    elif diferenca > 0:
        print("Neste teste, agg teve maior pico de RSS. A hipótese não se confirmou neste cenário.")
    else:
        print("Neste teste, os picos foram equivalentes; não há ganho demonstrado.")
    print("\nNota: teste sintético; o resultado não substitui benchmark com os Parquets reais do projeto.")


if __name__ == "__main__":
    main()
