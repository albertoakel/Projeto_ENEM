"""Componentes e formatação compartilhados pelos módulos da Página 1."""

from __future__ import annotations

import pandas as pd
from dash import html


def formatar_inteiro(valor) -> str:
    """Formata contagens com separador de milhar brasileiro."""
    if pd.isna(valor):
        return "—"
    return f"{int(round(float(valor))):,}".replace(",", ".")


def formatar_percentual(valor) -> str:
    """Formata percentuais sem sinal obrigatório."""
    if pd.isna(valor):
        return "—"
    return f"{float(valor):.1f}%".replace(".", ",")


def formatar_variacao_percentual(valor) -> str:
    """Formata variações percentuais com sinal explícito para valores positivos."""
    if pd.isna(valor):
        return "—"
    sinal = "+" if float(valor) > 0 else ""
    return (f"{sinal}{float(valor):.1f}%").replace(".", ",")


def criar_cartao_kpi(titulo: str, valor: str, descricao: str):
    """Cria o cartão KPI padrão compartilhado pelos módulos da Página 1."""
    return html.Div(
        [
            html.P(titulo, className="dash-kpi-title"),
            html.Div(valor, className="dash-kpi-value"),
            html.P(descricao, className="dash-kpi-description"),
        ],
        className="dash-kpi-card",
    )
