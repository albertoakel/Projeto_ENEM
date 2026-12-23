# update: 22/12/2026 - 11:00 (UTC-3)
"""Captura marcos RSS/USS antes das importações pesadas do Dashboard.

Usa somente a biblioteca padrão e /proc/self/smaps_rollup para não importar
Pandas, Dash ou psutil antes da primeira medição.
"""

from __future__ import annotations

import time

_MARCOS: list[dict] = []


def _snapshot_proc() -> tuple[int | None, int | None]:
    rss_kb = None
    private_kb = 0
    encontrou_private = False
    try:
        with open("/proc/self/smaps_rollup", "r", encoding="ascii") as arquivo:
            for linha in arquivo:
                chave, _, resto = linha.partition(":")
                if chave == "Rss":
                    rss_kb = int(resto.strip().split()[0])
                elif chave in {"Private_Clean", "Private_Dirty", "Private_Hugetlb"}:
                    private_kb += int(resto.strip().split()[0])
                    encontrou_private = True
        rss = rss_kb * 1024 if rss_kb is not None else None
        uss = private_kb * 1024 if encontrou_private else None
        return rss, uss
    except (OSError, ValueError, IndexError):
        return None, None


def registrar_marco(nome: str) -> None:
    """Armazena um marco para exportação posterior pelo monitor principal."""
    rss, uss = _snapshot_proc()
    _MARCOS.append(
        {
            "nome": nome,
            "timestamp_ns": time.time_ns(),
            "rss_bytes": rss,
            "uss_bytes": uss,
        }
    )


def exportar_marcos(registrar) -> None:
    """Entrega os marcos capturados ao registrador central, preservando timestamps."""
    for marco in _MARCOS:
        registrar(marco)
    _MARCOS.clear()
