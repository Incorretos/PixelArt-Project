# Plano de melhorias do PixelArt

A proposta é implementar os recursos com código e exemplos próprios, aproveitando o que o estúdio já tem. Os repositórios abaixo são referências de funcionalidades e, quando aplicável, de formatos para interoperabilidade.

## Prioridades

| Ordem | Melhoria | Referência | Como validar | Estado |
| --- | --- | --- | --- | --- |
| 1 | Detectar a grade na importação, sugerir uma paleta e pré-visualizar a limpeza com ajuste manual. | [Pixel-Perfect](https://github.com/ventz/pixel-perfect) e [Pixel Snapper](https://github.com/Hugo-Dz/spritefusion-pixel-snapper) | Comparar em 1:1 com a reconstrução existente. Medir erro de grade em casos com resposta conhecida e revisar olhos, contornos e transparência. | Planejando |
| 2 | Importar uma folha PNG com JSON de animação. Mapear ações, durações e âncoras para quadros editáveis. | [Exportação do Agent Sprite Forge](https://github.com/0x0funky/agent-sprite-forge#engine-exports) | Usar um exemplo original ou autorizado. Conferir os retângulos, a ordem, as durações, os pivôs e o resultado após salvar e reabrir. | Planejando |
| 3 | Melhorar a consistência entre quadros, com opções de ancorar o personagem pelo pé e aplicar a mesma paleta ao clipe. | [Animação do Agent Sprite Forge](https://github.com/0x0funky/agent-sprite-forge#pipeline-master--set--finish--export) | Medir deslocamento indevido e variações de cor. Revisar a passagem do último quadro para o primeiro e se o movimento continua legível. | Planejando |
| 4 | Experimentar efeitos editáveis em uma camada, como brilho, faíscas e corte. | [pixelfx](https://github.com/patch-gg/pixelfx) e [Pixelorama](https://github.com/Orama-Interactive/Pixelorama) | Testar um ataque com efeito original e conferir sua aparência com e sem a camada. | Ideia |

O primeiro teste visual pode usar o cavaleiro do escudo W, que já foi recriado no estúdio. Para incluir sua referência nos testes distribuídos ou no GitHub, confirme a autorização de uso. Os exemplos sintéticos com grade conhecida podem ser gerados localmente para medir a reconstrução.

## Como atualizar este plano

Ao avançar uma melhoria, registre a decisão, o que foi implementado e a evidência. Separe medições reproduzíveis de impressões visuais. Quando um requisito mudar de estado, atualize a [matriz de rastreabilidade](FEATURE_MATRIX.md) e o [histórico](CHANGELOG.md) conforme a mudança.

A importação deve usar dados locais validados e manter a edição em RGBA, as coordenadas por pixel e o núcleo de processamento independente do Qt. O acompanhamento ao vivo pode continuar pelo MCP do estúdio.
