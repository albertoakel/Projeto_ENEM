# update: 22/12/2026 - 11:01 (UTC-3)
"""Instrumentação de desempenho e memória para diagnóstico do Dashboard ENEM.

Compatibilidade mantida: configurar_logs(), etapa(), medir_callback() e
registrar_evento(). A amostragem de RSS/USS é compartilhada por todo o processo:
um único thread atualiza os picos de todas as operações ativas, incluindo etapas
aninhadas e requisições HTTP do Dash.

ENEM_PERF=0 desativa a instrumentação; ENEM_PERF=1 registra métricas; ENEM_PERF=2
inclui resumo dos argumentos dos callbacks. ENEM_PERF_INTERVAL define o intervalo
em segundos da amostragem (padrão: 0.05). ENEM_PERF_LOG define o CSV de saída.
"""

from __future__ import annotations

import csv
import functools
import itertools
import json
import logging
import os
import sys
import threading
import time
import traceback
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import psutil
except ImportError:  # A aplicação continua funcionando sem o monitor de memória.
    psutil = None

LOG = logging.getLogger("enem")
_contador = itertools.count(1)
_contador_operacao = itertools.count(1)
_NIVEL = os.environ.get("ENEM_PERF", "1").strip()
_INTERVALO = max(0.05, float(os.environ.get("ENEM_PERF_INTERVAL", "0.05")))
_ARQUIVO_CSV = os.environ.get("ENEM_PERF_LOG", "logs/performance_dashboard_diagnostico.csv")
_LOCK_CSV = threading.Lock()
_PROCESSO = psutil.Process(os.getpid()) if psutil is not None else None
_AVISO_PSUTIL = False

# As scopes guardam apenas metadados e máximos de memória; não retêm dados do painel.
_LOCK_MONITOR = threading.RLock()
_SCOPES_ATIVAS: dict[str, dict[str, Any]] = {}
_THREAD_AMOSTRADOR: threading.Thread | None = None
_CONTEXTO_OPERACAO: ContextVar[dict[str, str] | None] = ContextVar(
    "enem_contexto_operacao", default=None
)

_CAMPOS_CSV = [
    "timestamp",
    "pid",
    "tipo",
    "operacao",
    "duracao_s",
    "rss_inicio_mb",
    "rss_fim_mb",
    "rss_delta_mb",
    "rss_pico_mb",
    "uss_inicio_mb",
    "uss_fim_mb",
    "uss_delta_mb",
    "uss_pico_mb",
    "amostras_pico",
    "status",
    "informacoes",
]


def configurar_logs() -> None:
    """Configura o logger do projeto sem duplicar handlers."""
    if _NIVEL == "0":
        LOG.setLevel(logging.CRITICAL)
        LOG.propagate = False
        return

    if not LOG.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s", "%H:%M:%S"))
        LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    LOG.propagate = False

    if psutil is None:
        global _AVISO_PSUTIL
        if not _AVISO_PSUTIL:
            LOG.warning("PERF | psutil não está instalado; somente tempo será medido.")
            _AVISO_PSUTIL = True


def _fmt(segundos: float) -> str:
    return (
        f"{segundos * 1000:,.0f} ms".replace(",", ".")
        if segundos < 1
        else f"{segundos:,.2f} s"
    )


def _mb(valor: int | float | None) -> float | None:
    return round(valor / (1024 * 1024), 2) if valor is not None else None


def _snapshot() -> tuple[int | None, int | None]:
    """Retorna RSS e USS em bytes. USS pode não estar disponível no sistema."""
    if _PROCESSO is None:
        return None, None
    try:
        memoria = _PROCESSO.memory_full_info()
        return getattr(memoria, "rss", None), getattr(memoria, "uss", None)
    except (psutil.Error, OSError):
        return None, None


def _registrar_csv(registro: dict[str, Any]) -> None:
    """Acrescenta uma linha ao CSV, criando a pasta e o cabeçalho se necessário."""
    if _NIVEL == "0":
        return

    caminho = Path(os.environ.get("ENEM_PERF_LOG", _ARQUIVO_CSV)).expanduser()
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK_CSV:
            precisa_cabecalho = not caminho.exists() or caminho.stat().st_size == 0
            with caminho.open("a", newline="", encoding="utf-8") as arquivo:
                escritor = csv.DictWriter(arquivo, fieldnames=_CAMPOS_CSV, extrasaction="ignore")
                if precisa_cabecalho:
                    escritor.writeheader()
                escritor.writerow(registro)
    except OSError as exc:
        LOG.warning("PERF | não foi possível gravar %s: %s", caminho, exc)


