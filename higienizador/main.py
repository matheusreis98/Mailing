"""Orquestra o higienizador de ponta a ponta.

    dados -> normalizar (regras) -> instituição e duplicados (regras)
          -> pares que as regras não decidem -> Gemini (JSON validado)
          -> duplicados finais -> saida/mailing_limpo.csv
                                  saida/relatorio_de_mudancas.csv
                                  saida/chamadas_llm.json (rastro de cada chamada)

Uso:
    python -m higienizador.main             # com o Gemini (só nos pares ambíguos)
    python -m higienizador.main --sem-llm   # só regras: pares ambíguos vão para humano
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import date

from dotenv import load_dotenv

from higienizador.carregar import RAIZ, Regras, carregar_regras, data_referencia, gravar_csv, ler_csv
from higienizador.duplicados import agrupar_duplicados, gerar_pares_ambiguos, resolver_instituicao
from higienizador.llm import ComparadorDeInstituicoes, ResultadoComparacao, gerador_gemini, nome_do_modelo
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
SAIDA_LIMPO = RAIZ / "saida" / "mailing_limpo.csv"
SAIDA_RELATORIO = RAIZ / "saida" / "relatorio_de_mudancas.csv"
SAIDA_CHAMADAS = RAIZ / "saida" / "chamadas_llm.json"

COLUNAS_FINAIS = [
    "instituicao_normalizada", "sigla_instituicao", "cidade_normalizada",
    "nome_normalizado", "titulo", "email_normalizado", "email_secundario",
    "telefone_normalizado", "ramal", "atualizado_em_iso", "marcas",
    "duplicado_de", "motivo", "decidido_por",
]
COLUNAS_RELATORIO = ["id_registro", "campo", "antes", "depois", "decidido_por", "regra_ou_motivo"]


# ---------------------------------------------------------------------------
# Etapa 2: normalização por regras
# ---------------------------------------------------------------------------


def normalizar_registros(
    registros: list[dict[str, str]], regras: Regras, referencia: date
) -> list[dict[str, str]]:
    """Aplica todas as regras de normalização. Não apaga nenhuma coluna
    original: só acrescenta colunas novas (e completa a observação)."""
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
            # O segundo e-mail vai para a observação (sem apagar o que já havia).
            extra = f"email secundario: {email.secundario}"
            observacao = f"{observacao} | {extra}" if observacao else extra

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
            "marcas": "; ".join(inst.marcas + nome.marcas + email.marcas + tel.marcas + data.marcas),
        })
    return sorted(saida, key=lambda linha: linha["id_registro"])  # ordem estável


# ---------------------------------------------------------------------------
# Etapas 3 a 6: instituição, LLM, duplicados e relatório
# ---------------------------------------------------------------------------


@dataclass
class Execucao:
    linhas: list[dict[str, str]]  # mailing_limpo
    mudancas: list[dict[str, str]]  # relatorio_de_mudancas (sem o resumo)
    resumo: dict  # números para o terminal e o topo do relatório
    chamadas: list[ResultadoComparacao]  # rastro de cada par enviado ao LLM


def executar(
    registros: list[dict[str, str]],
    regras: Regras,
    referencia: date,
    comparador: ComparadorDeInstituicoes | None,
) -> Execucao:
    """O pipeline inteiro, sem tocar em disco. 'comparador=None' = sem LLM."""
    normalizados = normalizar_registros(registros, regras, referencia)
    por_id = {l["id_registro"]: l for l in normalizados}

    # 3. Instituição por regra e pares que as regras não decidem.
    decisoes = {rid: resolver_instituicao(l, regras.dominio_para_sigla) for rid, l in por_id.items()}
    pares = gerar_pares_ambiguos(normalizados, decisoes, regras.siglas)

    # 5. LLM só nos pares ambíguos (uma chamada por par de nomes).
    resultados: list[tuple] = []  # (par, ResultadoComparacao | None)
    for par in pares:
        r = comparador.comparar(par.instituicao_a, par.instituicao_b, par.cidade, par.uf) if comparador else None
        resultados.append((par, r))

    # Resolve os pendentes com a resposta do LLM: só aceita se exatamente UMA
    # candidata da cidade foi considerada 'mesma'. Senão, revisão humana.
    sigla_por_id = {rid: d.sigla for rid, d in decisoes.items()}
    origem_inst = {rid: d.decidido_por for rid, d in decisoes.items()}  # regra | pendente
    explicacao_inst = {rid: d.regra for rid, d in decisoes.items()}
    for rid, d in decisoes.items():
        if d.sigla:
            continue
        do_registro = [(p, r) for p, r in resultados if rid in p.registros]
        mesmas = [(p, r) for p, r in do_registro if r and r.decisao == "mesma"]
        if comparador and len(mesmas) == 1:
            p, r = mesmas[0]
            sigla_por_id[rid] = p.sigla_b
            origem_inst[rid] = "llm"
            explicacao_inst[rid] = f"LLM: '{p.instituicao_a}' = '{p.instituicao_b}' (confianca {r.resposta['confianca']}): {r.resposta['motivo']}"
        else:
            origem_inst[rid] = "humano_pendente"
            if not do_registro:
                motivo = "nenhuma instituicao conhecida na mesma cidade para comparar"
            elif not comparador:
                motivo = "LLM desligado (--sem-llm)"
            elif len(mesmas) > 1:
                motivo = "LLM considerou mais de uma candidata como a mesma"
            else:
                resumo_llm = ", ".join(f"{p.sigla_b}: {r.decisao}" for p, r in do_registro)
                motivo = f"LLM nao confirmou nenhuma candidata ({resumo_llm})"
            explicacao_inst[rid] = f"{d.regra}; {motivo}"

    # 6. Duplicados de pessoa com a instituição já decidida (regra ou LLM).
    dup = agrupar_duplicados(normalizados, sigla_por_id)

    linhas, mudancas = [], []
    for rid in sorted(por_id):
        l = por_id[rid]
        sigla = sigla_por_id[rid]
        inst_pendente = origem_inst[rid] == "humano_pendente"
        marcas = [m for m in l["marcas"].split("; ") if m]
        if inst_pendente:
            marcas.append("instituicao nao resolvida (revisao humana)")
        if rid in dup.possiveis:
            marcas.append(dup.possiveis[rid])

        principal = dup.duplicado_de.get(rid, "")
        usa_llm = origem_inst[rid] == "llm" or (principal and origem_inst[principal] == "llm")
        if inst_pendente or rid in dup.possiveis:
            decidido_por = "humano_pendente"
        elif usa_llm:
            decidido_por = "llm"
        else:
            decidido_por = "regra"

        final = {k: l[k] for k in registros[0]}  # colunas originais (observação completada)
        final.update({
            "instituicao_normalizada": regras.siglas[sigla] if sigla else l["instituicao_normalizada"],
            "sigla_instituicao": sigla,
            "cidade_normalizada": l["cidade_normalizada"],
            "nome_normalizado": l["nome_normalizado"],
            "titulo": l["titulo"],
            "email_normalizado": l["email_normalizado"],
            "email_secundario": l["email_secundario"],
            "telefone_normalizado": l["telefone_normalizado"],
            "ramal": l["ramal"],
            "atualizado_em_iso": l["atualizado_em_iso"],
            "marcas": "; ".join(marcas),
            "duplicado_de": principal,
            "motivo": dup.motivo.get(rid, ""),
            "decidido_por": decidido_por,
        })
        linhas.append(final)
        original = next(r for r in registros if r["id_registro"] == rid)
        mudancas.extend(_mudancas_do_registro(original, final, origem_inst[rid], explicacao_inst[rid], usa_llm))

    resumo = _resumo(linhas, resultados, comparador)
    chamadas = [r for _, r in resultados if r]
    return Execucao(linhas, mudancas, resumo, chamadas)


def _mudancas_do_registro(original, final, origem_inst, explicacao_inst, usa_llm) -> list[dict[str, str]]:
    """Uma linha por campo que mudou (antes -> depois), com quem decidiu e por quê."""
    rid = original["id_registro"]
    marcas = final["marcas"]
    out = []

    def add(campo, antes, depois, por, motivo):
        out.append({"id_registro": rid, "campo": campo, "antes": antes, "depois": depois,
                    "decidido_por": por, "regra_ou_motivo": motivo})

    inst_depois = final["instituicao_normalizada"]
    if origem_inst == "humano_pendente":
        add("instituicao", original["instituicao"], inst_depois, "humano_pendente", explicacao_inst)
    elif original["instituicao"] != inst_depois:
        add("instituicao", original["instituicao"], inst_depois, origem_inst, explicacao_inst)

    regras_simples = [
        ("cidade", "cidade_normalizada", "caixa e acentos (vocabulario dos proprios dados)"),
        ("nome_contato", "nome_normalizado", "espacos, caixa, titulo separado, 'SOBRENOME, Nome'"),
        ("email", "email_normalizado", "minusculas, sem espacos, sem mailto:, sem pontuacao no fim"),
        ("telefone", "telefone_normalizado", "formato +55DDDNUMERO; ramal em coluna propria"),
        ("atualizado_em", "atualizado_em_iso", "data em ISO (mes/ano vira AAAA-MM)"),
    ]
    for campo, coluna, regra in regras_simples:
        if original[campo] != final[coluna]:
            add(campo, original[campo], final[coluna], "regra", regra)
    if final["titulo"]:
        add("titulo", "", final["titulo"], "regra", "titulo separado do nome sem perde-lo")
    if final["ramal"]:
        add("ramal", "", final["ramal"], "regra", "ramal separado do telefone")
    if final["email_secundario"]:
        add("email_secundario", "", final["email_secundario"], "regra", "dois e-mails no campo: fica o primeiro")
    if original["observacao"] != final["observacao"]:
        add("observacao", original["observacao"], final["observacao"], "regra", "segundo e-mail anexado a observacao")
    if final["duplicado_de"]:
        add("duplicado_de", "", final["duplicado_de"], "llm" if usa_llm else "regra", final["motivo"])
    if marcas:
        por = "humano_pendente" if final["decidido_por"] == "humano_pendente" else "regra"
        add("marcas", "", marcas, por, "avisos: o dado nao foi inventado, so marcado")
    return out


def _resumo(linhas, resultados, comparador) -> dict:
    duplicados = [l for l in linhas if l["duplicado_de"]]
    return {
        "registros_entrada": len(linhas),
        "registros_saida": len(linhas),
        "duplicados_marcados": len(duplicados),
        "duplicados_por_email": sum(1 for l in duplicados if "mesmo e-mail" in l["motivo"]),
        "duplicados_por_nome_e_telefone": sum(1 for l in duplicados if "mesmo e-mail" not in l["motivo"]),
        "duplicados_que_dependem_do_llm": sum(1 for l in duplicados if l["decidido_por"] == "llm"),
        "pendentes_revisao_humana": sum(1 for l in linhas if l["decidido_por"] == "humano_pendente"),
        "modelo": nome_do_modelo() if comparador else "nenhum (--sem-llm)",
        "chamadas_llm": comparador.total_chamadas if comparador else 0,
        "pares_ambiguos": len(resultados),
        "pares": [
            f"{p.instituicao_a} x {p.instituicao_b} ({p.cidade}/{p.uf}) -> "
            + (f"{r.decisao} [{r.tentativas} chamada(s)]" if r else "nao enviado (--sem-llm)")
            for p, r in resultados
        ],
    }


def _linhas_de_resumo(resumo: dict) -> list[dict[str, str]]:
    """O resumo vai no TOPO do relatório como linhas 'RESUMO' (o CSV continua válido)."""
    out = []
    for chave, valor in resumo.items():
        valores = valor if isinstance(valor, list) else [valor]
        for v in valores:
            out.append({"id_registro": "RESUMO", "campo": chave, "antes": "", "depois": str(v),
                        "decidido_por": "", "regra_ou_motivo": ""})
    return out


def imprimir_resumo(resumo: dict) -> None:
    print("=== Higienizador de mailing: resumo ===")
    print(f"Registros: {resumo['registros_entrada']} lidos, {resumo['registros_saida']} gravados (nenhum apagado)")
    print(f"Duplicados marcados: {resumo['duplicados_marcados']} "
          f"(por e-mail: {resumo['duplicados_por_email']}, por nome+telefone: {resumo['duplicados_por_nome_e_telefone']}, "
          f"dependem do LLM: {resumo['duplicados_que_dependem_do_llm']})")
    print(f"Pendentes para revisão humana: {resumo['pendentes_revisao_humana']}")
    print(f"Modelo: {resumo['modelo']}")
    print(f"Chamadas ao LLM: {resumo['chamadas_llm']} para {resumo['pares_ambiguos']} pares:")
    for p in resumo["pares"]:
        print(f"  - {p}")


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # acentos no terminal do Windows
    parser = argparse.ArgumentParser(description="Higieniza o mailing de universidades.")
    parser.add_argument("--sem-llm", action="store_true", help="não chama o Gemini (pares ambíguos vão para humano)")
    args = parser.parse_args(argv)

    load_dotenv(RAIZ / ".env")
    comparador = None if args.sem_llm else ComparadorDeInstituicoes(gerador_gemini())

    registros = ler_csv(ENTRADA)
    execucao = executar(registros, carregar_regras(), data_referencia(), comparador)

    gravar_csv(SAIDA_LIMPO, execucao.linhas, list(registros[0].keys()) + COLUNAS_FINAIS)
    gravar_csv(SAIDA_RELATORIO, _linhas_de_resumo(execucao.resumo) + execucao.mudancas, COLUNAS_RELATORIO)
    with open(SAIDA_CHAMADAS, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"modelo": execucao.resumo["modelo"], "chamadas": [asdict(c) for c in execucao.chamadas]},
                  f, ensure_ascii=False, indent=2)
        f.write("\n")

    imprimir_resumo(execucao.resumo)
    print(f"Saídas: {SAIDA_LIMPO.relative_to(RAIZ)}, {SAIDA_RELATORIO.relative_to(RAIZ)}, {SAIDA_CHAMADAS.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
