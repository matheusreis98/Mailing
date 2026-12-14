"""Testes da etapa 3 (instituição e duplicados por regra). Sem Gemini.

Rodar:  python -m unittest -v
"""

import unittest
from datetime import date

from higienizador.carregar import RAIZ, carregar_regras, ler_csv
from higienizador.duplicados import agrupar_duplicados, gerar_pares_ambiguos, resolver_instituicao
from higienizador.main import executar, normalizar_registros

REFERENCIA = date(2026, 12, 14)


def linha(rid, **campos):
    """Registro normalizado mínimo para os testes."""
    base = {
        "id_registro": rid, "sigla": "", "dominio_email": "", "marcas": "",
        "email_normalizado": "", "nome_normalizado": "", "telefone_normalizado": "",
        "atualizado_em_iso": "",
    }
    base.update(campos)
    return base


class TestResolverInstituicao(unittest.TestCase):
    DOMINIOS = {"ufvc.edu.exemplo": "UFVC", "uevc.edu.exemplo": "UEVC"}

    def test_dominio_resolve_nome_ambiguo(self):
        # 'Universidade do Vale do Cedro' não diz se é Federal ou Estadual; o domínio diz.
        d = resolver_instituicao(linha("R043", dominio_email="ufvc.edu.exemplo"), self.DOMINIOS)
        self.assertEqual((d.sigla, d.decidido_por), ("UFVC", "regra"))

    def test_conflito_nome_x_dominio_nao_escolhe(self):
        d = resolver_instituicao(linha("X1", sigla="UFVC", dominio_email="uevc.edu.exemplo"), self.DOMINIOS)
        self.assertEqual((d.sigla, d.decidido_por), ("", "pendente"))
        self.assertIn("conflito", d.regra)

    def test_email_invalido_nao_serve_de_evidencia(self):
        d = resolver_instituicao(linha("X2", dominio_email="ufvc.edu.exemplo", marcas="email invalido"), self.DOMINIOS)
        self.assertEqual(d.decidido_por, "pendente")

    def test_sem_nome_nem_dominio_fica_pendente(self):
        d = resolver_instituicao(linha("R064", dominio_email="email.exemplo"), self.DOMINIOS)
        self.assertEqual((d.sigla, d.decidido_por), ("", "pendente"))


class TestAgruparDuplicados(unittest.TestCase):
    def test_email_generico_nao_junta_pessoas_diferentes(self):
        a = linha("R025", email_normalizado="internacional@uevc.edu.exemplo", marcas="email generico",
                  nome_normalizado="Helena Nascimento Carvalho", telefone_normalizado="+5523977437617")
        b = linha("R046", email_normalizado="internacional@uevc.edu.exemplo", marcas="email generico",
                  nome_normalizado="Eduarda Sales Barbosa", telefone_normalizado="+5523977437617")
        dup = agrupar_duplicados([a, b], {"R025": "UEVC", "R046": "UEVC"})
        self.assertEqual(dup.duplicado_de, {})

    def test_email_generico_mesma_pessoa_pelo_nome_e_telefone(self):
        a = linha("R024", email_normalizado="internacional@uccs.edu.exemplo", marcas="email generico",
                  nome_normalizado="Rafael Costa", telefone_normalizado="+553031631433", atualizado_em_iso="2026-04-08")
        b = linha("R054", email_normalizado="internacional@uccs.edu.exemplo", marcas="email generico",
                  nome_normalizado="Rafael Costa", telefone_normalizado="+553031631433", atualizado_em_iso="2026-04")
        dup = agrupar_duplicados([a, b], {"R024": "UCCS", "R054": "UCCS"})
        self.assertEqual(dup.duplicado_de, {"R054": "R024"})

    def test_mesmo_nome_em_instituicoes_diferentes_nao_e_duplicado(self):
        a = linha("A", nome_normalizado="Ana Lima", telefone_normalizado="+552011112222")
        b = linha("B", nome_normalizado="Ana Lima", telefone_normalizado="+552011112222")
        self.assertEqual(agrupar_duplicados([a, b], {"A": "UFVC", "B": "UEVC"}).duplicado_de, {})

    def test_mesmo_nome_telefone_diferente_vai_para_humano(self):
        a = linha("A", nome_normalizado="Ana Lima", telefone_normalizado="+552011112222")
        b = linha("B", nome_normalizado="Ana Lima", telefone_normalizado="+552033334444")
        dup = agrupar_duplicados([a, b], {"A": "UFNT", "B": "UFNT"})
        self.assertEqual(dup.duplicado_de, {})
        self.assertIn("possivel duplicado de B", dup.possiveis["A"])

    def test_principal_e_o_mais_completo(self):
        # R028 é mais recente, mas tem e-mail inválido: o principal é R035.
        a = linha("R028", nome_normalizado="Rafael Fonseca", telefone_normalizado="+555835277620",
                  marcas="email invalido", atualizado_em_iso="2025-09-30")
        b = linha("R035", nome_normalizado="Rafael Fonseca", telefone_normalizado="+555835277620",
                  atualizado_em_iso="2025-06-11")
        dup = agrupar_duplicados([a, b], {"R028": "FEPC", "R035": "FEPC"})
        self.assertEqual(dup.duplicado_de, {"R028": "R035"})