def _finalizar_medicao(
    *,
    tipo: str,
    nome: str,
    inicio_tempo: float,
    inicio_memoria: tuple[int | None, int | None],
    fim_memoria: tuple[int | None, int | None],
    pico: tuple[int | None, int | None] | None,
    amostras: int,
    status: str,
    info: dict[str, Any],
    timestamp_iso: str | None = None,
) -> None:
    duracao = max(0.0, time.perf_counter() - inicio_tempo)
    rss_ini, uss_ini = inicio_memoria
    rss_fim, uss_fim = fim_memoria
    rss_pico, uss_pico = pico or (None, None)

    # O pico inclui início/fim e as amostras obtidas enquanto a scope estava ativa.
    if pico is not None:
        valores_rss = [v for v in (rss_ini, rss_fim, rss_pico) if v is not None]
        valores_uss = [v for v in (uss_ini, uss_fim, uss_pico) if v is not None]
        rss_pico = max(valores_rss) if valores_rss else None
        uss_pico = max(valores_uss) if valores_uss else None

    rss_delta = _mb(rss_fim - rss_ini) if rss_ini is not None and rss_fim is not None else None
    uss_delta = _mb(uss_fim - uss_ini) if uss_ini is not None and uss_fim is not None else None
    informacoes = json.dumps(info, ensure_ascii=False, default=str, sort_keys=True)

    if psutil is not None:
        mensagem_memoria = (
            f"RSS={_mb(rss_ini)}→{_mb(rss_fim)} MB (Δ {rss_delta} MB; pico {_mb(rss_pico)} MB) | "
            f"USS={_mb(uss_ini)}→{_mb(uss_fim)} MB (Δ {uss_delta} MB; pico {_mb(uss_pico)} MB)"
        )
    else:
        mensagem_memoria = "memória indisponível (instale psutil)"

    LOG.info(
        "PERF | %-9s | %-48s | %s | %s | %s",
        tipo,
        nome,
        _fmt(duracao),
        mensagem_memoria,
        f"status={status} info={informacoes}" if info or status != "ok" else "status=ok",
    )

    _registrar_csv(
        {
            "timestamp": timestamp_iso or datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "pid": os.getpid(),
            "tipo": tipo,
            "operacao": nome,
            "duracao_s": round(duracao, 6),
            "rss_inicio_mb": _mb(rss_ini),
            "rss_fim_mb": _mb(rss_fim),
            "rss_delta_mb": rss_delta,
            "rss_pico_mb": _mb(rss_pico),
            "uss_inicio_mb": _mb(uss_ini),
            "uss_fim_mb": _mb(uss_fim),
            "uss_delta_mb": uss_delta,
            "uss_pico_mb": _mb(uss_pico),
            "amostras_pico": amostras,
            "status": status,
            "informacoes": informacoes,
        }
    )


def _amostrador_compartilhado() -> None:
    """Atualiza os picos de todas as operações ativas com uma única thread."""
    while True:
        time.sleep(_INTERVALO)
        with _LOCK_MONITOR:
            ids_ativos_no_inicio = tuple(_SCOPES_ATIVAS)
            if not ids_ativos_no_inicio:
                continue

        memoria = _snapshot()
        if memoria == (None, None):
            continue
        rss, uss = memoria

        with _LOCK_MONITOR:
            # Só atribui a amostra às operações que já estavam ativas quando
            # o snapshot começou; evita contaminar operações recém-iniciadas.
            ativas = [
                _SCOPES_ATIVAS[op_id]
                for op_id in ids_ativos_no_inicio
                if op_id in _SCOPES_ATIVAS
            ]
            if not ativas:
                continue
            raizes = {scope["raiz_id"] for scope in ativas}
            nomes_raiz = sorted(
                scope["nome"] for scope in ativas
                if scope["operacao_id"] == scope["raiz_id"]
            )
            qtd_raizes = len(raizes)
            for scope in ativas:
                scope["amostras"] += 1
                if rss is not None:
                    scope["rss_pico"] = max(scope["rss_pico"] or rss, rss)
                if uss is not None:
                    scope["uss_pico"] = max(scope["uss_pico"] or uss, uss)
                if qtd_raizes >= scope["raizes_pico"]:
                    scope["raizes_pico"] = qtd_raizes
                    scope["raizes_nomes_pico"] = nomes_raiz


