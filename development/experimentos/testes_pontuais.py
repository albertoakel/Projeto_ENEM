import gc
import tracemalloc
import pandas as pd

def medir_pico(func, df):
    entrada = df.copy()          # fora da medição
    gc.collect()
    tracemalloc.start()
    try:
        saida = func(entrada)
        _, pico = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return saida, pico / 1024**2  # MiB

def test_otimizacao_reduz_ram():
    df = carregar_amostra()       # adapte: dados grandes e representativos
    saida_antes, pico_antes = medir_pico(_combinar_estratos_original, df)
    saida_depois, pico_depois = medir_pico(_combinar_estratos_vetorizado, df)

    print(f"antes: {pico_antes:.1f} MiB | depois: {pico_depois:.1f} MiB")
    pd.testing.assert_frame_equal(saida_antes, saida_depois)
    assert pico_depois < pico_antes * 0.9  # meta: ao menos 10% menor