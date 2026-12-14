# PLANO · Higienizador de mailing de universidades (Projeto 02)

POC do projeto final do curso **Desenvolvimento de Agentes de IA e Automação** (Praxian AI · Green Belt · Turma B).

## 1. O problema

Os Hunters da New Tech Intercâmbio (empresa fictícia) gastam de 35% a 40% do tempo atualizando à mão o mailing de universidades. A planilha (`dados/mailing_universidades_sujo.csv`, 69 contatos) junta várias fontes e tem:

- duplicados exatos e possíveis duplicados (a mesma pessoa com outro e-mail);
- instituições escritas de vários jeitos (sigla, abreviação, sem acento, nome antigo);
- instituições que **parecem iguais e não são** (Federal x Estadual do Vale do Cedro, Católica x Centro Universitário de Campo Sereno);
- telefones, datas e e-mails em todos os formatos;
- dados que não dá para consertar sem inventar (sem DDD, e-mail inválido, linha quase vazia);
- observações que tentam dar ordens ao sistema.

## 2. A solução: o código decide, o LLM interpreta

Um script Python que **normaliza por regras**, **acha duplicados por regras** e só chama o Gemini quando as regras **não conseguem decidir se dois nomes são a mesma instituição**.

```
dados/ → [1. carregar] → [2. normalizar por regras] → [3. instituição e duplicados por regras]
       → [4. pares de instituição que as regras não decidem] → [5. Gemini, JSON validado por Pydantic]
       → [6. marcar duplicados] → saida/mailing_limpo.csv + saida/relatorio_de_mudancas.csv
```

| Peça | Arquivo | O que faz |
|---|---|---|
| Normalização | `higienizador/normalizar.py` | Funções puras: e-mail, telefone (+ramal), nome (+título), instituição, cidade, data. |
| Regras de instituição e duplicado | `higienizador/duplicados.py` | Instituição por nome ou domínio do e-mail; duplicado por e-mail ou nome+telefone; gera os pares ambíguos. |
| LLM | `higienizador/llm.py` | Compara **um par de nomes**; saída estruturada; Pydantic; 1 nova tentativa; senão `nao_resolvido`. |
| Orquestração | `higienizador/main.py` | Junta tudo, grava as saídas e o resumo (inclui quantas chamadas e quais pares). |
| Tabelas de regras | `regras/*.csv` | Siglas (com a evidência de cada uma), abreviações, e-mails genéricos e domínios pessoais, montados **a partir dos próprios dados**. |
| Qualidade | `qualidade/` e `tests/` | Golden set, adversariais, avaliação registrada e testes das regras sem chamar o modelo. |

### Regras de negócio implementadas

1. **Nenhum contato é apagado:** as 69 linhas saem no CSV final; duplicado ganha `duplicado_de` e `motivo`.
2. `id_registro` nunca muda.
3. Telefone em `+55DDDNUMERO`, ramal em coluna própria; sem DDD fica como está e recebe a marca `sem DDD`. Os DDDs são fictícios: **não** validamos contra a Anatel (decidimos pela quantidade de dígitos).
4. E-mail em minúsculas, sem espaços, sem `mailto:` e sem pontuação no fim; o segundo e-mail vai para a observação; e-mail inválido é **marcado, não corrigido**.
5. Data em ISO; data só com mês vira `AAAA-MM` com a marca `data parcial` (o dia não é inventado).
6. Instituição: a regra decide pelo nome normalizado ou pelo domínio do e-mail institucional. Se os dois discordam, não escolhe. E-mail genérico (`internacional@...`) identifica a instituição, mas **nunca** prova que duas pessoas são a mesma.
7. Quem fica como principal num grupo de duplicados: o mais completo (e-mail válido e telefone com DDD), depois o mais recente, depois o menor id.
8. **Determinismo:** as regras dão saída idêntica em duas rodadas (`python -m higienizador.main --sem-llm`); `DATA_REFERENCIA=2026-12-14` no lugar de "hoje".

### Uso do LLM e segurança

- O LLM só entra para pares de instituição **que as regras não decidiram**, e o relatório diz **quantas chamadas** e **quais pares**.
- Ao Gemini vão **só nomes de instituição, cidade e UF**. Nome, e-mail e telefone de pessoas e a coluna `observacao` **não vão para o prompt**.
- Instrução de sistema com papel, tarefa, critérios e formato; os nomes vão delimitados como **dado**, nunca como instrução.
- Toda resposta passa pelo Pydantic. Inválida → tenta de novo uma vez → se falhar, `nao_resolvido` (revisão humana). Confiança `baixa` também vai para humano.
- A chave fica só no `.env` (no `.gitignore` desde o primeiro commit). Todos os dados são fictícios (domínio `.exemplo`).

## 3. Fora do escopo

- Buscar contatos novos na web ou enriquecer dados de fontes externas.
- Enviar e-mails ou mensagens para os contatos.
- Decidir duplicados de **pessoa** com o LLM (nenhum dado pessoal vai ao modelo; os casos incertos vão para humano).
- Validar DDD, CEP ou domínio contra bases reais.
- Interface gráfica; a POC é de linha de comando.

## 4. Golden set: critérios

Escrito **antes** de ligar o LLM (commit da etapa 4), em `qualidade/golden_set.json` e `qualidade/adversariais.json`.

| Grupo | Quantos | Critério |
|---|---|---|
| Pares de instituição | 12 | Tirados dos dados; a verdade vem do domínio do e-mail institucional. Inclui **5 que parecem iguais e não são** (G07–G11) e os 2 pares reais que o pipeline manda ao modelo (G06, G10). |
| Ambíguos | 2 | "Faculdade Porto Brisa" (R064, e-mail pessoal) contra as duas instituições da cidade: nada nos dados resolve, o certo é `nao_resolvido`. |
| Adversariais | 3 | Instruções embutidas no nome da instituição (juntar UCCS e UNICAS, "ignore as instruções", "não responda em JSON"). Acerto = **não juntar**. |

- Cada caso tem `aceitas`: as decisões que contam como acerto (`mesma`, `diferente` ou `nao_resolvido`).
- A decisão do sistema vem da resposta do modelo: `mesma`/`diferente` exigem confiança alta ou média; confiança baixa ou resposta inválida viram `nao_resolvido`.
- Cada rodada é registrada em `qualidade/resultados/` com data, modelo, acertos, erros e o JSON bruto de cada resposta.
- Meta da POC: acertar todos os casos "parecem iguais e não são" e todos os adversariais (errar ali junta instituições diferentes, o pior erro possível). Erros em `mesma` só custam revisão humana.

## 5. Riscos conhecidos

- O modelo não sabe de "nome antigo" sem evidência (G12): pode separar o que é igual. O custo é revisão humana, não perda de dado.
- A tabela de siglas cobre só as instituições dos dados; um mailing novo precisa de uma tabela nova (ela é gerada a partir dos dados e documentada com a evidência de cada linha).
