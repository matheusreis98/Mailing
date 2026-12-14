"""Pipeline completo com um LLM FALSO (sem chamar o Gemini).

Rodar:  python -m unittest -v
"""

import json
import unittest
from datetime import date

from higienizador.carregar import RAIZ, carregar_regras, ler_csv
from higienizador.llm import ComparadorDeInstituicoes
from higienizador.main import executar

REFERENCIA = date(2026, 12, 14)

# O que o LLM falso responde para cada par (instituicao_a, instituicao_b).
RESPOSTAS = {
    ("Federal do Vale do Cedro", "Universidade Federal do Vale do Cedro"): (True, "alta"),
    ("Federal do Vale do Cedro", "Universidade Estadual do Vale do Cedro"): (False, "alta"),
    ("Faculdade Porto Brisa", "Centro Universitário Porto Brisa"): (False, "baixa"),
    ("Faculdade Porto Brisa", "Escola Superior de Tecnologia de Porto Brisa"): (False, "baixa"),
}


def gerador_falso(instrucao, conteudo, schema):
    dados = json.loads(conteudo.removeprefix("<dados>").removesuffix("</dados>"))
    # Garantia de privacidade: só dados de instituição chegam ao "modelo".
    assert set(dados) == {"instituicao_a", "instituicao_b", "cidade", "uf"}, dados
    mesma, confianca = RESPOSTAS[(dados["instituicao_a"], dados["instituicao_b"])]
    return json.dumps({**{k: dados[k] for k in ("instituicao_a", "instituicao_b")},
                       "mesma_instituicao": mesma, "motivo": "teste", "confianca": confianca})


class TestPipelineComLLMFalso(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        brutos = ler_csv(RAIZ / "dados" / "mailing_universidades_sujo.csv")
        cls.comparador = ComparadorDeInstituicoes(gerador_falso)
        cls.execucao = executar(brutos, carregar_regras(), REFERENCIA, cls.comparador)
        cls.por_id = {l["id_registro"]: l for l in cls.execucao.linhas}

    def test_llm_chamado_so_nos_pares_ambiguos(self):
        self.assertEqual(self.execucao.resumo["chamadas_llm"], 4)
        self.assertEqual(self.execucao.resumo["pares_ambiguos"], 4)

    def test_llm_resolve_instituicao_e_regra_acha_o_duplicado(self):
        r013 = self.por_id["R013"]
        self.assertEqual(r013["sigla_instituicao"], "UFVC")
        self.assertEqual(r013["decidido_por"], "llm")
        # Depois da instituição decidida, a REGRA (mesmo nome + telefone) junta à Bruna Dias.
        self.assertEqual(r013["duplicado_de"], "R027")

    def test_confianca_baixa_vai_para_humano(self):
        r064 = self.por_id["R064"]
        self.assertEqual(r064["decidido_por"], "humano_pendente")
        self.assertEqual(r064["sigla_instituicao"], "")

    def test_relatorio_registra_decisao_do_llm(self):
        linhas = [m for m in self.execucao.mudancas if m["id_registro"] == "R013" and m["campo"] == "instituicao"]
        self.assertEqual(len(linhas), 1)
        self.assertEqual(linhas[0]["decidido_por"], "llm")
        self.assertIn("LLM:", linhas[0]["regra_ou_motivo"])

    def test_todas_as_linhas_e_colunas_obrigatorias(self):
        self.assertEqual(len(self.execucao.linhas), 69)
        for coluna in ("instituicao_normalizada", "nome_normalizado", "titulo", "email_normalizado",
                       "email_secundario", "telefone_normalizado", "ramal", "atualizado_em_iso",
                       "marcas", "duplicado_de", "motivo", "decidido_por"):
            self.assertIn(coluna, self.execucao.linhas[0])
        self.assertTrue({l["decidido_por"] for l in self.execucao.linhas} <= {"regra", "llm", "humano_pendente"})


if __name__ == "__main__":
    unittest.main()
