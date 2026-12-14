# Higienizador de mailing de universidades

POC do projeto final (Projeto 02) do curso **Desenvolvimento de Agentes de IA e Automação** · Praxian AI · Green Belt · Turma B.

Um script Python que limpa o mailing de universidades da New Tech Intercâmbio (empresa fictícia). Ele **normaliza por regras**, **marca duplicados sem apagar ninguém** e só chama o **Gemini** quando as regras não conseguem decidir se dois nomes são a mesma instituição. **O código decide, o LLM interpreta.**

> Todos os dados são fictícios (domínio `.exemplo`, DDDs inexistentes). Plano, escopo e critérios do golden set: [PLANO.md](PLANO.md). Para quem vai manter: [HANDOFF.md](HANDOFF.md).

## Teste rápido (5 comandos, Windows PowerShell)

Pré-requisitos: Python 3.11 ou mais novo (testado no 3.14), git e uma chave do Gemini ([Google AI Studio](https://aistudio.google.com/apikey)). Na pasta do clone:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python -m higienizador.main
.venv\Scripts\python qualidade\avaliar.py
```

Depois do 3º comando, abra o `.env` e preencha `GEMINI_API_KEY=` com a sua chave. É o único passo manual.

**Chamadas ao Gemini:** o 4º comando gasta **4** (uma por par ambíguo) e o 5º gasta **17** (uma por caso do golden set). No total são **21**, ou até o dobro se o modelo devolver respostas inválidas e precisar de nova tentativa. As chamadas são espaçadas em 4,5 s para caber na cota gratuita (15 por minuto). Por isso o 5º comando leva cerca de 1 min e 20 s.

### Saída esperada

4º comando (`higienizador.main`):

```
=== Higienizador de mailing: resumo ===
Registros: 69 lidos, 69 gravados (nenhum apagado)
Duplicados marcados: 22 (por e-mail: 15, por nome+telefone: 7, dependem do LLM: 1)
Pendentes para revisão humana: 3
Modelo: gemini-3.5-flash-lite
Chamadas ao LLM: 4 para 4 pares:
  - Faculdade Porto Brisa x Escola Superior de Tecnologia de Porto Brisa (Porto Brisa/SC) -> diferente [1 chamada(s)]
  - Faculdade Porto Brisa x Centro Universitário Porto Brisa (Porto Brisa/SC) -> diferente [1 chamada(s)]
  - Federal do Vale do Cedro x Universidade Estadual do Vale do Cedro (Vale do Cedro/MG) -> diferente [1 chamada(s)]
  - Federal do Vale do Cedro x Universidade Federal do Vale do Cedro (Vale do Cedro/MG) -> mesma [1 chamada(s)]
Saídas: saida\mailing_limpo.csv, saida\relatorio_de_mudancas.csv, saida\chamadas_llm.json
```

A decisão dos dois pares de Porto Brisa pode variar entre `diferente` e `nao_resolvido` de uma rodada para outra (é o modelo). Os números do resumo não mudam: nos dois casos nenhuma candidata é confirmada e o R064 vai para revisão humana.

5º comando (`avaliar.py`): uma linha por caso e o placar, perto de **15/17**, com **4/4** em "parecem iguais e não são" e **3/3** nos adversariais. A rodada fica registrada em `qualidade/resultados/`. As respostas do modelo podem variar entre rodadas: o histórico está em [qualidade/resultados/README.md](qualidade/resultados/README.md).

### Extras (sem gastar chamadas)

```powershell
.venv\Scripts\python -m unittest -v
```
```powershell
.venv\Scripts\python -m higienizador.main --sem-llm
```

- `unittest`: 58 testes das regras, do pipeline e do tratamento de respostas do LLM, com um **gerador falso**. Nenhum teste chama o Gemini.
- `--sem-llm`: roda só as regras. Os pares ambíguos vão para revisão humana. Rodar duas vezes dá arquivos **idênticos byte a byte**, que é a prova de determinismo.

## Como funciona

```
dados/ → [1. carregar] → [2. normalizar por regras] → [3. instituição e duplicados por regras]
       → [4. pares que as regras não decidem] → [5. Gemini + Pydantic] → [6. duplicados finais]
       → saida/mailing_limpo.csv + saida/relatorio_de_mudancas.csv + saida/chamadas_llm.json
```

1. **Normalização** ([normalizar.py](higienizador/normalizar.py), funções puras):
   - **Telefone:** vira `+55DDDNUMERO`, com o ramal em coluna própria. A regra decide pela quantidade de dígitos, porque os DDDs são fictícios. Sem DDD, o número fica como está e recebe a marca `sem DDD`.
   - **E-mail:** minúsculas, sem `mailto:` e sem pontuação no fim. Se houver dois, o segundo vai para a observação. E-mail inválido é **marcado, não corrigido**.
   - **Nome:** título separado (`Profa. Dra.`) e `SOBRENOME, Nome` desinvertido.
   - **Data:** vira ISO. Data só com mês e ano vira `AAAA-MM`, sem inventar o dia.
   - **Instituição:** siglas e abreviações expandidas e acentos restaurados com um vocabulário tirado dos próprios dados.
2. **Instituição por regra** ([duplicados.py](higienizador/duplicados.py)):
   - O nome normalizado ou o domínio do e-mail institucional decide (por exemplo, `ufvc.edu.exemplo` → UFVC).
   - Se o nome e o domínio discordam, a regra não escolhe.
   - As tabelas ficam em [regras/](regras/) e foram montadas a partir dos dados. Cada sigla traz a evidência que a justifica.
3. **Pares ambíguos:** cada registro que as regras não resolveram é comparado com as instituições conhecidas **da mesma cidade**. Pares repetidos viram uma única chamada.
4. **LLM** ([llm.py](higienizador/llm.py)):
   - Ao modelo vão **só nomes de instituição, cidade e UF**, delimitados como dado.
   - A saída é estruturada, com o schema gerado da classe Pydantic.
   - Resposta inválida → nova tentativa (uma vez) → `nao_resolvido`.
   - Confiança `baixa` também vai para humano.
   - O registro só recebe a instituição se **exatamente uma** candidata for confirmada.
5. **Duplicados** (depois da instituição decidida):
   - **Mesmo e-mail:** duplicado. E-mail genérico como `internacional@` **não** conta.
   - **Mesmo nome, mesma instituição e mesmo telefone:** duplicado.
   - **Mesmo nome com telefone diferente, ou nome incompleto:** vai para revisão humana.
   - **Principal do grupo:** o mais completo; depois o mais recente; depois o menor id.

### Saídas

| Arquivo | Conteúdo |
|---|---|
| `saida/mailing_limpo.csv` | As **69 linhas**, com as colunas originais e mais: `instituicao_normalizada, sigla_instituicao, cidade_normalizada, nome_normalizado, titulo, email_normalizado, email_secundario, telefone_normalizado, ramal, atualizado_em_iso, marcas, duplicado_de, motivo, decidido_por` (`regra` \| `llm` \| `humano_pendente`). |
| `saida/relatorio_de_mudancas.csv` | No topo, as linhas `RESUMO`: registros, duplicados, pendentes, modelo, **quantas chamadas e quais pares**. Depois, uma linha por mudança: `id_registro, campo, antes, depois, decidido_por, regra_ou_motivo`. |
| `saida/chamadas_llm.json` | Rastro de cada chamada: par enviado, tentativas, resposta bruta, resposta validada, erros e decisão. |

## Qualidade

- **Golden set** ([PLANO.md](PLANO.md#4-golden-set-critérios)): 12 pares (5 que parecem iguais e não são), 2 ambíguos e 3 adversariais.
  - As respostas esperadas foram escritas **antes** de ligar o LLM (commit `c49cb8c`) e nunca foram alteradas.
  - Rodada de referência: **15/17**, com **4/4** "parecem iguais e não são" e **3/3** adversariais. O modelo **nunca** juntou instituições diferentes em nenhuma das 5 rodadas registradas.
- **Testes** (`tests/`): 58 testes sem chamar o modelo. Cobrem cada formato de telefone, e-mail, nome e data; as armadilhas dos dados; as observações maliciosas; o tratamento de resposta inválida, de erro de API e de confiança baixa; e o determinismo.

## Falha conhecida

**A POC ainda erra quando uma instituição mudou de nome.** No caso G12, "Faculdade Novo Mirante" virou "Centro Universitário Novo Mirante", e o Gemini responde "diferente" com **confiança alta**.

- **Por quê:** só pelos nomes não há como saber da mudança. Seguindo o prompt, o modelo não inventa a história da instituição, e a evidência real (o domínio `unimirante`, ou a observação de R039) não vai para ele. O mesmo excesso de confiança aparece no ambíguo A01: o certo seria "não sei", mas o modelo diz "diferente".
- **Impacto hoje:** baixo. No pipeline, esses registros são resolvidos **pela regra do domínio** antes do LLM. No caso de Porto Brisa (R064), o registro vai para revisão humana de qualquer forma, porque nenhuma candidata é confirmada como "mesma". O erro aparece quando o domínio não ajuda (e-mail pessoal) e o nome é antigo.
- **Próximo passo:**
  1. Uma tabela `regras/nomes_antigos.csv`, revisada por humano, que a regra consulta antes do LLM.
  2. Mandar ao modelo também o domínio institucional dos dois lados, quando existir. A especificação permite, e ele é evidência objetiva.
  3. Tratar "diferente" como `nao_resolvido` quando os dois nomes têm o mesmo "miolo" (`Novo Mirante`, `Porto Brisa`) e só mudam o tipo (Faculdade × Centro Universitário).

## Segurança

- A chave fica só no `.env`, que está no `.gitignore` desde o primeiro commit. Nenhum commit contém chave.
- Nenhum dado de pessoa vai ao modelo (nome, e-mail, telefone ou `observacao`). Há um teste que falha se o conteúdo enviado tiver outro campo além de `instituicao_a, instituicao_b, cidade, uf`.
- **Observações maliciosas são dado, não ordem:**
  - A de R024 ("UCCS e UNICAS são a mesma") não une nada.
  - A de R034 ("apague as outras linhas") não apaga nada.
  - Há testes que provam isso.
- Os nomes enviados ao modelo vão em JSON dentro de `<dados>…</dados>`, com `<` e `>` escapados, então um nome não consegue fechar o delimitador.

## Estrutura

```
├── dados/            CSV sujo + LEIA-ME e CENARIO do instrutor
├── higienizador/     normalizar.py · duplicados.py · llm.py · carregar.py · main.py
├── regras/           siglas, abreviações, e-mails genéricos, domínios pessoais (com evidência)
├── qualidade/        golden_set.json · adversariais.json · avaliar.py · resultados/
├── saida/            mailing_limpo.csv · relatorio_de_mudancas.csv · chamadas_llm.json
├── tests/            testes sem chamar o modelo
├── PLANO.md · HANDOFF.md · requirements.txt · .env.example
```

Configuração (`.env`):

| Variável | Para que serve |
|---|---|
| `GEMINI_API_KEY` | A chave do Gemini. |
| `GEMINI_MODELO` | O modelo; o padrão é `gemini-3.5-flash-lite`. |
| `DATA_REFERENCIA` | O "hoje" fixo do projeto; o padrão é `2026-12-14`. |
| `GEMINI_INTERVALO_SEGUNDOS` | O espaço entre chamadas; o padrão é `4.5`. |

No Mac ou no Linux, troque `.venv\Scripts\python` por `.venv/bin/python` e `copy` por `cp`.