def _garantir_amostrador() -> None:
    global _THREAD_AMOSTRADOR
    if psutil is None or _NIVEL == "0":
        return
    if _THREAD_AMOSTRADOR is None or not _THREAD_AMOSTRADOR.is_alive():
        _THREAD_AMOSTRADOR = threading.Thread(
            target=_amostrador_compartilhado,
            name="enem-perf-amostrador-compartilhado",
            daemon=True,
        )
        _THREAD_AMOSTRADOR.start()


@contextmanager
def _medir_escopo(nome: str, tipo: str, info: dict[str, Any] | None = None):
    """Mede uma operação; etapas aninhadas compartilham a mesma amostragem."""
    if _NIVEL == "0":
        yield
        return

    numero = next(_contador_operacao)
    operacao_id = f"{os.getpid()}-{numero}"
    contexto_pai = _CONTEXTO_OPERACAO.get()
    raiz_id = contexto_pai["raiz_id"] if contexto_pai else operacao_id
    inicio_tempo = time.perf_counter()
    inicio_memoria = _snapshot()
    scope = {
        "operacao_id": operacao_id,
        "raiz_id": raiz_id,
        "nome": nome,
        "rss_pico": inicio_memoria[0],
        "uss_pico": inicio_memoria[1],
        "amostras": 0,
        "raizes_pico": 1,
        "raizes_nomes_pico": [nome] if not contexto_pai else [],
    }
    with _LOCK_MONITOR:
        _SCOPES_ATIVAS[operacao_id] = scope
        _garantir_amostrador()

    token = _CONTEXTO_OPERACAO.set({"operacao_id": operacao_id, "raiz_id": raiz_id})
    status = "ok"
    try:
        yield
    except Exception as exc:
        if type(exc).__name__ == "PreventUpdate":
            status = "prevent_update"
        else:
            status = f"erro:{type(exc).__name__}"
        raise
    finally:
        fim_memoria = _snapshot()
        with _LOCK_MONITOR:
            _SCOPES_ATIVAS.pop(operacao_id, None)
            raizes_fim = len({item["raiz_id"] for item in _SCOPES_ATIVAS.values()})
        _CONTEXTO_OPERACAO.reset(token)

        detalhes = dict(info or {})
        detalhes.update(
            {
                "operacao_id": operacao_id,
                "raiz_id": raiz_id,
                "raizes_concorrentes_pico": scope["raizes_pico"],
                "raizes_concorrentes_nomes_pico": scope["raizes_nomes_pico"],
                "raizes_ativas_ao_finalizar": raizes_fim,
                "pico_amostrado": scope["amostras"] > 0,
            }
        )
        _finalizar_medicao(
            tipo=tipo,
            nome=nome,
            inicio_tempo=inicio_tempo,
            inicio_memoria=inicio_memoria,
            fim_memoria=fim_memoria,
            pico=(scope["rss_pico"], scope["uss_pico"]),
            amostras=scope["amostras"],
            status=status,
            info=detalhes,
        )


def etapa(nome: str, **info: Any):
    """Mede uma etapa interna com RSS/USS inicial, final e pico amostrado."""
    return _medir_escopo(nome, "etapa", info)


def registrar_evento(nome: str, **info: Any) -> None:
    """Registra um evento pontual no terminal e no CSV (ex.: cache hit/miss)."""
    if _NIVEL == "0":
        return
    memoria = _snapshot()
    _finalizar_medicao(
        tipo="evento",
        nome=nome,
        inicio_tempo=time.perf_counter(),
        inicio_memoria=memoria,
        fim_memoria=memoria,
        pico=memoria,
        amostras=0,
        status="ok",
        info=info,
    )


