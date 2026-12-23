"""Teste sintético do cálculo R04 sem depender dos Parquets reais."""
from __future__ import annotations

import pandas as pd

from pages.pagina3_dados import _analisar_r04_diversidade_etaria_dispersao


def main() -> None:
    faixa_rows = []
    grupo_rows = []
    elegiveis = []
    perfis = {
        "1500107": [(60, 500.0, 10.0), (40, 600.0, 20.0)],
        "1500131": [(80, 520.0, 12.0), (20, 610.0, 18.0)],
        "1500206": [(50, 480.0, 11.0), (50, 590.0, 15.0)],
    }

    for municipio, faixas in perfis.items():
        elegiveis.append({
            "ano": 2023,
            "disciplina": "MT",
            "CO_MUNICIPIO_TERRITORIO": municipio,
            "elegivel_analise_principal": True,
        })
        for codigo_faixa, (n, media, dp) in enumerate(faixas, start=1):
            faixa_rows.append({
                "ano": 2023,
                "CO_MUNICIPIO_TERRITORIO": municipio,
                "TIPO_REFERENCIA_TERRITORIAL": "ESC",
                "TP_FAIXA_ETARIA": codigo_faixa,
                "n_participantes": n,
            })
            grupo_rows.append({
                "ano": 2023,
                "CO_MUNICIPIO_TERRITORIO": municipio,
                "TIPO_REFERENCIA_TERRITORIAL": "ESC",
                "tipo_grupo": "FAIXA_ETARIA",
                "grupo": f"Faixa {codigo_faixa}",
                "disciplina": "MT",
                "media": media,
                "n_validos": n,
                "std": dp,
                "NO_MUNICIPIO_TERRITORIO": municipio,
            })

    base, resumo = _analisar_r04_diversidade_etaria_dispersao(
        pd.DataFrame(faixa_rows),
        pd.DataFrame(grupo_rows),
        pd.DataFrame(elegiveis),
        referencia="ESC",
    )

    # DP amostral combinado esperado para o primeiro município.
    ss_intra = (60 - 1) * 10.0**2 + (40 - 1) * 20.0**2
    media_total = (60 * 500.0 + 40 * 600.0) / 100
    ss_entre = 60 * (500.0 - media_total) ** 2 + 40 * (600.0 - media_total) ** 2
    dp_esperado = ((ss_intra + ss_entre) / 99) ** 0.5

    assert len(base) == 3, f"Esperava 3 municípios pareados; obtive {len(base)}"
    assert (base["n_validos_notas"] == 100).all()
    observado = base.loc[base["CO_MUNICIPIO_TERRITORIO"] == "1500107", "std"].iloc[0]
    assert abs(observado - dp_esperado) < 1e-9, (observado, dp_esperado)
    assert resumo.iloc[0]["n_municipios"] == 3
    assert resumo.iloc[0]["indicador_dispersao"] == "std"
    print("R04 synthetic test: OK")
    print(base[["CO_MUNICIPIO_TERRITORIO", "shannon_normalizado", "std", "n_validos_notas"]].to_string(index=False))
    print(resumo.to_string(index=False))


if __name__ == "__main__":
    main()
