"""Orquestra o higienizador.

Até a etapa 3: carrega os dados, normaliza por regras, decide instituição
e duplicados por regra e grava saida/mailing_normalizado.csv e
saida/pares_ambiguos.csv (o que só o LLM pode decidir). As etapas
seguintes (LLM, saídas finais) entram aqui depois.

Uso:  python -m higienizador.main
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from higienizador.carregar import RAIZ, Regras, carregar_regras, data_referencia, gravar_csv, ler_csv
from higienizador.duplicados import agrupar_duplicados, gerar_pares_ambiguos, resolver_instituicao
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
SAIDA_PARES = RAIZ / "saida" / "pares_ambiguos.csv"

COLUNAS_ETAPA3 = [
    "instituicao_decidida", "instituicao_decidida_por", "regra_instituicao",
    "duplicado_de", "motivo", "possivel_duplicado",
]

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


def aplicar_regras_de_duplicado(normalizados: list[dict[str, str]], regras: Regras):
    """Etapa 3: instituição por regra, pares ambíguos e duplicados de pessoa.
    Acrescenta colunas às linhas e devolve (linhas, pares)."""
    decisoes = {l["id_registro"]: resolver_instituicao(l, regras.dominio_para_sigla) for l in normalizados}
    pares = gerar_pares_ambiguos(normalizados, decisoes, regras.siglas)
    sigla_por_id = {rid: d.sigla for rid, d in decisoes.items()}
    dup = agrupar_duplicados(normalizados, sigla_por_id)

    saida = []
    for l in normalizados:
        rid, d = l["id_registro"], decisoes[l["id_registro"]]
        saida.append({
            **l,
            "instituicao_decidida": d.sigla,
            "instituicao_decidida_por": d.decidido_por,
            "regra_instituicao": d.regra,
            "duplicado_de": dup.duplicado_de.get(rid, ""),
            "motivo": dup.motivo.get(rid, ""),
            "possivel_duplicado": dup.possiveis.get(rid, ""),
        })
    return saida, pares


def main() -> None:
    # Terminal do Windows: força UTF-8 para os acentos aparecerem certos.
    sys.stdout.reconfigure(encoding="utf-8")

    regras = carregar_regras()
    registros = ler_csv(ENTRADA)
    normalizados = normalizar_registros(registros, regras, data_referencia())
    linhas, pares = aplicar_regras_de_duplicado(normalizados, regras)

    colunas = list(registros[0].keys()) + COLUNAS_NOVAS + COLUNAS_ETAPA3
    gravar_csv(SAIDA_NORMALIZADO, linhas, colunas)
    gravar_csv(SAIDA_PARES, [
        {"instituicao_a": p.instituicao_a, "instituicao_b": p.instituicao_b, "sigla_b": p.sigla_b,
         "cidade": p.cidade, "uf": p.uf, "registros": " ".join(p.registros)}
        for p in pares
    ], ["instituicao_a", "instituicao_b", "sigla_b", "cidade", "uf", "registros"])

    pendentes = [l["id_registro"] for l in linhas if l["instituicao_decidida_por"] == "pendente"]
    duplicados = [l for l in linhas if l["duplicado_de"]]
    possiveis = [l["id_registro"] for l in linhas if l["possivel_duplicado"]]
    print(f"Registros lidos: {len(registros)} | gravados: {len(linhas)}")
    print(f"Registros com alguma marca: {sum(1 for l in linhas if l['marcas'])}")
    print(f"Instituição decidida por regra: {len(linhas) - len(pendentes)} | pendentes: {len(pendentes)} {pendentes}")
    print(f"Duplicados marcados por regra: {len(duplicados)}")
    for l in duplicados:
        print(f"  {l['id_registro']} -> {l['duplicado_de']}: {l['motivo']}")
    print(f"Possíveis duplicados (revisão humana): {possiveis}")
    print(f"Pares de instituição para o LLM: {len(pares)}")
    for p in pares:
        print(f"  '{p.instituicao_a}' x '{p.instituicao_b}' ({p.cidade}/{p.uf}) registros {p.registros}")
    print(f"Saídas: {SAIDA_NORMALIZADO.relative_to(RAIZ)}, {SAIDA_PARES.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
