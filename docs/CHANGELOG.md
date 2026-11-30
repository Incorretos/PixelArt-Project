# Histórico

## Escala e apoio nas animações

- Os prompts pedem uma prova curta com referência de escala por direção e linha de chão em pixels.
- O estúdio indica os quadros a revisar na aba **Animação** e identifica a folha e a célula durante a importação. A mesma revisão está disponível pelo MCP.
- O alinhamento por contatos marcados move somente os quadros com âncora `apoio`, no eixo vertical.

## Projetos e navegação

- **Abrir projeto** mostra arquivos editáveis `.pixelstudio`. O menu **Arquivo** oferece uma pasta inicial configurável e um comando próprio para importar imagens.
- **Mover vista** no painel **Ferramentas** e a tecla **H** ativam a mão para arrastar o canvas.

## Reprodução da linha do tempo

- No Editor e na aba Animação, o seletor ao lado do botão de reprodução permite tocar o clipe atual ou todos os quadros em sequência.
- O MCP ao vivo aceita `scope="all"` para reproduzir a linha do tempo inteira na janela.

## Estúdio de prompts

- Pedidos novos começam com a descrição em branco. A biblioteca diferencia guias opcionais de exemplos prontos.
- Ajuste de quadros por direção em lote para os movimentos selecionados, com ajuste individual e opção equivalente pelo MCP.
- Configurador com número de folhas, resolução, paleta, movimentos, direções, quadros por ação e detalhes de pouso e ataque.
- Prévia e cópia do pedido completo ou de uma folha. Biblioteca em aba própria e uso de prompts como referência.
- O MCP divulga o fluxo por descrição livre, abre o configurador e importa PNGs transparentes como clipes nativos.

## Animação nativa pelo MCP

- Prévia das poses e montagem de uma ação com ordem e duração próprias, mantendo as camadas e âncoras originais.
- Prévia e aplicação de efeitos em camadas sincronizadas com o quadro de início e uma âncora. Foram incluídos Impacto, Poeira e Chama.
- Reprodução e pausa da ação na janela conectada ao MCP.

## Importação do PixelFX

- Importação de folhas PNG + JSON do PixelFX como quadros editáveis, com transparência, durações e pivô.

## Biblioteca de prompts

- Aba **Prompts** com 17 instruções do estúdio, busca por nome e resumo, prévia e cópia do texto.
- Prompts pessoais em `local/prompts/` no workspace, com filtro de origem e atualização pela janela.

## Direção artística e poses

- Geração por direção artística com alternativas do Retro Diffusion e preparação de PNGs locais.
- Comparação 1:1 de alternativas, retoques multimodais com validação por pixel e aplicação pelo editor ou MCP.
- Poses de repouso, caminhada e ataque com revisão antes da inserção pelo adaptador, ou articulação offline de camadas com pivôs.

## Limpeza de sprites e animação

- Prévia de grade e paleta com comparação em resolução nativa e ajuste manual.
- Importação de PNG + JSON com quadros editáveis, durações e âncoras, incluindo atlas do Agent Sprite Forge 3.0.
- Alinhamento de pés e paleta compartilhada por clipe, com inspeção da emenda na reprodução.
- Brilho, faíscas e corte em camadas independentes por quadro ou em toda a ação.
- Ferramentas disponíveis no estúdio, na CLI e pelo MCP.

## MCP ao vivo

- O MCP stdio opera no documento aberto e acompanha o canvas sem script auxiliar. O modo headless é selecionável.
- O painel registra a atividade do cliente, destaca alterações e permite pausar o acesso.
- O IPC autenticado usa a conta local do sistema e limita as ferramentas aos recursos do estúdio.

## 1.0.0

- Editor nativo RGBA com camadas, máscaras, histórico, checkpoints e animação.
- Visualizações em escalas inteiras com grade, contexto e mapas de diferenças.
- Biblioteca SQLite, busca, perfis, preferências pareadas e sessões retomáveis.
- Geração nativa condicionada, reconstrução, cinco algoritmos de busca e relatório de candidatos.
- CLI, API local com token e MCP stdio com respostas de imagem.
- Adaptadores opcionais multimodais e ONNX, treino categórico discreto e testes de contratos.
- Distribuição Windows, exemplos originais e benchmarks com artefatos reproduzíveis.
