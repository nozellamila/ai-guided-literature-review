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

**Testada num plano pago do Claude.** O plano gratuito ainda não foi testado. Se você testar, conte
para nós como foi (veja [Problemas e dúvidas](#problemas-e-dúvidas)).

## Por que não pedir artigos direto a um chatbot?

Um modelo de chat escreve a continuação mais provável do que você digitou. Peça artigos que
sustentem uma ideia e ele tende a concordar com você, e pode produzir referências que parecem
reais e não são. Esta ferramenta mantém a parte útil, uma IA lendo centenas de resumos rapidamente,
e coloca em volta dela os hábitos de uma revisão cuidadosa: critérios definidos antes da busca, uma
busca real em bases de dados que qualquer pessoa pode rodar de novo, dois triadores independentes, a
verificação de que cada citação está mesmo no resumo, e as decisões nas suas mãos. As regras que ela segue, e como cada uma é
garantida, estão em [RULES.md](RULES.md) (em inglês).

## As oito etapas

| Etapa | O que você faz | Por que ela existe |
|---|---|---|
| 1. Pergunta | Escreve sua pergunta numa frase | Uma revisão responde a uma pergunta, decidida antes de olhar |
| 2. Critérios | Diz o que torna um artigo relevante, o que o exclui, e o que contaria *contra* a sua ideia | Para que os resultados não mudem o que conta; uma revisão que só procura apoio encontra apoio |
| 3. Artigos conhecidos | Indica ao menos um artigo que a busca precisa encontrar | Prova que a busca alcança a literatura certa |
| 4. Busca | Combina os termos de busca com o Claude | A busca exata fica salva e roda em títulos e resumos em todas as fontes, então qualquer pessoa pode rodá-la de novo (as bases crescem, então as contagens podem mudar) |
| 5. Triagem | Espera alguns minutos | Dois triadores de IA leem cada resumo de forma independente |
| 6. Verificação | Lê o resultado | A ferramenta verifica os triadores: cada citação e os artigos conhecidos |
| 7. Resultados | Abre a página e a planilha | Todos os registros, discordâncias primeiro, nada resumido |
| 8. Decisões | Decide cada candidato, com um motivo | A IA propõe; você decide |

## Como ficam os resultados

![Um exemplo de página de resultados](docs/results-page.png)

*Parte de um exemplo de página de resultados, feito com artigos inventados: a página completa também
lista as ressalvas e como a revisão foi feita, acima dos registros. As respostas dos dois triadores
de IA ficam lado a lado; cada inclusão mostra as palavras citadas e se elas foram encontradas no
resumo. As discordâncias vêm primeiro. A última coluna é a sua decisão. (A página aparece no idioma
escolhido para a revisão.)*

## Do que você precisa

- Uma conta no Claude e o app de desktop do Claude (o passo que entrega as suas chaves à ferramenta
  só foi testado nele). Testado num plano pago; o plano gratuito ainda não foi testado.
- Um único chat para a revisão inteira: você começa num chat novo e continua nesse mesmo chat até
  o fim.
- Uma chave de API do Google Gemini, gratuita (para o modelo de triagem).
- Uma chave de API do OpenAlex, gratuita (para a busca). Recomendada, não obrigatória: sem ela a
  busca funciona, usando uma cota diária gratuita dividida com todos que usam a mesma rede.
- Cerca de 15 minutos de configuração, uma única vez.

Uma chave de API é como uma senha que permite a um programa usar um serviço em seu nome. Guarde as
suas em sigilo e **nunca cole uma chave num chat**: a configuração abaixo entrega a chave à
ferramenta sem que o chat a veja.

## Configuração no app do Claude (sem programação)

Os nomes de menu abaixo são os do app de desktop do Claude com os menus em inglês. Num app em
português eles podem aparecer traduzidos (não verificado).

1. **Crie uma chave do Gemini.** O guia do Google [Getting started](https://aistudio.google.com/docs/get-started)
   explica como. Em resumo: entre em <https://aistudio.google.com/api-keys> com uma conta Google.
   Quem é novo costuma encontrar ali uma chave pronta para copiar; se não, clique em *Criar Chave
   da API* (*Create API key*, se a página estiver em inglês) e siga a janela que abrir. Guarde a
   chave num lugar privado. Se o Google pedir alguma verificação antes de a chave funcionar na cota
   gratuita, o guia dele explica como.
2. **Crie uma chave do OpenAlex** (opcional, veja acima). Crie uma conta gratuita em
   <https://openalex.org>. Clique no seu nome no canto superior direito, depois em *Settings*,
   depois em *API key*, e copie a chave.
3. **Baixe a ferramenta.** Pegue o arquivo `ai-guided-literature-review.zip` na [página *Releases*](https://github.com/nozellamila/ai-guided-literature-review/releases)
   deste projeto (ou com quem compartilhou com você). Não descompacte.
4. **Ative os arquivos.** Clique no seu nome no canto inferior esquerdo, depois em *Settings*,
   depois em *Capabilities*, e ative *Create and edit files*.
5. **Libere os três sites que a ferramenta usa.** Na mesma página *Capabilities*, em *Allowed
   websites*, clique em *Manage*, depois em *Add website*, uma vez para cada um destes, escrito
   exatamente assim: `api.openalex.org`, `www.ebi.ac.uk`, `generativelanguage.googleapis.com`.
6. **Entregue suas chaves à ferramenta, com segurança.** As chaves ficam num *ambiente*
   (*environment*): as configurações do lugar onde o Claude roda a ferramenta, incluindo os
   segredos que ela pode usar. Abra um chat. No canto inferior esquerdo dele fica o seletor de ambiente:
   clique na seta, depois na engrenagem ao lado de *Default*. Abra *Network secrets* e clique em
   *+ Add secret*. Adicione um segredo para cada chave:
   - *Secret type*: **Bearer** (o jeito usual de um site receber uma chave);
   - *Allowed websites* (mesmo nome da configuração do passo 5, mas aqui diz qual site recebe esta
     chave): `generativelanguage.googleapis.com` para a chave do Gemini, ou
     `api.openalex.org` para a chave do OpenAlex (pule este se não tiver chave do OpenAlex);
   - *Value*: a própria chave.

   Deixe *Header name* e *Prefix* como estão. A prévia deve mostrar `Authorization: Bearer ***`.
   Clique em *Add*. O app passa a acrescentar a chave às requisições da ferramenta na saída; nem o chat nem a
   ferramenta chegam a vê-la. **Não** use a seção *Environment variables* para chaves: qualquer
   pessoa que use o ambiente consegue ver esses valores.
7. **Instale a ferramenta.** Na barra lateral, clique em *Plugins*, depois em *Add*, depois em
   *Upload plugin*. Escolha o arquivo zip e clique em *Upload*. Uma mensagem de sucesso confirma.
8. **Comece.** Abra um chat novo e olhe o seletor de ambiente no canto inferior esquerdo. Um chat novo pode
   começar em outro ambiente; troque para **Default**. Digite: *"Quero começar uma revisão de
   literatura."* A ferramenta começou quando o Claude pede para combinar um nome curto para a
   revisão (por exemplo `sono-e-memoria`) e o idioma da página de resultados.

**Uma revisão vive num único chat.** Cada chat novo começa vazio; para continuar uma revisão em
outro dia, reabra o mesmo chat. Na etapa de resultados (etapa 7), o Claude oferece a pasta da
revisão para baixar: guarde-a como sua cópia.

O que já foi testado: as etapas acima no app de desktop do Claude (menus em inglês), ambiente
*Default*, plano pago, dezembro de 2026; no app web, a liberação dos sites. Ainda não testado: os
segredos de rede no app web, e o plano gratuito.

## Configuração no Claude Code (para quem usa o terminal)

```bash
git clone <este repositório>
cd ai-guided-literature-review
cp .env.example .env      # depois coloque suas duas chaves no .env; ele nunca vai para o git
```

Deixe a pasta disponível para o Claude Code como skill (por exemplo, copiando ou ligando em
`~/.claude/skills/`), ou rode as etapas você mesmo: `python scripts/review.py --help`.
Python 3.10 ou mais novo, só a biblioteca padrão: nada para instalar. As revisões ficam numa pasta
`reviews/` dentro da pasta da ferramenta: copie-as para outro lugar antes de trocar a ferramenta
por uma versão nova.

## Quanto custa

A ferramenta e as chaves são gratuitas; para usá-la, você precisa de um plano do Claude (testada num
plano pago, veja o início desta página). Só a triagem gasta cota: cada um dos dois triadores envia um pedido a
cada 20 registros, então uma busca que encontra 300 registros usa 30 pedidos por triador, 60 no
total. A cota gratuita do Google permite um número limitado de pedidos por minuto e por dia, e
esses números mudam; veja a [página de limites do Google](https://ai.google.dev/gemini-api/docs/rate-limits)
(em inglês). Se uma revisão atingir o limite diário, a triagem pausa; no dia seguinte, peça ao Claude
para continuar, e ela segue de onde parou.

## Quando o Claude diz STOPPED

STOPPED ("parou") quer dizer que a ferramenta se recusou a seguir, de propósito, e o Claude explica
o motivo em palavras simples. Nada se perde: a revisão espera na etapa em que parou. Os motivos mais
comuns:

- **Um limite diário foi atingido.** Tente mais tarde, ou no dia seguinte. A triagem continua de
  onde parou.
- **A busca encontrou mais registros que o limite** (o máximo de registros que uma fonte pode
  trazer: 1.000, a menos que você mude). Restrinja os termos de busca com o Claude, ou peça ao
  Claude para aumentar o limite. Mais registros significam mais pedidos na triagem.
- **Um artigo que a busca precisa encontrar não foi encontrado.** Revise os termos de busca com o
  Claude. Toda tentativa fica registrada.
- **Uma chave está faltando ou errada.** Veja a próxima seção.

Se a verificação disser **FAIL** ("falhou"), os triadores deixaram passar um artigo que deviam
encontrar, ou incluíram um artigo que você indicou na etapa 3 para ficar de fora. A página de
resultados diz qual foi o artigo. A revisão para até você resolver a causa com o Claude,
normalmente os termos de busca ou os critérios; a mudança e o seu motivo ficam registrados.

### A minha configuração está funcionando?

O primeiro pedido ao OpenAlex acontece na etapa 3, quando a ferramenta procura os seus artigos
conhecidos. Se a chave do OpenAlex estiver errada, o Claude diz STOPPED ali, com uma mensagem do
OpenAlex sobre a chave. O primeiro pedido ao Gemini acontece na etapa 5, a triagem. Se a chave do
Gemini estiver faltando ou errada, o Claude diz STOPPED ali, com uma mensagem do Google sobre a
chave ou o "Authorization header" (a parte do pedido que leva a chave).

Nos dois casos, volte ao passo 6 da configuração e confira aquele segredo: o site escrito
exatamente como mostrado, o tipo **Bearer**, e a chave copiada inteira. Depois peça ao Claude para
rodar a etapa de novo.

## Seus dados

O modelo de triagem (Google Gemini) recebe a pergunta e os critérios da sua revisão, e os títulos
e resumos dos registros encontrados. As fontes de busca (OpenAlex e Europe PMC) recebem a sua
busca e os DOIs dos seus artigos conhecidos. Na cota gratuita do Google, o que você envia pode ser usado pelo Google para melhorar seus
produtos; confira os termos deles. **Nunca coloque dados de pacientes ou nada confidencial numa
revisão.**

## Limites desta versão

- Só títulos e resumos são pesquisados e lidos, não os textos completos.
- Os triadores de IA não são validados: as respostas deles são propostas, e a página diz isso.
- Os triadores leem textos escritos por outras pessoas, e o Claude também, quando mostra os
  resultados. O resumo de um artigo pode tentar influenciá-los, e esse é mais um motivo para a
  decisão final ser sua.
- Duas fontes abertas são pesquisadas (OpenAlex e Europe PMC); bases por assinatura, como Scopus
  ou Web of Science, não, e a página diz isso.
- As cotas gratuitas têm limites diários; uma triagem interrompida continua de onde parou.
- A triagem usa o Google Gemini. Outros serviços de IA ainda não são aceitos.
- Se a triagem travar, ou tiver sido iniciada por uma versão mais antiga da ferramenta, o Claude
  oferece recomeçá-la e pede um motivo. Nada se perde: a triagem inacabada fica guardada.

## Problemas e dúvidas

Feita por Mila Nozella. Para relatar um problema ou tirar uma dúvida, abra uma *issue* na
[página do projeto no GitHub](https://github.com/nozellamila/ai-guided-literature-review/issues). Diga o que você fez, o que o Claude respondeu, e a
versão da ferramenta que aparece no *Registro da execução* (*Run record*, numa revisão em inglês),
no fim da sua página de resultados. Nunca inclua uma chave.

## Como citar

Se você usar esta ferramenta no seu trabalho, cite assim:

> Nozella, M. (2026). *AI-guided literature review* (Versão X.Y.Z) [Software]. https://github.com/nozellamila/ai-guided-literature-review

Troque X.Y.Z pela versão da ferramenta que aparece no *Registro da execução* da sua página de
resultados (`tool_version`), para que os leitores saibam quais regras a sua revisão seguiu.

## Licença

MIT: você pode usar, copiar, alterar e compartilhar esta ferramenta livremente, desde que o aviso de
licença vá junto. Veja [LICENSE](LICENSE) (em inglês).
