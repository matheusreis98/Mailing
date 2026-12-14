"""Orquestra o higienizador.

Etapa 2 (atual): carrega os dados, normaliza por regras e grava
saida/mailing_normalizado.csv. As etapas seguintes (duplicados, LLM,
relatório) entram aqui depois.

Uso:  python -m higienizador.main
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from higienizador.carregar import RAIZ, Regras, carregar_regras, data_referencia, gravar_csv, ler_csv
from higienizador.normalizar import (
    construir_vocabulario,
    dominio_do_email,
    normalizar_cidade,
    normalizar_data,
    normalizar_email,
    normalizar_instituicao,
    normalizar_nome,
    normalizar_telefone,
)

ENTRADA = RAIZ / "dados" / "mailing_universidades_sujo.csv"
SAIDA_NORMALIZADO = RAIZ / "saida" / "mailing_normalizado.csv"

COLUNAS_NOVAS = [
    "instituicao_normalizada", "sigla", "chave_instituicao", "dominio_email",
    "cidade_normalizada", "nome_normalizado", "titulo",
    "email_normalizado", "email_secundario",
    "telefone_normalizado", "ramal", "atualizado_em_iso", "marcas",
]


def normalizar_registros(
    registros: list[dict[str, str]], regras: Regras, referencia: date
) -> list[dict[str, str]]:
    """Aplica todas as regras de normalização. Não muda nem apaga nenhuma
    coluna original: só acrescenta colunas novas."""
    # Vocabulário de acentos montado a partir dos próprios dados.
    vocabulario = construir_vocabulario(
        [r["instituicao"] for r in registros] + [r["cidade"] for r in registros]
    )
    saida = []
    for r in registros:
        inst = normalizar_instituicao(r["instituicao"], r["cidade"], regras.siglas, regras.abreviacoes, vocabulario)
        nome = normalizar_nome(r["nome_contato"])
        email = normalizar_email(r["email"], regras.partes_genericas, regras.dominios_pessoais)
        tel = normalizar_telefone(r["telefone"])
        data = normalizar_data(r["atualizado_em"], referencia)

        observacao = r["observacao"]
        if email.secundario:
            # Regra 5: o segundo e-mail vai para a observação (sem apagar o que já havia).
            extra = f"email secundario: {email.secundario}"
            observacao = f"{observacao} | {extra}" if observacao else extra

        marcas = inst.marcas + nome.marcas + email.marcas + tel.marcas + data.marcas
        saida.append({
            **r,
            "observacao": observacao,
            "instituicao_normalizada": inst.nome,
            "sigla": inst.sigla,
            "chave_instituicao": inst.chave,
            "dominio_email": dominio_do_email(email.email),
            "cidade_normalizada": normalizar_cidade(r["cidade"], vocabulario),
            "nome_normalizado": nome.nome,
            "titulo": nome.titulo,
            "email_normalizado": email.email,
            "email_secundario": email.secundario,
            "telefone_normalizado": tel.telefone,
            "ramal": tel.ramal,
            "atualizado_em_iso": data.iso,
            "marcas": "; ".join(marcas),
        })
    # Ordenação estável e explícita pelo id (determinismo).
    return sorted(saida, key=lambda linha: linha["id_registro"])


def main() -> None:
    # Terminal do Windows: força UTF-8 para os acentos aparecerem certos.
    sys.stdout.reconfigure(encoding="utf-8")

    registros = ler_csv(ENTRADA)
    normalizados = normalizar_registros(registros, carregar_regras(), data_referencia())
    colunas = list(registros[0].keys()) + COLUNAS_NOVAS
    gravar_csv(SAIDA_NORMALIZADO, normalizados, colunas)

    com_marca = sum(1 for linha in normalizados if linha["marcas"])
    print(f"Registros lidos: {len(registros)} | gravados: {len(normalizados)}")
    print(f"Registros com alguma marca: {com_marca}")
    print(f"Saída: {SAIDA_NORMALIZADO.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
