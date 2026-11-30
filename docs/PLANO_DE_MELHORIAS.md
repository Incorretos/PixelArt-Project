# Plano de melhorias do PixelArt

A proposta é implementar os recursos com código e exemplos próprios, aproveitando o que o estúdio já tem. Os repositórios abaixo são referências de funcionalidades e, quando aplicável, de formatos para interoperabilidade.

## Prioridades

| Ordem | Melhoria | Referência | Como validar | Estado |
| --- | --- | --- | --- | --- |
| 1 | Detectar a grade na importação, sugerir uma paleta e pré-visualizar a limpeza com ajuste manual. | [Pixel-Perfect](https://github.com/ventz/pixel-perfect) e [Pixel Snapper](https://github.com/Hugo-Dz/spritefusion-pixel-snapper) | Recuperação exata de grade sintética deslocada e comparação 1:1. Ajuste manual verificado na referência local do cavaleiro W. | Implementado e testado |
| 2 | Importar uma folha PNG com JSON de animação. Mapear ações, durações e âncoras para quadros editáveis. | [Exportação do Agent Sprite Forge](https://github.com/0x0funky/agent-sprite-forge#engine-exports) | Atlas original em duas páginas no formato Forge, round-trip do formato do estúdio, ordem e metadados. | Implementado e testado |
| 3 | Melhorar a consistência entre quadros, com opções de ancorar o personagem pelo pé e aplicar a mesma paleta ao clipe. | [Animação do Agent Sprite Forge](https://github.com/0x0funky/agent-sprite-forge#pipeline-master--set--finish--export) | Posições de apoio, paleta e emenda medidas. Proteções e desfazer verificados. | Implementado e testado |
| 4 | Criar efeitos editáveis em uma camada, como brilho, faíscas e corte. | [pixelfx](https://github.com/patch-gg/pixelfx) e [Pixelorama](https://github.com/Orama-Interactive/Pixelorama) | Três efeitos testados em camada separada. Demonstração local de ataque com corte em cinco quadros. | Implementado e testado |

A referência do cavaleiro do escudo W foi usada somente na verificação local. Os testes distribuídos usam exemplos originais gerados durante a execução. Leia as [medições e a avaliação visual](BENCHMARKS.md#grade-e-animação).

## Como atualizar este plano

Ao avançar uma melhoria, registre a decisão, o que foi implementado e a evidência. Separe medições reproduzíveis de impressões visuais. Quando um requisito mudar de estado, atualize a [matriz de rastreabilidade](FEATURE_MATRIX.md) e o [histórico](CHANGELOG.md) conforme a mudança.

A importação deve usar dados locais validados e manter a edição em RGBA, as coordenadas por pixel e o núcleo de processamento independente do Qt. O acompanhamento ao vivo pode continuar pelo MCP do estúdio.
