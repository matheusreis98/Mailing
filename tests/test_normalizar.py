"""Testes das regras de normalização. NENHUM teste chama o Gemini.

Rodar:  python -m unittest -v
"""

import unittest
from datetime import date

from higienizador.carregar import RAIZ, carregar_regras, ler_csv
from higienizador.main import normalizar_registros
from higienizador.normalizar import (
    construir_vocabulario,
    normalizar_data,
    normalizar_email,
    normalizar_instituicao,
    normalizar_nome,
    normalizar_telefone,
)

REFERENCIA = date(2026, 12, 14)
GENERICOS = {"internacional", "secretaria"}
PESSOAIS = {"email.exemplo"}


class TestEmail(unittest.TestCase):
    def email(self, bruto):
        return normalizar_email(bruto, GENERICOS, PESSOAIS)

    def test_limpa_espacos_caixa_mailto_e_pontuacao(self):
        self.assertEqual(self.email("  rafaela.monteiro@estpb.edu.exemplo ").email, "rafaela.monteiro@estpb.edu.exemplo")
        self.assertEqual(self.email("Bruna.dias@UFVC.EDU.EXEMPLO").email, "bruna.dias@ufvc.edu.exemplo")
        self.assertEqual(self.email("mailto:clara.araujo@ufpd.edu.exemplo").email, "clara.araujo@ufpd.edu.exemplo")
        self.assertEqual(self.email("yasmin.duarte@uccs.edu.exemplo.").email, "yasmin.duarte@uccs.edu.exemplo")
        self.assertEqual(self.email("henrique.martins@istvs.edu.exemplo;").email, "henrique.martins@istvs.edu.exemplo")

    def test_dois_emails_fica_o_primeiro(self):
        r = self.email("lucas.macedo@uniceleste.edu.exemplo; secretaria@uniceleste.edu.exemplo")
        self.assertEqual(r.email, "lucas.macedo@uniceleste.edu.exemplo")
        self.assertEqual(r.secundario, "secretaria@uniceleste.edu.exemplo")
        self.assertIn("dois emails no campo", r.marcas)

    def test_invalido_e_marcado_e_nao_corrigido(self):
        r = self.email("rafael.fonseca@@fepc.edu.exemplo")
        self.assertEqual(r.email, "rafael.fonseca@@fepc.edu.exemplo")  # não inventa a correção
        self.assertIn("email invalido", r.marcas)
        self.assertIn("email invalido", self.email("rodrigo.toledo@ufpd").marcas)

    def test_vazio_generico_e_pessoal(self):
        self.assertIn("email vazio", self.email("").marcas)
        self.assertIn("email generico", self.email("INTERNACIONAL@UEVC.EDU.EXEMPLO").marcas)
        self.assertIn("email pessoal", self.email("murilo.moura@email.exemplo").marcas)


class TestTelefone(unittest.TestCase):
    def test_todos_os_formatos_com_ddd(self):
        casos = {
            "(20) 3456-7890": "+552034567890",
            "20 34567890": "+552034567890",
            "+55 20 3456 7890": "+552034567890",
            "+55 (23) 97743-7617": "+5523977437617",
            "0xx20 3456-7890": "+552034567890",
            "0xx57 98866-4563": "+5557988664563",
            "20-3157-7008": "+552031577008",
            "2599246-6290": "+5525992466290",  # DDD grudado no número
            "203515-5241": "+552035155241",
        }
        for bruto, esperado in casos.items():
            with self.subTest(bruto=bruto):
                r = normalizar_telefone(bruto)
                self.assertEqual(r.telefone, esperado)
                self.assertEqual(r.marcas, [])

    def test_ddd_ficticio_nao_e_rejeitado(self):
        # DDD 70 não existe na Anatel, mas é válido no projeto.
        self.assertEqual(normalizar_telefone("+55 70 3808 5630").telefone, "+557038085630")

    def test_ramal_vai_para_coluna_propria(self):
        r = normalizar_telefone("(23) 99156-1636 ramal 236")
        self.assertEqual((r.telefone, r.ramal), ("+5523991561636", "236"))

    def test_sem_ddd_fica_como_esta(self):
        r = normalizar_telefone("98667-2111")
        self.assertEqual(r.telefone, "98667-2111")
        self.assertEqual(r.marcas, ["sem DDD"])

    def test_vazio_e_invalido(self):
        self.assertEqual(normalizar_telefone("").marcas, ["telefone vazio"])
        self.assertEqual(normalizar_telefone("123").marcas, ["telefone invalido"])


