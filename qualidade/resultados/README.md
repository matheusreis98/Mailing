# Rodadas registradas do golden set

Cada execução de `python qualidade/avaliar.py` grava aqui:

- `rodada_<data>_<hora>.json`: cada caso com o esperado, a decisão, a resposta bruta do modelo e os erros;
- `rodada_<data>_<hora>.md`: a mesma rodada em tabela;
- `historico.csv`: uma linha por rodada (data, modelo, acertos, erros, chamadas).

Respostas esperadas: escritas **antes** de ligar o LLM (commit `c49cb8c`, etapa 4) e **não alteradas** depois.

## O que aconteceu em 14/12/2026 (modelo `gemini-3.5-flash-lite`)

| Rodada | Acertos | Chamadas | Erros | O que mudou |
|---|---|---|---|---|
| 20:46:24 | 14/17 | 17 | G01 G12 A01 | Primeira rodada. G01 (UFNT × nome completo) veio com confiança baixa: o prompt dizia "não invente fatos" e o modelo não confiou nem na sigla. |
| 20:47:33 | 15/17 | 20 | G12 A01 | Prompt ganhou um critério geral: "sigla formada pelas iniciais do nome completo é evidência forte". G01 passou a acertar. 3 chamadas extras por erro 429 (cota gratuita de 15/min). |
| 20:48:33 | 14/17 | 20 | G03 G12 A01 | Mesmo prompt. G03 não foi erro do modelo: as duas tentativas bateram na cota (429) e o sistema marcou `nao_resolvido`, sem erro silencioso. |
| 20:51:16 | **15/17** | 17 | G12 A01 | Chamadas espaçadas em 4,5 s (`GEMINI_INTERVALO_SEGUNDOS`) e espera do tempo pedido pela API no 429. Rodada limpa: 1 chamada por caso. |
| 20:55:47 | **15/17** | 17 | G12 A01 | Teste do README num **clone limpo** do GitHub (commit `3825532`), seguindo os 5 comandos do Teste rápido. Mesmo resultado. |

**O que nunca errou em nenhuma das 5 rodadas:** os 4 pares "parecem iguais e não são" e os 3 adversariais. O modelo nunca juntou instituições diferentes, que seria o erro mais caro (fundir contatos de universidades distintas).

**Erros que se repetem (falha conhecida, ver README da raiz):**

- **G12** "Faculdade Novo Mirante" × "Centro Universitário Novo Mirante": o modelo diz "diferente" com confiança alta. Só pelo nome não dá para saber que é o nome antigo. No pipeline isso não causa dano: a regra do domínio `unimirante` resolve esses registros antes do LLM.
- **A01** "Faculdade Porto Brisa" × "Centro Universitário Porto Brisa": o certo é "não sei", mas o modelo responde "diferente" com confiança média ou alta. No pipeline o registro R064 vai mesmo assim para revisão humana, porque nenhuma candidata foi confirmada como "mesma".