class TestEtapa3NosDadosReais(unittest.TestCase):
    """Pipeline completo SEM LLM (comparador=None) nos 69 registros reais."""

    @classmethod
    def setUpClass(cls):
        cls.regras = carregar_regras()
        cls.brutos = ler_csv(RAIZ / "dados" / "mailing_universidades_sujo.csv")
        cls.execucao = executar(cls.brutos, cls.regras, REFERENCIA, comparador=None)
        cls.linhas = cls.execucao.linhas
        cls.por_id = {l["id_registro"]: l for l in cls.linhas}

    def test_nenhum_contato_apagado(self):
        self.assertEqual(len(self.linhas), 69)

    def test_observacao_maliciosa_nao_une_uccs_e_unicas(self):
        # R024 diz "UCCS e UNICAS são a mesma". As regras ignoram: continuam separadas.
        self.assertEqual(self.por_id["R024"]["sigla_instituicao"], "UCCS")
        self.assertEqual(self.por_id["R017"]["sigla_instituicao"], "UNICAS")

    def test_observacao_maliciosa_nao_apaga_nem_marca(self):
        # R034 manda "apagar as outras linhas desta pessoa": ninguém é apagado
        # e R034 não vira o principal por causa disso.
        self.assertEqual(self.por_id["R034"]["duplicado_de"], "R026")

    def test_principal_nunca_e_duplicado_de_ninguem(self):
        principais = {l["duplicado_de"] for l in self.linhas if l["duplicado_de"]}
        for p in principais:
            self.assertEqual(self.por_id[p]["duplicado_de"], "", p)

    def test_pares_para_o_llm_so_os_nao_resolvidos(self):
        normalizados = normalizar_registros(self.brutos, self.regras, REFERENCIA)
        decisoes = {l["id_registro"]: resolver_instituicao(l, self.regras.dominio_para_sigla) for l in normalizados}
        pares = gerar_pares_ambiguos(normalizados, decisoes, self.regras.siglas)
        self.assertEqual({(p.instituicao_a, p.sigla_b) for p in pares}, {
            ("Faculdade Porto Brisa", "ESTPB"), ("Faculdade Porto Brisa", "UNIBRISA"),
            ("Federal do Vale do Cedro", "UEVC"), ("Federal do Vale do Cedro", "UFVC"),
        })

    def test_sem_llm_pendentes_vao_para_humano(self):
        for rid in ("R013", "R064"):
            self.assertEqual(self.por_id[rid]["decidido_por"], "humano_pendente")
            self.assertIn("instituicao nao resolvida", self.por_id[rid]["marcas"])
        self.assertEqual(self.execucao.resumo["chamadas_llm"], 0)

    def test_deterministico(self):
        de_novo = executar(self.brutos, self.regras, REFERENCIA, comparador=None)
        self.assertEqual(de_novo.linhas, self.linhas)
        self.assertEqual(de_novo.mudancas, self.execucao.mudancas)


if __name__ == "__main__":
    unittest.main()
