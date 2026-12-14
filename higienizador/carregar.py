"""Leitura e gravação de arquivos (CSV de dados, tabelas de regras, .env).

Fica separado de normalizar.py de propósito: lá só há funções puras,
aqui fica tudo o que toca o disco.
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
PASTA_REGRAS = RAIZ / "regras"


def ler_csv(caminho: Path) -> list[dict[str, str]]:
    """Lê um CSV UTF-8 como lista de dicionários, tudo como texto
    (telefone nunca vira número e não perde o zero do '0xx')."""
    with open(caminho, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def gravar_csv(caminho: Path, linhas: list[dict[str, str]], colunas: list[str]) -> None:
    """Grava CSV UTF-8 com fim de linha '\\n' fixo (saída idêntica em
    qualquer sistema operacional)."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=colunas, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(linhas)


@dataclass
class Regras:
    """Tabelas de regras montadas a partir dos próprios dados (pasta regras/)."""

    siglas: dict[str, str]  # sigla -> nome completo
    dominio_para_sigla: dict[str, str]  # 'ufnt.edu.exemplo' -> 'UFNT'
    abreviacoes: list[tuple[str, str]]  # da mais longa para a mais curta
    partes_genericas: set[str]  # 'internacional', 'secretaria', ...
    dominios_pessoais: set[str]  # 'email.exemplo'


def carregar_regras(pasta: Path = PASTA_REGRAS) -> Regras:
    siglas_csv = ler_csv(pasta / "siglas.csv")
    abreviacoes = [(l["abreviacao"].lower(), l["por_extenso"].lower()) for l in ler_csv(pasta / "abreviacoes.csv")]
    # Mais longa primeiro: 'centro univ.' tem de ser trocada antes de 'univ.'.
    abreviacoes.sort(key=lambda par: (-len(par[0]), par[0]))
    return Regras(
        siglas={l["sigla"]: l["nome_completo"] for l in siglas_csv},
        dominio_para_sigla={l["dominio_email"]: l["sigla"] for l in siglas_csv},
        abreviacoes=abreviacoes,
        partes_genericas={l["parte_local"] for l in ler_csv(pasta / "emails_genericos.csv")},
        dominios_pessoais={l["dominio"] for l in ler_csv(pasta / "dominios_pessoais.csv")},
    )


def data_referencia() -> date:
    """O 'hoje' do projeto, fixo e configurável (DATA_REFERENCIA no .env).
    Padrão 2026-12-14, como manda o CENARIO.md."""
    load_dotenv(RAIZ / ".env")
    return date.fromisoformat(os.getenv("DATA_REFERENCIA", "2026-12-14"))
