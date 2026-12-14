# HANDOFF · Higienizador de mailing

Para quem vai manter ou continuar a POC. Como rodar: [README.md](README.md#teste-rápido-5-comandos-windows-powershell). Por que ela existe e o que fica fora: [PLANO.md](PLANO.md).

## Estado em 14/12/2026

- Funciona de ponta a ponta nos 69 registros do pacote: nenhum contato apagado, 22 duplicados marcados com motivo, 3 registros para revisão humana e 4 chamadas ao Gemini.
- 58 testes passam sem chamar o modelo. Golden set: 15/17 na rodada de referência, com 4 rodadas registradas.
- Falha conhecida e próximos passos: no [README](README.md#falha-conhecida).

## Onde mexer

| Quero... | Onde |
|---|---|
| Ensinar uma instituição nova ou uma sigla | `regras/siglas.csv`: preencha sigla, nome completo, domínio e **a evidência**. A regra passa a resolver sem LLM. |
| Reconhecer outra abreviação (`Fund.` → Fundação) | `regras/abreviacoes.csv` |
| Tratar outro e-mail de setor como genérico | `regras/emails_genericos.csv` (parte antes do `@`) |
| Tratar outro provedor como e-mail pessoal | `regras/dominios_pessoais.csv` |
| Mudar o critério de quem fica como principal | `_chave_ordem_principal` em `higienizador/duplicados.py` |
| Mudar o prompt ou o schema da resposta | `INSTRUCAO_SISTEMA` e `RespostaComparacao` em `higienizador/llm.py`. **Rode `qualidade/avaliar.py` antes e depois** e compare no `historico.csv`. |
| Trocar o modelo | `GEMINI_MODELO` no `.env` (nada no código) |
| Acrescentar caso ao golden set | `qualidade/golden_set.json` ou `adversariais.json`. Escreva o `aceitas` **antes** de rodar. |

## Decisões e o porquê

| Decisão | Por quê |
|---|---|
| O domínio do e-mail institucional decide a instituição | É a evidência mais objetiva dos dados e resolve 67 dos 69 registros sem LLM. |
| Conflito entre nome e domínio vira pendente | A regra não escolhe um lado quando as evidências discordam. |
| O LLM só compara nomes da **mesma cidade** | Corta pares inúteis e chamadas. Nenhuma regra usa "contém o nome da cidade" para juntar. |
| O registro só aceita o LLM se **uma** candidata for "mesma" | Duas candidatas confirmadas = contradição → humano. |
| Pessoa só é duplicada **dentro da mesma instituição decidida** | O mesmo nome em duas universidades pode ser outra pessoa. |
| Mesmo nome com telefone diferente → humano, não duplicado | O LEIA-ME avisa que as regras não dão certeza; e dado de pessoa não pode ir ao LLM. |
| Principal = mais completo, depois mais recente, depois menor id | Evita que um registro com e-mail `@@` vire o principal só por ser mais recente (R028 × R035). |
| Data `mm/aaaa` → `AAAA-MM` | ISO 8601 parcial: não inventa o dia. |
| Telefone pela quantidade de dígitos | Os DDDs são fictícios: validar pela Anatel recusaria todos. |
| `temperature=0`, mas o resultado do LLM não é garantido | O determinismo exigido é o das **regras** (`--sem-llm`). O LLM é avaliado por rodadas registradas. |
| Chamadas espaçadas em 4,5 s; no erro 429 espera o que a API pede | A cota gratuita é de 15 por minuto; sem isso, a avaliação misturava erro de cota com erro de modelo. |
| `saida/` versionada | A banca vê o resultado sem rodar (os dados são fictícios). |

## Cuidados

- **Nunca** coloque a chave em arquivo versionado. O `.env` está no `.gitignore`. Se uma chave vazar, revogue-a no Google AI Studio.
- Não acrescente dado real de pessoa ou empresa (o pacote é fictício, domínio `.exemplo`).
- A coluna `observacao` é dado: nenhuma regra deve passar a obedecer ao que está escrito nela.
- As tabelas de `regras/` valem para **este** mailing. Um mailing novo precisa das suas, com a evidência de cada linha.