def registrar_marco(nome: str, **info: Any) -> None:
    """Registra um marco instantâneo de memória no ciclo de vida da aplicação."""
    if _NIVEL == "0":
        return
    memoria = _snapshot()
    _finalizar_medicao(
        tipo="marco",
        nome=nome,
        inicio_tempo=time.perf_counter(),
        inicio_memoria=memoria,
        fim_memoria=memoria,
        pico=memoria,
        amostras=0,
        status="ok",
        info=info,
    )


def registrar_marco_bootstrap(marco: dict[str, Any]) -> None:
    """Grava no CSV um marco capturado antes das importações pesadas."""
    if _NIVEL == "0":
        return
    memoria = (marco.get("rss_bytes"), marco.get("uss_bytes"))
    timestamp_ns = marco.get("timestamp_ns")
    timestamp_iso = None
    if timestamp_ns is not None:
        timestamp_iso = datetime.fromtimestamp(timestamp_ns / 1_000_000_000).astimezone().isoformat(
            timespec="milliseconds"
        )
    _finalizar_medicao(
        tipo="marco_importacao",
        nome=str(marco.get("nome", "marco sem nome")),
        inicio_tempo=time.perf_counter(),
        inicio_memoria=memoria,
        fim_memoria=memoria,
        pico=memoria,
        amostras=0,
        status="ok" if memoria != (None, None) else "memoria_indisponivel",
        info={"capturado_antes_das_importacoes_pesadas": True},
        timestamp_iso=timestamp_iso,
    )


def medir_callback(nome: str):
    """Decorator para medir callbacks sem criar uma thread por callback."""
    def deco(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            if _NIVEL == "0":
                return func(*args, **kwargs)

            numero = next(_contador)
            detalhe = ""
            if _NIVEL == "2":
                argumentos = [repr(arg)[:60] for arg in args]
                detalhe = " args=" + ", ".join(argumentos)
            LOG.info("▶ #%d %s%s", numero, nome, detalhe)

            try:
                with _medir_escopo(
                    nome,
                    "callback",
                    {"callback_numero": numero},
                ):
                    return func(*args, **kwargs)
            except Exception as exc:
                if type(exc).__name__ != "PreventUpdate":
                    LOG.error("✖ #%d %s falhou: %s: %s", numero, nome, type(exc).__name__, exc)
                    LOG.debug(traceback.format_exc())
                raise
        return wrapper
    return deco


def instrumentar_requisicoes_flask(server) -> None:
    """Mede a requisição Dash completa, incluindo a montagem da resposta JSON."""
    if _NIVEL == "0" or getattr(server, "_enem_perf_hooks_instalados", False):
        return

    try:
        from flask import g, request
    except ImportError:
        LOG.warning("PERF | Flask indisponível; medição HTTP não instalada.")
        return

    @server.before_request
    def _enem_perf_inicio_requisicao():
        caminhos = {"/_dash-update-component", "/_dash-layout", "/_dash-dependencies"}
        if request.path not in caminhos:
            return None
        nome = f"HTTP {request.method} {request.path}"
        info_requisicao = {
            "metodo": request.method,
            "caminho": request.path,
            "status_http": None,
            "content_length_bytes": None,
        }
        escopo = _medir_escopo(nome, "http", info_requisicao)
        escopo.__enter__()
        g._enem_perf_escopo = escopo
        g._enem_perf_info = info_requisicao
        return None

    @server.after_request
    def _enem_perf_fim_requisicao(response):
        escopo = getattr(g, "_enem_perf_escopo", None)
        if escopo is not None:
            info_requisicao = getattr(g, "_enem_perf_info", None)
            if info_requisicao is not None:
                info_requisicao["status_http"] = response.status_code
                info_requisicao["content_length_bytes"] = response.content_length
            g._enem_perf_escopo = None
            escopo.__exit__(None, None, None)
        return response

    @server.teardown_request
    def _enem_perf_fim_requisicao_com_erro(exc):
        escopo = getattr(g, "_enem_perf_escopo", None)
        if escopo is not None:
            g._enem_perf_escopo = None
            if exc is None:
                escopo.__exit__(None, None, None)
            else:
                escopo.__exit__(type(exc), exc, exc.__traceback__)

    server._enem_perf_hooks_instalados = True
