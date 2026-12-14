# Cenário: New Tech Intercâmbio (empresa fictícia)

A **New Tech Intercâmbio** é a área de programas internacionais da Escola New Tech, a mesma escola fictícia de cursos de tecnologia da API do Módulo 3. Ela leva estudantes e profissionais brasileiros para programas de curta e média duração no exterior, sempre com um pé em tecnologia.

> **Tudo aqui é inventado** para o projeto final: empresa, programas, preços, universidades, cidades, pessoas, e-mails, telefones e documentos. Qualquer semelhança com pessoas ou instituições reais é coincidência. As regras de visto são simplificadas e não valem para a vida real.

O problema que a empresa vive é parecido com o de muitas empresas de educação internacional: muita informação em texto livre (formulários, WhatsApp, e-mails, reuniões), planilhas espalhadas e trabalho manual repetitivo. O seu microprojeto ataca **um** desses pontos.

## Quem é quem

| Equipe | O que faz |
|---|---|
| **CAT** (Central de Atendimento ao Candidato) | Atende interessados e candidatos: tira dúvidas, apresenta os programas e fecha a matrícula. |
| **Admissão** | Recebe a Application e os documentos, confere com o cadastro e faz a matrícula na instituição parceira no exterior. |
| **Financeiro** | Boletos, parcelas, cobranças, reembolsos e notas fiscais. |
| **Preparação** | Do contrato até o embarque: visto, seguro, passagem, acomodação e o vídeo de preparação. |
| **Parcerias Institucionais** | Os *Hunters* prospectam universidades brasileiras para convênio; os *Farmers* cuidam das que já são conveniadas. |

## Programas (catálogo fictício 2027)

| Código | Programa | Destino | Duração | Próximas saídas | Preço | Idioma | Visto |
|---|---|---|---|---|---|---|---|
| INT-101 | Inglês + Tecnologia | Dublin, Irlanda | 12 semanas | 19/12/2026, 11/01/2027, 08/03/2027 | R$ 21.900,00 | Inglês a partir do básico | não exige visto prévio |
| INT-201 | Summer School de IA Aplicada | Toronto, Canadá | 4 semanas | 05/07/2027 | R$ 24.500,00 | Inglês intermediário (B1) | exige |
| INT-301 | Semestre de Ciência da Computação | Lisboa, Portugal | 5 meses | 15/02/2027 | R$ 36.800,00 | Português | exige |
| INT-401 | Certificate em Data Analytics | Vancouver, Canadá | 8 meses | 03/05/2027 | R$ 78.900,00 | Inglês intermediário-avançado (B2) | exige |
| INT-501 | Imersão em Inovação e Startups | São Francisco, EUA | 2 semanas | 12/04/2027 | R$ 19.700,00 | Inglês intermediário (B1) | exige |
| INT-601 | Espanhol + Programação | Madri, Espanha | 8 semanas | 01/02/2027 | R$ 18.400,00 | Espanhol a partir do básico | não exige visto prévio |
| INT-701 | Extensão em Gestão de Produtos Digitais | Boston, EUA | 3 semanas | 18/01/2027 | R$ 27.300,00 | Inglês intermediário-avançado (B2) | exige |

Preços em reais, por pessoa, fixados na matrícula. Seguro-viagem e passagem aérea não estão incluídos em nenhum programa.

## Vocabulário

- **Lead:** pessoa que demonstrou interesse, mas ainda não se candidatou.
- **Application:** o formulário de candidatura a um programa. Chega em texto livre (formulário do site, e-mail ou WhatsApp).
- **Candidato:** quem enviou uma Application e ainda não assinou contrato.
- **Aluno:** quem assinou contrato e vai viajar (ou já viajou).
- **Convênio:** acordo com uma universidade brasileira; os alunos dela ganham desconto e a New Tech pode divulgar os programas no campus.

## Convenções dos dados (valem para todos os projetos)

- E-mails e sites terminam em **`.exemplo`**, um domínio que não existe. Nenhuma mensagem chega a ninguém.
- Telefones usam **DDDs que não existem no Brasil** (20, 23, 25, 26, 29, 30, 36, 39, 52, 56, 57, 58, 59, 70). Se a sua regra valida DDD contra a lista da Anatel, ela vai recusar todos: isso é esperado.
- Números de passaporte fictícios começam com **ZX** seguidos de 6 dígitos.
- **Data de referência: 14/12/2026 (segunda-feira).** Todo projeto que conta dias ("faltam X dias", "parado há Y dias") deve usar essa data como "hoje", configurável (por exemplo, numa variável `DATA_REFERENCIA`). Assim o resultado não muda conforme o dia em que você roda, e o golden set continua valendo.
- Arquivos em UTF-8. CSV separado por vírgula, com cabeçalho na primeira linha. Datas "limpas" em ISO (`AAAA-MM-DD`); onde a bagunça é de propósito, o LEIA-ME do projeto avisa.
- Dinheiro em reais, com ponto como separador decimal nos arquivos (`21900.00`).