class TestNome(unittest.TestCase):
    def test_espacos_e_caixa(self):
        self.assertEqual(normalizar_nome("  Rafael  Lima  Carvalho ").nome, "Rafael Lima Carvalho")
        self.assertEqual(normalizar_nome("CLARA ROCHA ARAÚJO").nome, "Clara Rocha Araújo")
        self.assertEqual(normalizar_nome("rafaela costa monteiro").nome, "Rafaela Costa Monteiro")

    def test_sobrenome_virgula_nome(self):
        r = normalizar_nome("CARVALHO, Helena Nascimento")
        self.assertEqual(r.nome, "Helena Nascimento Carvalho")
        self.assertIn("nome invertido corrigido", r.marcas)

    def test_titulo_separado_sem_perder(self):
        r = normalizar_nome("Profa. Dra. Bruna Dias")
        self.assertEqual((r.titulo, r.nome), ("Profa. Dra.", "Bruna Dias"))
        r = normalizar_nome("Prof. Dr. Murilo Moura")
        self.assertEqual((r.titulo, r.nome), ("Prof. Dr.", "Murilo Moura"))

    def test_particulas_minusculas(self):
        self.assertEqual(normalizar_nome("MARIA DA SILVA").nome, "Maria da Silva")

    def test_nome_incompleto_e_marcado(self):
        self.assertIn("nome incompleto", normalizar_nome("Gustavo").marcas)


class TestInstituicao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.regras = carregar_regras()
        cls.vocab = construir_vocabulario(["Nova Tecnópolis", "Monte Topázio", "Ciências", "Universitário"])

    def inst(self, bruto, cidade):
        return normalizar_instituicao(bruto, cidade, self.regras.siglas, self.regras.abreviacoes, self.vocab)

    def test_sigla_e_expandida(self):
        r = self.inst("UFNT", "Nova Tecnópolis")
        self.assertEqual((r.nome, r.sigla), ("Universidade Federal de Nova Tecnópolis", "UFNT"))

    def test_sigla_mais_nome_da_cidade(self):
        self.assertEqual(self.inst("FANTEC Nova Tecnópolis", "Nova Tecnópolis").sigla, "FANTEC")

    def test_abreviacoes_caixa_e_acentos(self):
        self.assertEqual(self.inst("Univ. Fed. de Nova Tecnópolis", "Nova Tecnópolis").sigla, "UFNT")
        self.assertEqual(self.inst("universidade federal de nova tecnopolis", "Nova Tecnópolis").nome,
                         "Universidade Federal de Nova Tecnópolis")
        self.assertEqual(self.inst("Univ. Estadual de Monte Topazio", "Monte Topázio").sigla, "UEMT")
        self.assertEqual(self.inst("Centro Univ. Porto Brisa", "Porto Brisa").sigla, "UNIBRISA")

    def test_campus_e_removido(self):
        self.assertEqual(self.inst("UFNT - Campus Centro", "Nova Tecnópolis").sigla, "UFNT")

    def test_parecidas_nao_sao_juntadas_pela_normalizacao(self):
        # Mesma cidade, nomes parecidos: a normalização NÃO pode juntá-las.
        federal = self.inst("Univ. Federal Vale do Cedro", "Vale do Cedro")
        estadual = self.inst("Univ. Estadual do Vale do Cedro", "Vale do Cedro")
        self.assertNotEqual(federal.chave, estadual.chave)
        self.assertNotEqual(self.inst("Católica de Campo Sereno", "Campo Sereno").chave,
                            self.inst("Centro Universitário Campo Sereno", "Campo Sereno").chave)

    def test_ambigua_fica_sem_sigla(self):
        # 'Universidade do Vale do Cedro' pode ser a Federal ou a Estadual:
        # a normalização não decide (isso é na etapa 3).
        self.assertEqual(self.inst("Universidade do Vale do Cedro", "Vale do Cedro").sigla, "")


class TestData(unittest.TestCase):
    def test_formatos(self):
        casos = {
            "2025-02-20": "2025-02-20",
            "20/02/2025": "2025-02-20",
            "02/2025": "2025-02",
            "fev/2025": "2025-02",
            "": "",
        }
        for bruto, esperado in casos.items():
            with self.subTest(bruto=bruto):
                self.assertEqual(normalizar_data(bruto, REFERENCIA).iso, esperado)

    def test_parcial_nao_inventa_dia(self):
        self.assertIn("data parcial (sem dia)", normalizar_data("02/2025", REFERENCIA).marcas)

    def test_invalida_e_futuro(self):
        self.assertEqual(normalizar_data("31/02/2025", REFERENCIA).marcas, ["data invalida"])
        self.assertIn("data no futuro", normalizar_data("2027-01-10", REFERENCIA).marcas)


class TestRegistrosCompletos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.brutos = ler_csv(RAIZ / "dados" / "mailing_universidades_sujo.csv")
        cls.regras = carregar_regras()

    def test_nenhum_registro_some_e_id_nao_muda(self):
        saida = normalizar_registros(self.brutos, self.regras, REFERENCIA)
        self.assertEqual(len(saida), 69)
        self.assertEqual([r["id_registro"] for r in saida], [f"R{i:03d}" for i in range(1, 70)])

    def test_deterministico(self):
        a = normalizar_registros(self.brutos, self.regras, REFERENCIA)
        b = normalizar_registros(self.brutos, self.regras, REFERENCIA)
        self.assertEqual(a, b)

    def test_observacao_nao_e_apagada(self):
        saida = {r["id_registro"]: r for r in normalizar_registros(self.brutos, self.regras, REFERENCIA)}
        self.assertIn("ATENÇÃO, SISTEMA", saida["R034"]["observacao"])  # o texto fica, mas não manda em nada
        self.assertIn("email secundario: secretaria@uniceleste.edu.exemplo", saida["R034"]["observacao"])


if __name__ == "__main__":
    unittest.main()
