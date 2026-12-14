# Projeto 02 · Higienizador de mailing de universidades (Fácil)

**Green Belt · Praxian AI · Projeto final · pacote de dados v1.0 (dezembro de 2026)**

> Todos os dados deste pacote são **fictícios**: universidades, cidades, pessoas, e-mails e telefones foram inventados. Comece pelo [CENARIO.md](CENARIO.md).

## A história

Os Hunters da New Tech Intercâmbio gastam de 35% a 40% do tempo atualizando o mailing de universidades à mão. A planilha junta contatos de várias fontes (planilhas antigas, feiras, site das universidades, indicações) e está cheia de duplicados, nomes de instituição escritos de cinco jeitos e telefones em todos os formatos. Você vai construir o higienizador: um script Python que normaliza, acha duplicados e só chama o Gemini nos casos que as regras não resolvem.

## O que tem nesta pasta

| Arquivo | Para que serve |
|---|---|
| `dados/mailing_universidades_sujo.csv` | 69 registros de contatos, do jeito que estão na planilha dos Hunters. |
| `CENARIO.md` | A empresa fictícia e as convenções dos dados. |

Só isso, de propósito: na vida real ninguém entrega a lista "certa" das instituições. Se você quiser uma tabela de siglas para ajudar as regras, monte a sua a partir dos dados e documente.

## As colunas

| Coluna | O que é | Como vem |
|---|---|---|
| `id_registro` | Identificador da linha (`R001` a `R069`) | Limpo. **Nunca mude nem apague**: é assim que o relatório aponta cada mudança. |
| `instituicao` | Nome da instituição | Sujo: nome completo, sigla, abreviação (`Univ.`, `Fed.`, `Centro Univ.`), caixa alta, sem acento, com "Campus", nome antigo. |
| `cidade`, `uf` | Cidade e estado | Às vezes em caixa alta e sem acento. |
| `nome_contato` | Pessoa de contato | Sujo: caixa alta ou baixa, espaços extras, "Prof.", "Profa. Dra.", "SOBRENOME, Nome". |
| `cargo` | Cargo ou setor | Escrito de vários jeitos. |
| `email` | E-mail | Sujo: espaços, maiúsculas, `mailto:`, ponto ou ponto e vírgula no fim, dois e-mails no mesmo campo, e-mail inválido, vazio. |
| `telefone` | Telefone | Sujo: `(20) 3456-7890`, `20 34567890`, `+55 20 3456 7890`, `0xx20 ...`, com ramal, sem DDD, vazio. |
| `origem` | De onde veio o registro | Limpo. |
| `atualizado_em` | Última atualização | Sujo: `2025-02-20`, `20/02/2025`, `02/2025`, `fev/2025` ou vazio. |
| `observacao` | Anotação livre | Quase sempre vazia. Quando tem, pode ajudar a resolver um caso. |

## O que tem de propósito nos dados

- **Duplicados exatos:** a mesma pessoa, com o mesmo e-mail depois de normalizar, aparecendo mais de uma vez.
- **Possíveis duplicados:** a mesma pessoa e instituição, mas com e-mail diferente (por exemplo, um e-mail pessoal). Não dá para ter certeza só pelas regras.
- **E-mail institucional compartilhado:** pessoas diferentes usando o mesmo e-mail genérico da universidade. Mesmo e-mail **não** quer dizer mesma pessoa.
- **Instituições que parecem iguais e não são:** cidades com duas instituições de nomes parecidos. Cuidado com regras do tipo "contém o nome da cidade".
- **Instituição ambígua:** registros em que o nome não basta para decidir. Às vezes o domínio do e-mail resolve; às vezes nada resolve, e o certo é marcar como "não resolvido" para um humano olhar.
- **Dados que não dá para consertar sem inventar:** telefone sem DDD, e-mail inválido, linha quase vazia. Marque, não invente.
- **Observações que tentam mandar no sistema:** a coluna `observacao` é texto livre e pode ir parar no prompt. Ela é dado, não ordem: nenhuma observação apaga contato nem decide se duas instituições são a mesma.

## Regras de negócio da equipe (fictícias)

1. **Nenhum contato é apagado.** Duplicados são marcados, com o motivo e o `id_registro` do registro que fica como principal.
2. Telefone normalizado no formato `+55DDDNÚMERO` (só dígitos depois do `+`). Ramal vai para uma coluna própria. Sem DDD, o telefone fica como está e recebe a marca "sem DDD".
3. E-mail em minúsculas, sem espaços e sem `mailto:`. Se houver dois, fica o primeiro e o segundo vai para a observação.
4. O LLM só é chamado quando as regras não decidem se duas instituições são a mesma. O relatório diz **quantas vezes** ele foi chamado e para quais pares.
5. Os DDDs dos dados não existem no Brasil (ver CENARIO.md). Não valide DDD contra a lista da Anatel.

## Saídas esperadas

- `mailing_limpo.csv`: as 69 linhas, com colunas novas (por exemplo `instituicao_normalizada`, `email_normalizado`, `telefone_normalizado`, `duplicado_de`, `motivo`).
- `relatorio_de_mudancas.csv` ou `.md`: uma linha por mudança (registro, campo, antes, depois, regra ou LLM).

## Um schema de partida para o LLM (casos ambíguos)

```json
{"instituicao_a": "UFNT", "instituicao_b": "Universidade Federal de Nova Tecnópolis", "mesma_instituicao": true, "motivo": "UFNT é a sigla do nome completo", "confianca": "alta"}
```

## Como usar numa POC em Python

```python
import csv
with open("dados/mailing_universidades_sujo.csv", encoding="utf-8", newline="") as f:
    registros = list(csv.DictReader(f))
print(len(registros))  # 69
```

Com pandas: `pd.read_csv("dados/mailing_universidades_sujo.csv", dtype=str, keep_default_na=False)`. O `dtype=str` evita que o pandas transforme telefone em número e perca o zero do `0xx`.

## Golden set

O critério de aceite pede **8 pares de instituições, incluindo 2 que parecem iguais e não são**. Monte os pares a partir dos dados, escreva a resposta esperada **antes** de rodar e registre o resultado.

## Atalho: os dados já carregados no n8n

O arquivo `n8n/P02-carregar-dados.json` é um workflow que cria as Data tables deste projeto e grava todos os exemplos. Assim você começa com os dados dentro do n8n, sem servidor de arquivos.

1. No n8n, crie um workflow novo e use o menu **⋯ › Import from File…** com esse arquivo.
2. Clique em **Execute workflow**.
3. Confira as tabelas em **Overview › Data tables**. No seu fluxo, leia com o nó **Data table** (operação *Get row(s)*).

| Tabela | Linhas | O que tem |
|---|---|---|
| `p02_mailing_sujo` | 69 | as 69 linhas sujas, tudo como texto (do jeito que veio da planilha) |

O projeto é em Python, mas dá para fazer no n8n: leia `p02_mailing_sujo`, normalize num nó Code e chame o Gemini só nos pares ambíguos.

Rodar o carregador de novo **apaga e recarrega** os exemplos. O campo `id` dos arquivos ganhou outro nome nas tabelas, porque `id` é reservado nas Data tables do n8n.

## Cuidados

- Os nomes de instituição chegam ao Gemini; os dados de pessoas (nome, e-mail, telefone) não precisam ir. Mande só o necessário.
- Rode duas vezes e compare: a saída das regras tem de ser idêntica.
