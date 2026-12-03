# Revisão de literatura guiada por IA

[Read in English](README.md)

Uma ferramenta que guia você numa revisão de literatura com uma IA, em oito etapas fixas, para que
a IA acelere o trabalho sem torná-lo menos confiável.

Você conversa com o Claude num chat comum. O Claude explica cada etapa e pede que você decida o que
importa: sua pergunta, o que conta como artigo relevante, quais artigos a busca precisa encontrar.
Depois, um modelo de IA separado lê os resumos e propõe quais artigos se encaixam, duas vezes e de
forma independente. A ferramenta verifica essas propostas em vez de confiar nelas, mostra todos os
registros numa página e registra a sua decisão final para cada artigo. Nenhuma etapa pode ser
pulada, e uma mudança em algo combinado antes é detectada e para a revisão. Isso protege contra
acidentes e erros honestos, não contra alguém decidido a trapacear: quem pode editar os arquivos
também pode editar o registro que os protege.

## Por que não pedir artigos direto a um chatbot?

Um modelo de chat escreve a continuação mais provável do que você digitou. Peça artigos que
sustentem uma ideia e ele tende a concordar com você, e pode produzir referências que parecem
reais e não são. Esta ferramenta mantém a parte útil, uma IA lendo centenas de resumos rapidamente,
e coloca em volta dela os hábitos de uma revisão cuidadosa: critérios definidos antes da busca, uma
busca real em bases de dados que qualquer pessoa pode repetir, dois triadores independentes, a
verificação de cada citação, e as decisões nas suas mãos. As regras que ela segue, e como cada uma é
garantida, estão em [RULES.md](RULES.md) (em inglês).

## As oito etapas

| Etapa | O que você faz | Por que ela existe |
|---|---|---|
| 1. Pergunta | Escreve sua pergunta numa frase | Uma revisão responde a uma pergunta, decidida antes de olhar |
| 2. Critérios | Diz o que torna um artigo relevante, o que o exclui, e o que contaria *contra* a sua ideia | Para que os resultados não mudem o que conta; uma revisão que só procura apoio encontra apoio |
| 3. Artigos conhecidos | Indica ao menos um artigo que a busca precisa encontrar | Prova que a busca alcança a literatura certa |
| 4. Busca | Combina os termos de busca com o Claude | A busca exata fica salva e roda em títulos e resumos em todas as fontes, então qualquer pessoa pode repeti-la |
| 5. Triagem | Espera alguns minutos | Dois triadores de IA leem cada resumo de forma independente |
| 6. Verificação | Lê o resultado | A ferramenta verifica os triadores: cada citação e os artigos conhecidos |
| 7. Resultados | Abre a página e a planilha | Todos os registros, discordâncias primeiro, nada resumido |
| 8. Decisões | Decide cada candidato, com um motivo | A IA propõe; você decide |

## Do que você precisa

- Uma conta no Claude. Testado num plano pago; o plano gratuito ainda não foi testado.
- Uma chave de API do Google Gemini, gratuita (para o modelo de triagem).
- Uma chave de API do OpenAlex, gratuita (para a busca).
- Cerca de 15 minutos de configuração, uma única vez.

Uma chave de API é como uma senha que permite a um programa usar um serviço em seu nome. Guarde as
suas em sigilo e **nunca cole uma chave num chat**: a configuração abaixo entrega a chave à
ferramenta sem que o chat a veja.

## Configuração no app do Claude (sem programação)

1. **Crie uma chave do Gemini.** Acesse <https://aistudio.google.com/apikey>, entre com uma conta
   Google, clique em *Create API key* e guarde a chave num lugar privado.
2. **Crie uma chave do OpenAlex.** Crie uma conta gratuita em <https://openalex.org>, abra as
   configurações de API da sua conta e copie a chave.
3. **Baixe a ferramenta.** Pegue o arquivo `ai-guided-literature-review.zip` na página *Releases*
   deste projeto (ou com quem compartilhou com você). Não descompacte.
4. **Ative os arquivos.** No Claude, abra *Settings > Capabilities* e ative *Create and edit files*.
5. **Libere os três sites que a ferramenta usa.** Na mesma página, nas configurações de rede,
   libere: `api.openalex.org`, `www.ebi.ac.uk`, `generativelanguage.googleapis.com`.
6. **Entregue suas chaves à ferramenta, com segurança.** No app de desktop, abra as configurações
   do ambiente *Default* e vá em *Network secrets*. Adicione dois segredos, ambos do tipo **Bearer**:
   - host `generativelanguage.googleapis.com`, valor: sua chave do Gemini;
   - host `api.openalex.org`, valor: sua chave do OpenAlex.

   A prévia deve mostrar `Authorization: Bearer ***`. O app passa a acrescentar a chave às
   requisições da ferramenta na saída; nem o chat nem a ferramenta chegam a vê-la.
   **Não** use a seção *Environment variables* para chaves: qualquer pessoa que use o ambiente
   consegue ver esses valores.
7. **Instale a ferramenta.** Abra *Customize > Skills*, clique em **+**, depois em *Create skill*,
   depois em *Upload a skill*, e escolha o arquivo zip. Confira se ela está ativada.
8. **Comece.** Abra um chat novo. No app de desktop, escolha o ambiente **Default** (não *Auto*).
   Digite: *"Quero começar uma revisão de literatura."*

**Uma revisão vive num único chat.** Cada chat novo começa vazio; para continuar uma revisão em
outro dia, reabra o mesmo chat. Ao fim de cada etapa, baixe a pasta da revisão como sua cópia.

O que já foi testado: as etapas acima no app de desktop do Claude, ambiente *Default*, plano pago,
novembro de 2026; no app web, a liberação dos sites. Ainda não testado: os segredos de rede no app
web, e o plano gratuito.

## Configuração no Claude Code (para quem usa o terminal)

```bash
git clone <este repositório>
cd ai-guided-literature-review
cp .env.example .env      # depois coloque suas duas chaves no .env; ele nunca vai para o git
```

Deixe a pasta disponível para o Claude Code como skill (por exemplo, copiando ou ligando em
`~/.claude/skills/`), ou rode as etapas você mesmo: `python scripts/review.py --help`.
Python 3.10 ou mais novo, só a biblioteca padrão: nada para instalar.

## Seus dados

Só registros bibliográficos (títulos e resumos de bases públicas) são enviados ao modelo de
triagem. No plano gratuito do Google, o que você envia pode ser usado pelo Google para melhorar seus
produtos; confira os termos deles. **Nunca coloque dados de pacientes ou nada confidencial numa
revisão.**

## Limites desta versão

- Só títulos e resumos são pesquisados e lidos, não os textos completos.
- Os triadores de IA não são validados: as respostas deles são propostas, e a página diz isso.
- Duas fontes abertas são pesquisadas (OpenAlex e Europe PMC); bases por assinatura, como Scopus
  ou Web of Science, não, e a página diz isso.
- Planos gratuitos têm limites diários; uma triagem interrompida continua de onde parou.
- O modelo de triagem precisa ser de um serviço que comprovadamente impõe o formato da resposta.
  Hoje, é o Google Gemini; a ferramenta recusa outros serviços.
- Se uma triagem não consegue terminar (um lote recusado todas as vezes), ela recomeça, com os dois
  triadores, e com um motivo registrado (`restart-screen`). A triagem inacabada é guardada, não
  apagada. Uma triagem iniciada por uma versão anterior da ferramenta também recomeça, para que as
  duas metades sigam o mesmo procedimento.
