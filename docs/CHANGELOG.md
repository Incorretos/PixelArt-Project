# Histórico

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
