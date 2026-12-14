"""Normalização por regras (etapa 2).

Todas as funções deste módulo são PURAS: recebem texto e devolvem texto,
sem ler arquivo, sem rede, sem relógio. Isso garante o determinismo
(rodar duas vezes dá o mesmo resultado) e permite testar sem o Gemini.

Cada função devolve o valor normalizado e uma lista de "marcas":
avisos para o humano (ex.: "sem DDD", "email invalido"). Quando não dá
para consertar sem inventar, a regra MARCA e não inventa.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

# ---------------------------------------------------------------------------
# Utilitários de texto
# ---------------------------------------------------------------------------


def limpar_espacos(texto: str) -> str:
    """Tira espaços das pontas e troca sequências de espaços por um só."""
    return re.sub(r"\s+", " ", texto or "").strip()


def sem_acentos(texto: str) -> str:
    """'Tecnópolis' -> 'Tecnopolis'. Usado só para COMPARAR, nunca para exibir."""
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c))


# Palavras que ficam em minúscula no meio de nomes próprios em português.
PARTICULAS = {"de", "da", "do", "das", "dos", "e"}


def caixa_de_nome(texto: str) -> str:
    """Padroniza a caixa: 'MARIA DA SILVA' -> 'Maria da Silva'.

    Preserva palavras que já são siglas declaradas (ex.: 'FANTEC') só se o
    chamador pedir; aqui tratamos tudo como nome comum.
    """
    palavras = limpar_espacos(texto).split(" ")
    saida = []
    for i, palavra in enumerate(palavras):
        minuscula = palavra.lower()
        if i > 0 and minuscula in PARTICULAS:
            saida.append(minuscula)
        else:
            # capitalize() trata acentos corretamente: 'ARAÚJO' -> 'Araújo'
            saida.append("-".join(p.capitalize() for p in minuscula.split("-")))
    return " ".join(saida)


def construir_vocabulario(textos: list[str]) -> dict[str, str]:
    """Monta, a partir dos PRÓPRIOS dados, um dicionário palavra-sem-acento ->
    grafia com acento. Ex.: 'tecnopolis' -> 'tecnópolis'.

    Serve para devolver o acento a 'NOVA TECNOPOLIS' sem uma lista externa.
    Determinístico: se houver mais de uma grafia acentuada, fica a primeira
    em ordem alfabética.
    """
    candidatos: dict[str, set[str]] = {}
    for texto in textos:
        for palavra in re.findall(r"[^\W\d_]+", texto or ""):
            minuscula = palavra.lower()
            chave = sem_acentos(minuscula)
            if chave != minuscula:  # a palavra tem acento: é uma grafia útil
                candidatos.setdefault(chave, set()).add(minuscula)
    return {chave: sorted(grafias)[0] for chave, grafias in sorted(candidatos.items())}


def restaurar_acentos(texto: str, vocabulario: dict[str, str]) -> str:
    """Troca cada palavra sem acento pela grafia acentuada do vocabulário,
    mantendo a caixa original da primeira letra."""

    def trocar(m: re.Match) -> str:
        palavra = m.group(0)
        acentuada = vocabulario.get(sem_acentos(palavra.lower()))
        if not acentuada:
            return palavra
        if palavra.isupper() and len(palavra) > 1:
            return acentuada.upper()
        if palavra[0].isupper():
            return acentuada.capitalize()
        return acentuada

    return re.sub(r"[^\W\d_]+", trocar, texto)


# ---------------------------------------------------------------------------
# E-mail
# ---------------------------------------------------------------------------

# Formato aceito: algo@dominio.tld (pelo menos um ponto depois do @).
RE_EMAIL_VALIDO = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+$")


@dataclass
class ResultadoEmail:
    email: str  # e-mail principal normalizado ('' se vazio)
    secundario: str  # segundo e-mail do campo, se havia
    marcas: list[str] = field(default_factory=list)


def _limpar_um_email(parte: str) -> str:
    parte = parte.strip().lower()
    if parte.startswith("mailto:"):
        parte = parte[len("mailto:"):]
    parte = re.sub(r"\s+", "", parte)  # e-mail não tem espaço
    return parte.rstrip(".;,")  # tira pontuação colada no fim


def normalizar_email(
    bruto: str,
    partes_genericas: set[str] | None = None,
    dominios_pessoais: set[str] | None = None,
) -> ResultadoEmail:
    """Minúsculas, sem espaços, sem 'mailto:', sem '.'/';' no fim.
    Dois e-mails no campo: fica o primeiro, o segundo vai em 'secundario'.
    Inválido: MARCA e não corrige (corrigir seria inventar)."""
    partes_genericas = partes_genericas or set()
    dominios_pessoais = dominios_pessoais or set()

    # Separa por ';' ',' ou espaço ENTRE dois endereços.
    pedacos = [_limpar_um_email(p) for p in re.split(r"[;,]|\s+(?=\S+@)", bruto or "")]
    pedacos = [p for p in pedacos if p]
    if not pedacos:
        return ResultadoEmail("", "", ["email vazio"])

    principal, secundario = pedacos[0], (pedacos[1] if len(pedacos) > 1 else "")
    marcas: list[str] = []
    if secundario:
        marcas.append("dois emails no campo")
    if len(pedacos) > 2:
        marcas.append("mais de dois emails no campo")

    if not RE_EMAIL_VALIDO.match(principal):
        marcas.append("email invalido")
    else:
        local, dominio = principal.split("@")
        if local in partes_genericas:
            marcas.append("email generico")
        if dominio in dominios_pessoais:
            marcas.append("email pessoal")
    return ResultadoEmail(principal, secundario, marcas)


def dominio_do_email(email: str) -> str:
    """'ana@fantec.edu.exemplo' -> 'fantec.edu.exemplo' ('' se não der)."""
    if email.count("@") != 1:
        return ""
    return email.split("@")[1]


# ---------------------------------------------------------------------------
# Telefone
# ---------------------------------------------------------------------------


@dataclass
class ResultadoTelefone:
    telefone: str  # '+55DDDNUMERO', ou o original se não deu para normalizar
    ramal: str
    marcas: list[str] = field(default_factory=list)


RE_RAMAL = re.compile(r"\s*(?:ramal|r\.|ext\.?)\s*(\d+)\s*$", re.IGNORECASE)


def normalizar_telefone(bruto: str) -> ResultadoTelefone:
    """Converte para '+55DDDNUMERO'. Os DDDs são fictícios: NÃO validamos
    contra a lista da Anatel; só contamos dígitos.

    - 10 ou 11 dígitos (depois de tirar +55 / 0xx): tem DDD -> normaliza.
    - 8 ou 9 dígitos: sem DDD -> fica como está + marca 'sem DDD'.
    - qualquer outra coisa: fica como está + marca 'telefone invalido'.
    """
    texto = limpar_espacos(bruto)
    if not texto:
        return ResultadoTelefone("", "", ["telefone vazio"])

    # 1) Ramal vai para coluna própria.
    ramal = ""
    m = RE_RAMAL.search(texto)
    if m:
        ramal = m.group(1)
        texto = texto[: m.start()].strip()

    # 2) Prefixos de discagem: '+55' (país) e '0xx' / '0' (operadora).
    digitos = re.sub(r"\D", "", texto)
    if texto.startswith("+55") and len(digitos) in (12, 13):
        digitos = digitos[2:]
    elif texto.lower().startswith("0xx") or (digitos.startswith("0") and len(digitos) in (11, 12)):
        digitos = digitos[1:]

    # 3) Decide pela quantidade de dígitos.
    if len(digitos) in (10, 11):
        return ResultadoTelefone("+55" + digitos, ramal, [])
    if len(digitos) in (8, 9):
        return ResultadoTelefone(texto, ramal, ["sem DDD"])
    return ResultadoTelefone(texto, ramal, ["telefone invalido"])


# ---------------------------------------------------------------------------
# Nome do contato
# ---------------------------------------------------------------------------


@dataclass
class ResultadoNome:
    nome: str
    titulo: str
    marcas: list[str] = field(default_factory=list)


# Títulos no início do nome: 'Prof.', 'Profa.', 'Dr.', 'Dra.', em sequência.
RE_TITULO = re.compile(r"^((?:(?:prof|profa|dr|dra)\.?\s+)+)", re.IGNORECASE)
GRAFIA_TITULO = {"prof": "Prof.", "profa": "Profa.", "dr": "Dr.", "dra": "Dra."}


def normalizar_nome(bruto: str) -> ResultadoNome:
    """Tira espaços extras, separa o título sem perdê-lo, trata
    'SOBRENOME, Nome' e padroniza a caixa."""
    texto = limpar_espacos(bruto)
    if not texto:
        return ResultadoNome("", "", ["nome vazio"])

    # 1) Título no começo ('Profa. Dra. Bruna Dias' -> título 'Profa. Dra.').
    titulo = ""
    m = RE_TITULO.match(texto)
    if m:
        palavras = m.group(1).replace(".", " ").split()
        titulo = " ".join(GRAFIA_TITULO[p.lower()] for p in palavras)
        texto = texto[m.end():].strip()

    # 2) 'SOBRENOME, Nome' -> 'Nome SOBRENOME' (só com exatamente uma vírgula).
    marcas: list[str] = []
    if texto.count(",") == 1:
        sobrenome, nome = (p.strip() for p in texto.split(","))
        texto = f"{nome} {sobrenome}"
        marcas.append("nome invertido corrigido")

    nome = caixa_de_nome(texto)
    if len(nome.split()) < 2:
        marcas.append("nome incompleto")
    return ResultadoNome(nome, titulo, marcas)


# ---------------------------------------------------------------------------
# Instituição
# ---------------------------------------------------------------------------


def expandir_abreviacoes(texto: str, abreviacoes: list[tuple[str, str]]) -> str:
    """'Univ. Fed. de X' -> 'universidade federal de X'. A lista vem de
    regras/abreviacoes.csv, já ordenada da mais longa para a mais curta
    ('centro univ.' antes de 'univ.')."""
    saida = texto.lower()
    for abrev, extenso in abreviacoes:
        saida = re.sub(r"(?<![\w])" + re.escape(abrev) + r"(?=\s|$)", extenso, saida)
    return limpar_espacos(saida)


def chave_de_comparacao(texto: str) -> str:
    """Forma 'achatada' para COMPARAR nomes: sem acento, minúscula, sem
    partículas (de/da/do...) e sem pontuação.
    'Universidade de Ribeirão Celeste' e 'Universidade Ribeirao Celeste'
    viram a mesma chave. Nunca é exibida."""
    palavras = re.findall(r"[a-z0-9]+", sem_acentos(texto.lower()))
    return " ".join(p for p in palavras if p not in PARTICULAS)


@dataclass
class ResultadoInstituicao:
    nome: str  # nome normalizado para exibir
    sigla: str  # sigla da tabela, se a regra reconheceu ('' se não)
    chave: str  # chave de comparação (usada na etapa 3)
    marcas: list[str] = field(default_factory=list)


def normalizar_instituicao(
    bruto: str,
    cidade: str,
    siglas: dict[str, str],
    abreviacoes: list[tuple[str, str]],
    vocabulario: dict[str, str],
) -> ResultadoInstituicao:
    """Normaliza o NOME da instituição. Não decide se dois nomes diferentes
    são a mesma instituição: isso é na etapa 3 (regras) e 5 (LLM).

    siglas: {'UFNT': 'Universidade Federal de Nova Tecnópolis', ...}
    """
    texto = limpar_espacos(bruto)
    if not texto:
        return ResultadoInstituicao("", "", "", ["instituicao vazia"])

    # 1) Tira 'Campus X' / '- Campus X' (o campus não muda a instituição).
    texto = re.sub(r"\s*[-–,]?\s*\bcampus\b.*$", "", texto, flags=re.IGNORECASE).strip()

    # 2) Sigla pura ('UFNT', 'UniBrisa') ou sigla + nome da própria cidade
    #    ('FANTEC Nova Tecnópolis'). Regra estreita de propósito: NÃO usamos
    #    "contém o nome da cidade" para juntar instituições.
    siglas_upper = {s.upper(): s for s in siglas}
    candidata = texto.upper()
    cidade_upper = sem_acentos(limpar_espacos(cidade).upper())
    if cidade_upper and sem_acentos(candidata).endswith(" " + cidade_upper):
        sem_cidade = candidata[: -(len(cidade_upper) + 1)].strip()
        if sem_cidade in siglas_upper:
            candidata = sem_cidade
    if candidata in siglas_upper:
        sigla = siglas_upper[candidata]
        nome = siglas[sigla]
        return ResultadoInstituicao(nome, sigla, chave_de_comparacao(nome), ["sigla expandida"])

    # 3) Expande abreviações, padroniza caixa e devolve acentos.
    expandido = expandir_abreviacoes(texto, abreviacoes)
    nome = restaurar_acentos(caixa_de_nome(expandido), vocabulario)
    chave = chave_de_comparacao(nome)

    # 4) Se a chave bate com o nome completo de uma sigla, usa a grafia oficial.
    for sigla in sorted(siglas):
        if chave_de_comparacao(siglas[sigla]) == chave:
            return ResultadoInstituicao(siglas[sigla], sigla, chave, [])
    return ResultadoInstituicao(nome, "", chave, [])


# ---------------------------------------------------------------------------
# Cidade
# ---------------------------------------------------------------------------


def normalizar_cidade(bruto: str, vocabulario: dict[str, str]) -> str:
    """'MONTE TOPAZIO' -> 'Monte Topázio'."""
    return restaurar_acentos(caixa_de_nome(bruto), vocabulario)


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

MESES = {
    "jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
    "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12,
}


@dataclass
class ResultadoData:
    iso: str  # 'AAAA-MM-DD', 'AAAA-MM' (parcial) ou '' (não deu)
    marcas: list[str] = field(default_factory=list)


def normalizar_data(bruto: str, referencia: date) -> ResultadoData:
    """Converte para ISO quando possível. Data só com mês e ano vira
    'AAAA-MM' (ISO 8601 parcial): NÃO inventamos o dia.

    'referencia' é a DATA_REFERENCIA (o "hoje" fixo do projeto), usada
    para marcar datas no futuro. Nunca usamos date.today().
    """
    texto = limpar_espacos(bruto).lower()
    if not texto:
        return ResultadoData("", ["data vazia"])

    dia = None
    if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", texto):
        ano, mes, dia = int(m[1]), int(m[2]), int(m[3])
    elif m := re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", texto):
        dia, mes, ano = int(m[1]), int(m[2]), int(m[3])
    elif m := re.fullmatch(r"(\d{2})/(\d{4})", texto):
        mes, ano = int(m[1]), int(m[2])
    elif (m := re.fullmatch(r"([a-zç]{3})/(\d{4})", texto)) and m[1] in MESES:
        mes, ano = MESES[m[1]], int(m[2])
    else:
        return ResultadoData("", ["data invalida"])

    try:
        completa = date(ano, mes, dia or 1)  # valida (ex.: 31/02 falha)
    except ValueError:
        return ResultadoData("", ["data invalida"])

    marcas = []
    if dia is None:
        iso = f"{ano:04d}-{mes:02d}"
        marcas.append("data parcial (sem dia)")
    else:
        iso = completa.isoformat()
    if completa > referencia:
        marcas.append("data no futuro")
    return ResultadoData(iso, marcas)
