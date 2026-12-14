"""Etapa 3: instituição de cada registro e duplicados, SÓ POR REGRAS.

Ordem do raciocínio:
1. Resolver a instituição de cada registro (sigla na tabela regras/siglas.csv).
   - Regra 1: o nome normalizado já bateu com uma sigla (etapa 2).
   - Regra 2: o domínio do e-mail institucional é de uma instituição conhecida.
   - Se as duas regras discordam, NÃO escolhemos: vira caso para revisão.
   - Se nenhuma regra resolve, o registro gera PARES para o LLM (etapa 5):
     o nome dele contra cada instituição conhecida da mesma cidade/UF.
2. Agrupar contatos duplicados DENTRO da mesma instituição.
   - Mesmo e-mail (válido e não genérico)          -> duplicado.
   - Mesmo nome + mesmo telefone                   -> duplicado.
   - Mesmo nome, telefone diferente/ausente        -> POSSÍVEL duplicado (humano).
   - Nome incompleto ('Gustavo') = 1º nome de outro -> POSSÍVEL duplicado (humano).
   E-mail genérico (internacional@...) nunca prova que é a mesma pessoa.

A coluna 'observacao' não é lida por nenhuma regra daqui: ela é dado, não ordem.
Funções puras: mesma entrada, mesma saída, sempre na mesma ordem.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from higienizador.normalizar import sem_acentos

# ---------------------------------------------------------------------------
# 1. Instituição de cada registro
# ---------------------------------------------------------------------------


@dataclass
class DecisaoInstituicao:
    id_registro: str
    sigla: str  # '' se as regras não decidiram
    decidido_por: str  # 'regra' | 'pendente'
    regra: str  # qual regra decidiu, ou por que não decidiu


def resolver_instituicao(linha: dict[str, str], dominio_para_sigla: dict[str, str]) -> DecisaoInstituicao:
    """Decide a instituição de UM registro usando só regras.

    'linha' é um registro já normalizado (saída da etapa 2)."""
    rid = linha["id_registro"]
    pelo_nome = linha["sigla"]
    # O domínio só vale como evidência se o e-mail for válido e institucional
    # (domínio pessoal como 'email.exemplo' não está na tabela, então não conta).
    pelo_dominio = "" if "email invalido" in linha["marcas"] else dominio_para_sigla.get(linha["dominio_email"], "")

    if pelo_nome and pelo_dominio and pelo_nome != pelo_dominio:
        return DecisaoInstituicao(rid, "", "pendente",
                                  f"conflito: nome indica {pelo_nome}, dominio indica {pelo_dominio}")
    if pelo_nome:
        regra = "nome normalizado = nome da tabela de siglas"
        if pelo_dominio:
            regra += " (dominio confirma)"
        return DecisaoInstituicao(rid, pelo_nome, "regra", regra)
    if pelo_dominio:
        return DecisaoInstituicao(rid, pelo_dominio, "regra",
                                  f"dominio do e-mail {linha['dominio_email']} pertence a {pelo_dominio}")
    return DecisaoInstituicao(rid, "", "pendente", "nem o nome nem o dominio identificam a instituicao")


# ---------------------------------------------------------------------------
# 2. Pares de instituição que as regras não decidem (vão para o LLM)
# ---------------------------------------------------------------------------


@dataclass
class ParAmbiguo:
    """Um par de NOMES de instituição para o LLM comparar.
    Só leva o que pode ir ao modelo: nomes, cidade, UF. Nada de pessoa."""

    instituicao_a: str  # nome como ficou no registro (normalizado)
    instituicao_b: str  # nome completo de uma instituição conhecida
    sigla_b: str
    cidade: str
    uf: str
    registros: list[str] = field(default_factory=list)  # ids afetados (não vão ao LLM)


def _cidade_chave(cidade: str, uf: str) -> tuple[str, str]:
    return sem_acentos(cidade).lower().strip(), uf.upper().strip()


def gerar_pares_ambiguos(
    linhas: list[dict[str, str]],
    decisoes: dict[str, DecisaoInstituicao],
    siglas: dict[str, str],
) -> list[ParAmbiguo]:
    """Para cada registro pendente, cria um par (nome do registro x instituição
    conhecida) para CADA instituição já identificada na mesma cidade/UF.

    Pares iguais de registros diferentes são juntados: o LLM é chamado uma
    vez por par de nomes, não uma vez por registro.
    """
    # Instituições conhecidas em cada cidade, a partir dos registros resolvidos.
    por_cidade: dict[tuple[str, str], set[str]] = {}
    for linha in linhas:
        d = decisoes[linha["id_registro"]]
        if d.sigla:
            por_cidade.setdefault(_cidade_chave(linha["cidade_normalizada"], linha["uf"]), set()).add(d.sigla)

    pares: dict[tuple[str, str], ParAmbiguo] = {}
    for linha in linhas:
        d = decisoes[linha["id_registro"]]
        if d.sigla:
            continue
        candidatas = sorted(por_cidade.get(_cidade_chave(linha["cidade_normalizada"], linha["uf"]), set()))
        for sigla in candidatas:
            chave = (linha["instituicao_normalizada"], sigla)
            if chave not in pares:
                pares[chave] = ParAmbiguo(
                    instituicao_a=linha["instituicao_normalizada"],
                    instituicao_b=siglas[sigla],
                    sigla_b=sigla,
                    cidade=linha["cidade_normalizada"],
                    uf=linha["uf"].upper(),
                )
            pares[chave].registros.append(linha["id_registro"])
    return [pares[k] for k in sorted(pares)]


# ---------------------------------------------------------------------------
# 3. Duplicados de pessoa
# ---------------------------------------------------------------------------


def chave_nome(nome: str) -> str:
    """Nome para comparação: sem acento, minúsculo."""
    return sem_acentos(nome).lower().strip()


def _email_serve_de_prova(linha: dict[str, str]) -> bool:
    marcas = linha["marcas"]
    return bool(linha["email_normalizado"]) and "email invalido" not in marcas and "email generico" not in marcas



def _completude(linha: dict[str, str]) -> int:
    """Quantos dados de contato úteis o registro tem (0 a 2):
    e-mail válido e telefone com DDD."""
    marcas = set(m.strip() for m in linha["marcas"].split(";"))
    email_ok = not ({"email invalido", "email vazio"} & marcas)
    telefone_ok = not ({"sem DDD", "telefone vazio", "telefone invalido"} & marcas)
    return int(email_ok) + int(telefone_ok)


def _chave_ordem_principal(linha: dict[str, str]) -> tuple:
    """Quem fica como principal (o maior nesta ordem):
    1) o mais completo (e-mail válido e telefone com DDD);
    2) depois o atualizado_em mais recente (vazio conta como o mais antigo;
       data parcial '2025-02' fica antes das datas completas do mesmo mês);
    3) empate -> menor id_registro."""
    return (_completude(linha), linha["atualizado_em_iso"], _negar_id(linha["id_registro"]))


def _negar_id(rid: str) -> int:
    return -int(rid[1:])  # 'R007' -> -7: no max(), o menor id ganha o empate


@dataclass
class Duplicados:
    duplicado_de: dict[str, str]  # id -> id do principal
    motivo: dict[str, str]  # id -> motivo (para os marcados como duplicado)
    possiveis: dict[str, str]  # id -> texto 'possivel duplicado de RXXX (...)'


class _Conjuntos:
    """Union-find: junta registros em grupos ('se A=B e B=C, então A=C')."""

    def __init__(self, ids):
        self.pai = {i: i for i in ids}

    def raiz(self, i):
        while self.pai[i] != i:
            i = self.pai[i]
        return i

    def unir(self, a, b):
        ra, rb = self.raiz(a), self.raiz(b)
        if ra != rb:
            self.pai[max(ra, rb)] = min(ra, rb)  # determinístico


def agrupar_duplicados(linhas: list[dict[str, str]], sigla_por_id: dict[str, str]) -> Duplicados:
    """Marca duplicados de pessoa. 'sigla_por_id' traz a instituição decidida
    (registros com instituição pendente só se juntam por e-mail)."""
    linhas = sorted(linhas, key=lambda l: l["id_registro"])
    por_id = {l["id_registro"]: l for l in linhas}
    conjuntos = _Conjuntos(por_id)
    arestas: dict[str, list[str]] = {i: [] for i in por_id}  # motivos por registro
    possiveis: dict[str, list[tuple[str, str]]] = {i: [] for i in por_id}  # id -> [(outro, motivo)]

    def ligar(a: str, b: str, motivo: str) -> None:
        conjuntos.unir(a, b)
        arestas[a].append(f"{motivo} ({b})")
        arestas[b].append(f"{motivo} ({a})")

    for i, a in enumerate(linhas):
        for b in linhas[i + 1:]:
            ida, idb = a["id_registro"], b["id_registro"]
            # Regra A: mesmo e-mail pessoal ou institucional (não genérico).
            if _email_serve_de_prova(a) and a["email_normalizado"] == b["email_normalizado"]:
                ligar(ida, idb, "mesmo e-mail")
                continue
            # As regras de nome só valem dentro da MESMA instituição decidida.
            sa, sb = sigla_por_id.get(ida, ""), sigla_por_id.get(idb, "")
            if not sa or sa != sb:
                continue
            na, nb = chave_nome(a["nome_normalizado"]), chave_nome(b["nome_normalizado"])
            if not na or not nb:
                continue
            if na == nb:
                if a["telefone_normalizado"] and a["telefone_normalizado"] == b["telefone_normalizado"]:
                    ligar(ida, idb, "mesmo nome, mesma instituicao e mesmo telefone")
                else:
                    possiveis[ida].append((idb, "mesmo nome e instituicao, telefone diferente"))
                    possiveis[idb].append((ida, "mesmo nome e instituicao, telefone diferente"))
            elif _nome_incompleto_compativel(na, nb):
                possiveis[ida].append((idb, "nome incompleto compativel, mesma instituicao"))
                possiveis[idb].append((ida, "nome incompleto compativel, mesma instituicao"))

    # Para cada grupo, escolhe o principal e marca os demais.
    grupos: dict[str, list[str]] = {}
    for rid in por_id:
        grupos.setdefault(conjuntos.raiz(rid), []).append(rid)
    duplicado_de, motivo = {}, {}
    for membros in grupos.values():
        if len(membros) < 2:
            continue
        principal = max(membros, key=lambda r: _chave_ordem_principal(por_id[r]))
        for rid in membros:
            if rid != principal:
                duplicado_de[rid] = principal
                motivo[rid] = "; ".join(arestas[rid])

    # Possível duplicado de quem já é duplicado de alguém do mesmo grupo não interessa.
    textos_possiveis = {}
    for rid, lista in possiveis.items():
        uteis = [f"possivel duplicado de {outro} ({m})" for outro, m in lista
                 if conjuntos.raiz(outro) != conjuntos.raiz(rid)]
        if uteis:
            textos_possiveis[rid] = "; ".join(uteis)
    return Duplicados(duplicado_de, motivo, textos_possiveis)


def _nome_incompleto_compativel(na: str, nb: str) -> bool:
    """'gustavo' x 'gustavo duarte': um nome tem 1 palavra e é o primeiro nome do outro."""
    pa, pb = na.split(), nb.split()
    if len(pa) == 1 and len(pb) > 1:
        return pb[0] == pa[0]
    if len(pb) == 1 and len(pa) > 1:
        return pa[0] == pb[0]
    return False
