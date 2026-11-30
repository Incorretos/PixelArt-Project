# Arquitetura

| Módulo | Contrato |
| --- | --- |
| document | Projeto editável, frames, camadas, máscaras e operações transacionais em arrays RGBA |
| palette | Codificação indexada sem perda, métricas perceptivas e quantização |
| imaging | PNG nativo, prévias nearest neighbor, animação, spritesheets e exportações |
| analysis | Medições puras sobre uma matriz, acompanhadas de estimativas identificadas |
| generation | Primitivas, materiais, estruturas e reconstrução com sementes reproduzíveis |
| experiments | Candidatos independentes, seleção, objetivos, cancelamento e registro |
| knowledge | SQLite para referências autorizadas, perfis, preferências e memória |
| models | Contratos para vision-language models e modelos de grade opcionais |
| service | Operações documentadas, validação, sincronização e caminhos restritos |
| transport | CLI, JSON-RPC e MCP, com a mesma superfície de ferramentas |
| desktop_mcp e ui/mcp_host | Cliente stdio e servidor IPC privado. Mutações no Qt, inspeções em snapshots e acompanhamento no canvas |
| ui | Janela Qt que usa os contratos de núcleo e executa processamento fora da thread gráfica quando necessário |

A forma canônica é `uint8[altura, largura, 4]` em ordem RGBA, com origem no canto superior esquerdo. Índices de paleta são inteiros separados da própria paleta. A edição opera em coordenadas inteiras e a composição ocorre por alfa. Uma transação confirma mudanças como uma única entrada no histórico ou restaura o estado anterior. Arquivos editáveis têm manifesto JSON versionado com PNGs por camada e máscaras compactadas, gravados por substituição atômica.

Sequência de implementação. Primeiro documento, renderização, contratos de ferramenta e medições. Depois referências, geração e experimentos, integração de modelos, interface e animação. Por fim, verificação dos fluxos e medições nativas. A matriz de rastreabilidade acompanha a especificação integral.

A fronteira NumPy permite substituir algoritmos sem vincular Qt, SQLite ou comunicação ao backend numérico. Um backend nativo adicional depende de um gargalo medido.
