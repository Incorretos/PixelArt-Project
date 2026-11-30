# PROJETO — Pixel Art Intelligence Studio

## 1. Objetivo principal

Desenvolva um programa desktop extremamente avançado para criação, análise, edição, geração e aprimoramento de pixel art real, especialmente sprites de MMORPGs clássicos, como Tibia e outros jogos 2D.

O programa não deve ser apenas um editor de imagens para humanos. Seu principal diferencial deve ser disponibilizar um ambiente de trabalho no qual uma inteligência artificial consiga construir, visualizar, analisar, compreender e modificar sprites de maneira autônoma e iterativa.

O objetivo é superar as limitações dos geradores de imagens convencionais, que geralmente produzem ilustrações em alta resolução simulando pixel art, mas não conseguem reproduzir corretamente a organização de pixels necessária para sprites pequenos.

O programa deverá funcionar tanto como um editor profissional quanto como um laboratório de pesquisa e experimentação de técnicas de geração de pixel art.

A inteligência artificial deverá possuir ferramentas próprias para trabalhar dentro do programa, consultar referências, experimentar hipóteses visuais, modificar pixels, analisar resultados, comparar alternativas e corrigir os próprios erros.

O objetivo não é simplesmente utilizar inteligência artificial dentro de um editor convencional, mas desenvolver um ambiente que amplie efetivamente a capacidade da IA de trabalhar com pixel art real.

## 2. Princípio fundamental

Pixel art não é uma imagem de alta resolução com efeito pixelado.

Um sprite de 32 × 32 possui somente 1.024 posições possíveis de pixels, incluindo as regiões transparentes. Cada pixel pode contribuir para a silhueta, iluminação, profundidade, textura e reconhecimento visual do objeto.

Um sprite profissional pode apresentar agrupamentos de pixels aparentemente estranhos quando ampliado, mas formar um objeto extremamente convincente quando observado em seu tamanho original.

Por exemplo, uma espada de MMORPG em 32 × 32 pode apresentar pixels aparentemente desconexos quando ampliada, mas esses mesmos pixels, observados na resolução original, produzem a percepção de uma lâmina metálica, pedras preciosas, reflexos, profundidade e materiais complexos.

Portanto, o sistema deve avaliar tanto a organização individual dos pixels quanto o resultado visual coletivo.

O programa deverá investigar como artistas conseguem representar objetos complexos utilizando quantidades extremamente limitadas de pixels.

Não confundir qualidade visual em alta resolução com qualidade de um sprite em sua resolução nativa.

Não considerar uma imagem como pixel art real simplesmente porque ela foi reduzida, pixelizada ou ampliada utilizando Nearest Neighbor.

O principal objetivo é construir imagens que funcionem visualmente na resolução para a qual foram projetadas.

## 3. Arquitetura do programa

Desenvolva uma arquitetura modular, híbrida, extensível e preparada para futuras expansões, utilizando Python como linguagem principal e PySide6 (Qt 6) para a interface gráfica desktop.

Considere as seguintes tecnologias conforme as necessidades reais de cada módulo:

- **Python:** linguagem principal, responsável pela coordenação dos módulos, gerenciamento dos projetos, integração com inteligência artificial e lógica geral do programa.
- **PySide6 / Qt 6:** desenvolvimento da interface gráfica desktop, gerenciamento de eventos, ferramentas interativas e renderização da interface.
- **NumPy:** representação e manipulação eficiente de matrizes RGBA, operações vetorizadas e processamento de pixels.
- **Pillow:** importação, exportação, transparência, formatos de imagens, spritesheets e operações básicas de processamento.
- **OpenCV:** análise de imagens, segmentação, contornos, formas, agrupamentos, similaridade e processamento visual.
- **SciPy:** operações matemáticas, análise espacial, otimização, filtros e processamento multidimensional.
- **scikit-image:** análise estrutural, segmentação, métricas visuais, propriedades das imagens e descritores de formas.
- **SQLite:** armazenamento de referências, conhecimento visual, avaliações, preferências, experimentos e históricos.
- **ONNX Runtime:** execução otimizada de modelos especializados de inteligência artificial.
- **Numba:** compilação e aceleração de algoritmos numéricos escritos em Python.
- **C++20/23:** desenvolvimento de módulos nativos quando existirem gargalos de desempenho comprovados.
- **pybind11:** integração entre os módulos Python e C++.
- **CMake:** compilação e gerenciamento dos componentes nativos.
- **OpenMP, SIMD e AVX2:** otimização de processamento paralelo e operações intensivas em módulos nativos.
- **MCP, JSON-RPC, CLI e API local:** comunicação estruturada e controle do programa por agentes de inteligência artificial.
- **PyTorch:** treinamento experimental de modelos especializados em pixel art real, quando necessário.
- **DEAP ou algoritmos evolutivos próprios:** geração, mutação, avaliação e seleção de candidatos visuais.

Não instale ou utilize todas as bibliotecas indiscriminadamente. Avalie a necessidade real de cada dependência.

O programa deverá possuir módulos independentes:

- Motor de edição de pixels.
- Motor de renderização.
- Motor de análise visual.
- Motor de geração procedural.
- Motor de geração assistida por IA.
- Motor de aprimoramento e autocorreção.
- Sistema de referências.
- Sistema de paletas.
- Sistema de avaliação de qualidade.
- Motor de experimentação e evolução visual.
- Sistema de animação.
- Sistema de comunicação com inteligências artificiais.
- Histórico de alterações.
- Interface gráfica.
- Banco de conhecimento visual.
- Sistema de testes, profiling e benchmarks.

Estabeleça contratos bem definidos entre os módulos, permitindo substituir futuramente componentes Python por implementações nativas em C++ sem precisar reconstruir o restante do programa.

Evite concentrar toda a implementação em um único arquivo.

Mantenha a interface gráfica independente dos motores de processamento e geração.

Os motores deverão poder funcionar também sem a interface gráfica aberta, permitindo que agentes externos executem tarefas automatizadas.

Não torne a utilização de um fornecedor específico de inteligência artificial obrigatória. Utilize uma arquitetura de adaptadores que permita integrar diferentes modelos locais e remotos.

## 4. Motor de pixel art real

Todas as imagens devem ser representadas internamente por matrizes reais de pixels RGBA.

Suportar resoluções como:

- 8 × 8.
- 16 × 16.
- 24 × 24.
- 32 × 32.
- 48 × 48.
- 64 × 64.
- 96 × 96.
- 128 × 128.
- Resoluções personalizadas, inclusive não quadradas.

Cada posição da matriz deverá poder ser consultada, modificada, removida, substituída ou analisada individualmente.

A IA deve conseguir manipular diretamente essa matriz, sem depender de desenhos SVG, ilustrações vetoriais ou imagens de alta resolução.

O sistema deve oferecer ferramentas para:

- Inserir e remover pixels.
- Substituir cores.
- Desenhar linhas pixeladas.
- Preencher regiões.
- Manipular agrupamentos de pixels.
- Alterar contornos.
- Modificar sombras e iluminação.
- Ajustar regiões específicas.
- Espelhar áreas.
- Deslocar grupos de pixels.
- Preservar regiões aprovadas.
- Combinar elementos de diferentes sprites autorizados.
- Comparar modificações antes e depois.

Todas as operações devem respeitar a resolução nativa do sprite.

Implemente também operações em lote, permitindo que a IA modifique diversos pixels através de um único comando, evitando milhares de chamadas individuais desnecessárias.

O sistema deverá oferecer representação RGBA, representação indexada por paleta e mecanismos de conversão entre essas representações sem perda indevida de informação.

Permita configurar a transparência como binária ou gradual, dependendo das exigências do estilo e do motor de jogo.

A utilização de antialiasing deverá ser uma decisão explícita. Não aplique suavização ou interpolação automaticamente durante a edição.

## 5. Ferramentas de comunicação com a IA

Crie uma API local e uma interface de comandos que permitam que uma IA controle o programa programaticamente.

Implemente, entre outras, ferramentas equivalentes a:

- `create_sprite`
- `load_sprite`
- `get_pixel`
- `set_pixel`
- `set_pixels`
- `get_pixel_matrix`
- `get_region`
- `replace_color`
- `draw_pixel_line`
- `fill_region`
- `analyze_sprite`
- `analyze_palette`
- `analyze_silhouette`
- `analyze_pixel_clusters`
- `analyze_lighting`
- `detect_pixel_artifacts`
- `compare_sprites`
- `generate_variation`
- `render_preview`
- `get_visual_feedback`
- `lock_region`
- `undo`
- `redo`
- `save_sprite`

Além dessas ferramentas iniciais, considere implementar:

- `get_sprite_metadata`
- `get_connected_components`
- `get_color_adjacency`
- `get_pixel_neighborhood`
- `get_silhouette_mask`
- `get_region_statistics`
- `get_pixel_cluster`
- `modify_pixel_cluster`
- `find_similar_references`
- `analyze_material`
- `analyze_perspective`
- `create_palette`
- `quantize_palette`
- `create_candidate`
- `mutate_candidate`
- `evaluate_candidate`
- `rank_candidates`
- `compare_native_resolution`
- `get_pixel_diff`
- `apply_pixel_patch`
- `revert_pixel_patch`
- `unlock_region`
- `get_locked_regions`
- `create_checkpoint`
- `restore_checkpoint`
- `start_generation_experiment`
- `get_experiment_results`
- `cancel_experiment`
- `export_sprite`
- `get_animation_frames`
- `analyze_frame_consistency`

A IA deve conseguir executar essas ferramentas por meio de comandos estruturados, JSON, CLI, API local ou servidor MCP.

Cada ferramenta deverá retornar informações úteis, incluindo o estado atualizado do sprite, erros, coordenadas afetadas e métricas relevantes.

A IA não deve precisar recriar uma imagem inteira para corrigir um único detalhe.

Implemente um sistema de operações transacionais, permitindo aplicar um conjunto de modificações, analisar o resultado e confirmar ou reverter todas as alterações.

As ferramentas deverão possuir documentação, esquemas de argumentos, validação de entradas e exemplos reais de utilização.

O programa deverá fornecer informações visuais à IA, incluindo:

- Imagem real na resolução original.
- Imagem ampliada sem interpolação.
- Matriz de pixels.
- Paleta.
- Coordenadas.
- Mapa de regiões.
- Mapa de agrupamentos.
- Diferenças entre versões.
- Metadados relevantes.

Quando o modelo utilizado possuir capacidade multimodal, permita enviar essas imagens diretamente para análise visual.

Não limite a comunicação com a IA a relatórios textuais ou matrizes numéricas. Ela precisa ter acesso ao resultado visual real.

O servidor MCP e as demais interfaces devem utilizar permissões adequadas, validação de caminhos de arquivos e controle sobre operações externas.

## 6. Sistema de visualização múltipla

O programa deverá apresentar simultaneamente o mesmo sprite em diferentes escalas:

- Resolução original, 1:1.
- Ampliação de 2×.
- Ampliação de 4×.
- Ampliação de 8×.
- Ampliação de 16×.
- Ampliação de 32×.

Utilize Nearest Neighbor nas ampliações destinadas à inspeção de pixels, sem interpolação ou suavização.

Permita visualizar o sprite sobre diferentes fundos:

- Transparente.
- Branco.
- Preto.
- Cinza.
- Cenário de MMORPG.
- Inventário.
- Interface de jogo.
- Ambiente personalizado.

A IA também deverá receber essas diferentes visualizações como imagens reais para analisar o resultado.

A visualização em 1:1 deve ser prioritária para avaliar a legibilidade.

Permita a comparação simultânea entre:

- Sprite original.
- Sprite em edição.
- Referências.
- Versões alternativas.
- Versões aprovadas anteriormente.

Crie um modo de teste contextual no qual o sprite possa ser visualizado junto de outros objetos, personagens ou itens de inventário.

Um objeto que parece bonito isoladamente pode não combinar com o restante dos sprites do jogo.

O sistema deverá permitir verificar se a imagem continua reconhecível quando observada rapidamente e quando inserida em um ambiente visualmente mais complexo.

Implemente também uma visualização ampliada com grade e coordenadas opcionais, permitindo que a IA e o usuário identifiquem posições específicas.

## 7. Engenharia reversa visual de sprites

Crie um módulo extremamente avançado capaz de estudar sprites existentes fornecidos como referência.

Ao importar uma imagem, o programa deverá identificar:

- Dimensões reais.
- Quantidade de pixels visíveis.
- Área transparente.
- Paleta utilizada.
- Frequência de cada cor.
- Distribuição espacial das cores.
- Espessura dos contornos.
- Direção provável da iluminação.
- Agrupamentos de pixels.
- Silhueta.
- Distribuição de sombras.
- Distribuição de reflexos.
- Perspectiva aparente.
- Nível de contraste.
- Densidade de detalhes.
- Proporção entre regiões claras e escuras.
- Padrões de linhas diagonais.
- Texturas.
- Simetria e assimetria.
- Transições entre materiais.

O objetivo não é apenas copiar uma referência, mas compreender sua linguagem visual.

Por exemplo, ao analisar diversas espadas de 32 × 32, o sistema deve conseguir identificar características recorrentes utilizadas para representar lâminas, cabos, metais, pedras preciosas e reflexos.

Implemente mecanismos para investigar:

- Quais pixels são responsáveis pela percepção do contorno.
- Quais agrupamentos representam iluminação.
- Quais padrões produzem sensação de volume.
- Como diferentes materiais são representados em pequenas resoluções.
- Como artistas simplificam objetos complexos.
- Como são utilizadas cores intermediárias.
- Como reflexos são posicionados.
- Como a orientação do objeto influencia os agrupamentos de pixels.
- Como a espessura aparente é representada em diagonais.

Sempre diferencie medições objetivas de interpretações estimadas.

Por exemplo, a quantidade de cores pode ser medida com precisão, enquanto a direção da iluminação e a identificação de materiais podem depender de inferência visual.

O programa deverá registrar o grau de confiança das interpretações quando aplicável.

## 8. Análise de agrupamentos de pixels — Pixel Clusters

Implemente um sistema especializado em Pixel Clusters.

A qualidade de um sprite frequentemente depende mais da organização dos agrupamentos de pixels do que dos pixels individuais.

O sistema deve detectar e analisar:

- Pixels isolados.
- Agrupamentos conectados.
- Regiões de sombra.
- Regiões de iluminação.
- Linhas diagonais.
- Escadas de pixels.
- Ruídos visuais.
- Jagged lines.
- Banding.
- Dithering.
- Contornos excessivamente grossos.
- Contornos inconsistentes.
- Regiões visualmente confusas.
- Transições abruptas de tonalidade.

Não trate automaticamente toda irregularidade como defeito.

Alguns pixels aparentemente deslocados são fundamentais para criar reflexos, texturas, profundidade e detalhes perceptivos na resolução original.

A ferramenta deverá apresentar essas características como informações para avaliação, e não aplicar correções destrutivas indiscriminadamente.

Implemente suporte a diferentes critérios de conectividade, incluindo vizinhança de quatro e oito direções.

Permita analisar agrupamentos considerando:

- Igualdade exata de cores.
- Similaridade perceptiva entre cores.
- Brilho.
- Saturação.
- Proximidade espacial.
- Conexão entre regiões.
- Função visual estimada.
- Relação com contornos e materiais.

Implemente visualizações que permitam destacar cada agrupamento individualmente.

A IA deverá conseguir selecionar, preservar, remover, substituir, deslocar ou modificar um agrupamento inteiro, evitando reconstruir o objeto por completo.

## 9. Banco de conhecimento visual

Desenvolva um sistema que permita importar e organizar coleções de sprites autorizados para estudo.

Categorias iniciais:

- Espadas.
- Machados.
- Arcos.
- Cajados.
- Escudos.
- Capacetes.
- Armaduras.
- Botas.
- Anéis.
- Amuletos.
- Poções.
- Mochilas.
- Monstros.
- NPCs.
- Personagens.
- Plantas.
- Árvores.
- Pedras.
- Paredes.
- Pisos.
- Objetos decorativos.

Cada sprite deverá possuir metadados, análises, características visuais e informações sobre sua origem e licença.

Implemente busca por características visuais e similaridade.

Exemplos:

- Encontrar espadas com iluminação superior esquerda.
- Encontrar escudos com contorno preto.
- Encontrar objetos metálicos com até 12 cores.
- Encontrar monstros com silhuetas semelhantes.
- Encontrar sprites com determinado estilo de sombreamento.

O sistema deverá construir perfis visuais a partir dessas referências, permitindo utilizá-los na geração de novos sprites originais.

Utilize SQLite para armazenar metadados, classificações, relações, resultados de análises, avaliações e históricos.

As imagens poderão ser armazenadas em uma biblioteca organizada, com identificadores únicos e mecanismos de verificação de integridade.

Implemente detecção de duplicatas e controle de versões das análises.

Cada perfil visual poderá conter informações como:

- Resolução predominante.
- Paletas recorrentes.
- Perspectiva.
- Direção da iluminação.
- Estilo de contorno.
- Nível de contraste.
- Materiais.
- Densidade de detalhes.
- Proporções.
- Padrões de agrupamentos.
- Características específicas da categoria.

Permita criar perfis gerais de estilo e perfis especializados para categorias diferentes.

Uma espada metálica, uma árvore, uma poção e um monstro podem exigir regras visuais completamente diferentes, mesmo pertencendo ao mesmo jogo.

O programa deverá utilizar referências como fonte de conhecimento visual, não como autorização automática para copiar ou redistribuir imagens protegidas.

## 10. Sistema inteligente de geração

Implemente múltiplos métodos de geração de sprites.

### Método A — Construção direta pela IA

A IA cria e modifica a matriz de pixels utilizando as ferramentas disponibilizadas.

Ela deverá poder trabalhar por etapas, utilizando coordenadas, regiões, agrupamentos e paletas, visualizando o resultado entre as operações.

### Método B — Construção procedural

Geração baseada em formas, silhuetas, materiais, regras de iluminação, perspectiva e paletas.

Permita combinar primitivas, estruturas, padrões e regras especializadas por categoria.

### Método C — Geração assistida por referências

O sistema analisa sprites de referência e utiliza suas características gerais para construir novos objetos.

A geração deverá utilizar perfis de estilo, proporções, materiais, paletas e padrões visuais, sem simplesmente copiar os pixels de outro sprite.

### Método D — Geração por modelos especializados

Permita integrar futuramente modelos treinados especificamente para pixel art em resolução nativa, incluindo modelos que trabalhem diretamente com grades de pixels ou tokens de cores.

Considere modelos autorregressivos, modelos discretos, modelos de difusão, arquiteturas especializadas e outras técnicas relevantes.

Utilize ONNX Runtime quando houver modelos compatíveis e benefícios comprovados.

Utilize PyTorch para experimentação e treinamento quando necessário.

### Método E — Geração híbrida

Combine diferentes métodos de geração, análise, edição e avaliação.

Por exemplo, utilizar geração procedural para produzir uma silhueta, um modelo especializado para sugerir detalhes, e uma IA multimodal para avaliar e corrigir o resultado.

### Método F — Reconstrução de imagens

Permita importar uma imagem maior e reconstruí-la como pixel art real.

Não utilize apenas redimensionamento. Analise a imagem, sua silhueta, materiais, cores e elementos essenciais, reconstruindo sua representação na resolução desejada.

Implemente uma versão convencional baseada em redimensionamento e quantização apenas como referência comparativa e ponto de partida experimental.

### Método G — Geração condicionada por estruturas

Permita gerar sprites a partir de:

- Silhuetas.
- Esqueletos geométricos.
- Mapas de iluminação.
- Mapas de materiais.
- Máscaras semânticas.
- Mapas de regiões.
- Paletas predefinidas.
- Partes bloqueadas.
- Proporções.
- Orientações e perspectivas.

A IA deverá conseguir especificar quais características devem permanecer constantes e quais podem variar.

### Método H — Geração evolutiva

Permita gerar uma população de candidatos, aplicar mutações controladas e selecionar as melhores alternativas segundo múltiplos critérios.

Não restrinja o sistema a um único método de geração.

Os métodos deverão ser independentes, comparáveis e combináveis.

## 11. Geração iterativa e autocorreção

Este é um dos recursos mais importantes do projeto.

A IA deverá possuir um ciclo de trabalho automatizado:

1. Interpretar o pedido.
2. Selecionar referências relevantes.
3. Definir resolução e perspectiva.
4. Construir a silhueta inicial.
5. Definir a paleta.
6. Preencher as regiões principais.
7. Adicionar sombras.
8. Adicionar iluminação.
9. Adicionar detalhes essenciais.
10. Renderizar o sprite em diferentes escalas.
11. Analisar o resultado visual.
12. Identificar problemas.
13. Modificar regiões específicas.
14. Comparar com a versão anterior.
15. Repetir o processo até atingir os critérios definidos ou o limite de iterações.
16. Salvar as melhores versões.

O sistema deverá permitir configurar o número máximo de iterações, orçamento computacional, tempo de execução e critérios de encerramento.

Não considerar uma geração concluída apenas porque uma imagem foi produzida.

Cada iteração deverá registrar:

- Versão de origem.
- Alterações realizadas.
- Regiões afetadas.
- Objetivo da alteração.
- Métricas anteriores.
- Métricas posteriores.
- Avaliação visual.
- Motivo para manter ou rejeitar a alteração.

Implemente mecanismos de rollback.

Se uma modificação piorar o resultado, a IA deverá poder retornar à versão anterior.

Não force todas as iterações a partir do último candidato. Permita explorar diferentes ramificações do histórico.

Uma versão anterior pode ser uma base melhor para determinada alteração.

Permita interromper a geração, aprovar resultados intermediários e retomar uma sessão posteriormente.

A IA deverá reconhecer quando não consegue melhorar um resultado, evitando ciclos repetitivos de modificações que não produzem benefício real.

## 12. Sistema de avaliação de qualidade

Implemente um motor de avaliação que considere múltiplos fatores:

- Reconhecimento visual em resolução nativa.
- Clareza da silhueta.
- Coerência da iluminação.
- Qualidade do contraste.
- Organização das cores.
- Legibilidade de detalhes.
- Compatibilidade com o estilo selecionado.
- Complexidade adequada à resolução.
- Consistência da perspectiva.
- Coerência dos materiais.
- Preservação da transparência.
- Similaridade estilística com referências.
- Originalidade visual.

Combine métricas computacionais com avaliação de modelos multimodais e avaliação humana.

Nenhuma métrica isolada deve determinar se um sprite é bom ou ruim.

O sistema deve conseguir comparar várias versões, registrar os motivos das modificações e selecionar candidatos promissores.

Implemente avaliações específicas por categoria.

Exemplos:

Uma espada deverá ser avaliada considerando lâmina, cabo, guarda, orientação, material e reconhecimento geral.

Uma poção deverá ser avaliada considerando recipiente, líquido, transparência, gargalo, contraste e silhueta.

Uma árvore deverá ser avaliada considerando copa, tronco, agrupamentos de folhas, iluminação e compatibilidade com o ambiente.

Um personagem deverá ser avaliado considerando proporções, anatomia estilizada, equipamentos, orientação e consistência entre frames.

Utilize pesos configuráveis para os diferentes critérios.

Implemente comparações pareadas, nas quais a IA ou o usuário escolhe qual de dois candidatos apresenta melhor resultado.

Avaliações subjetivas devem ser tratadas como preferências ou estimativas, e não como verdades matemáticas.

Sempre que possível, utilize avaliadores independentes do sistema responsável pela geração, reduzindo o risco de o gerador favorecer os próprios resultados.

Não invente pontuações de qualidade sem um mecanismo real de cálculo ou avaliação.

## 13. Sistema de experimentação automática

Permita que a IA gere diversas alternativas do mesmo objeto.

Por exemplo:

Gerar 30 versões de uma espada de cristal azul, todas em 32 × 32, variando:

- Silhueta.
- Largura da lâmina.
- Formato do cabo.
- Contraste.
- Paleta.
- Distribuição das sombras.
- Posicionamento dos reflexos.

Depois, analisar as versões, selecionar as mais promissoras e realizar novas gerações a partir delas.

Implemente um sistema experimental de evolução visual, utilizando mutações controladas, seleção de candidatos e preservação das características aprovadas.

As alterações devem ser reversíveis e comparáveis.

Permita testar técnicas como:

- Algoritmos genéticos.
- Estratégias evolutivas.
- Simulated Annealing.
- Busca local.
- Busca em feixe — Beam Search.
- Otimização multiobjetivo.
- Mutações orientadas por regiões.
- Mutações orientadas por materiais.
- Combinação de candidatos.
- Seleção por diversidade.
- Preservação de características aprovadas.

Utilize DEAP ou implementações próprias quando adequado.

Implemente diferentes intensidades de mutação:

- Alterações mínimas em poucos pixels.
- Alterações em agrupamentos.
- Alterações na paleta.
- Alterações nos reflexos.
- Alterações nas proporções.
- Alterações estruturais.
- Alterações completas de silhueta, quando autorizadas.

Não utilize mutações totalmente aleatórias como única estratégia.

As mutações deverão poder respeitar a estrutura do objeto e as relações visuais entre seus componentes.

Permita configurar sementes aleatórias, garantindo a reprodução de experimentos.

Armazene não apenas os melhores resultados, mas também informações sobre candidatos rejeitados e os motivos de sua rejeição.

## 14. Editor gráfico avançado

O programa também deverá funcionar como um editor profissional para humanos.

Implementar:

- Lápis.
- Borracha.
- Conta-gotas.
- Seleção retangular.
- Seleção livre.
- Preenchimento.
- Camadas.
- Máscaras.
- Bloqueio de regiões.
- Simetria.
- Grade de pixels.
- Histórico.
- Desfazer e refazer.
- Paletas personalizadas.
- Substituição inteligente de cores.
- Edição de sombras.
- Comparação entre versões.
- Visualização de pixels alterados pela IA.
- Aprovação e rejeição de alterações.

Permita que o usuário selecione uma região específica e dê instruções à IA.

Exemplos:

- Melhore somente a lâmina.
- Preserve o cabo.
- Diminua a quantidade de cores.
- Deixe o metal mais convincente.
- Aumente ligeiramente o contraste.
- Corrija somente os reflexos.
- Preserve exatamente a silhueta.
- Faça cinco variações dessa região.

A IA deverá respeitar as regiões bloqueadas e não modificar partes não autorizadas.

Implemente bloqueios específicos:

- Bloqueio de posição.
- Bloqueio de cor.
- Bloqueio de transparência.
- Bloqueio de silhueta.
- Bloqueio de paleta.
- Bloqueio de agrupamentos.
- Bloqueio de camadas.
- Bloqueio de componentes semânticos.

Por exemplo, o usuário poderá aprovar definitivamente o cabo de uma espada, permitindo que a IA trabalhe apenas na lâmina.

Permita visualizar as alterações da IA através de sobreposições e mapas de diferenças que possam ser ativados e desativados.

O usuário deverá poder aprovar alterações individualmente ou em conjunto.

## 15. Sistema de animação e spritesheets

Implemente ferramentas para criação de sprites animados reais.

Suportar:

- Spritesheets.
- Onion skin.
- Linha do tempo.
- Edição individual de frames.
- Animações de caminhada.
- Ataques.
- Magias.
- Movimento idle.
- Efeitos visuais.
- Animações de morte.
- Personagens em quatro e oito direções.
- Controle de duração dos frames.
- Visualização em loop.

A IA deverá analisar a consistência entre os frames, evitando alterações aleatórias de cores, proporções, equipamentos e anatomia.

Permita bloquear características que precisam permanecer constantes durante a animação.

Implemente mecanismos de análise temporal para detectar:

- Tremulação indesejada de pixels.
- Alterações inconsistentes de paleta.
- Mudanças involuntárias de proporções.
- Deslocamentos indesejados.
- Variações na iluminação.
- Desaparecimento de equipamentos.
- Inconsistência de materiais.
- Alterações acidentais na silhueta.

Permita definir pontos de ancoragem, pivôs, posição dos pés e origem do sprite.

Suporte diferentes organizações de spritesheets, incluindo grades personalizadas, separação por direção e agrupamento por tipo de animação.

O sistema deverá exportar metadados relacionados às animações, posições, duração dos frames e organização das imagens.

Não utilize interpolação suave convencional como substituto para criação de frames de pixel art.

Cada frame deverá ser uma imagem válida em sua resolução nativa.

## 16. Sistema de aprendizado

Implemente um mecanismo de aprendizado baseado nas avaliações do usuário.

O usuário poderá indicar:

- Sprite aprovado.
- Sprite rejeitado.
- Paleta aprovada.
- Silhueta aprovada.
- Sombreamento inadequado.
- Excesso de detalhes.
- Falta de contraste.
- Incompatibilidade com determinado estilo.

Armazene essas informações e utilize-as para melhorar o ranqueamento, a seleção de referências e as instruções enviadas aos modelos nas futuras gerações.

Não confunda armazenamento de preferências com treinamento real de redes neurais.

O treinamento ou fine-tuning deverá ser um módulo opcional, com datasets autorizados, validação independente e possibilidade de utilizar hardware externo.

Permita criar perfis de preferências específicos para:

- Usuários.
- Projetos.
- Jogos.
- Categorias de sprites.
- Resoluções.
- Estilos visuais.
- Tipos de materiais.

O programa deverá aprender que diferentes projetos podem exigir características completamente diferentes.

Investigue técnicas de aprendizado de preferências, avaliação pareada, ranqueamento e Active Learning.

Permita que o sistema solicite avaliações humanas quando existirem candidatos visualmente próximos ou quando a confiança da avaliação automática for baixa.

Mantenha os seguintes conceitos separados:

1. Memória de preferências.
2. Banco de conhecimento visual.
3. Ajuste de parâmetros.
4. Aprendizado estatístico.
5. Treinamento de modelos.
6. Fine-tuning.
7. Aprendizado de mecanismos de ranqueamento.

Não apresente esses mecanismos como equivalentes.

## 17. Interface gráfica

Crie uma interface moderna, minimalista e profissional, inspirada na organização visual de aplicativos como Codex, ChatGPT, Aseprite e ferramentas profissionais de desenvolvimento.

Evite:

- Excesso de bordas.
- Sombras desnecessárias.
- Cartões dentro de cartões.
- Gradientes decorativos.
- Textos desnecessários.
- Botões gigantes.
- Espaços vazios sem propósito.
- Excesso de arredondamento.
- Poluição visual.
- Divisórias em todos os elementos.
- Efeitos visuais que prejudiquem o desempenho.

Utilize uma interface desktop limpa, compacta, com boa hierarquia visual, ícones consistentes, controles discretos e painéis redimensionáveis.

Organize a interface em:

### Sidebar esquerda

Ferramentas, projetos, biblioteca, referências e categorias.

### Área central

Editor de pixels, canvas, grade, comparação visual, visualizações em diferentes escalas e histórico.

### Sidebar direita

Propriedades, paleta, análise de qualidade, referências utilizadas e configurações de geração.

### Painel de IA

Conversa com a inteligência artificial, instruções, acompanhamento das operações, comparação de propostas e aprovação de modificações.

### Painel inferior

Versões geradas, frames de animação, histórico e registros de execução.

Ofereça tema claro e escuro.

Permita ocultar, redimensionar e reorganizar painéis.

Implemente modos de trabalho específicos:

- Editor.
- Análise.
- Biblioteca.
- Geração.
- Comparação.
- Animação.
- Laboratório experimental.

Não crie janelas independentes desnecessárias quando a função puder ser integrada de maneira organizada à interface principal.

A interface deverá apresentar apenas as informações relevantes ao contexto atual, mantendo funções avançadas acessíveis sem poluir o fluxo de trabalho principal.

A visualização na resolução original deverá permanecer facilmente acessível durante a edição e a geração.

## 18. Exportação

Suportar:

- PNG com transparência.
- GIF animado.
- Spritesheets.
- ICO para ícones de aplicativos.
- Matrizes JSON de pixels.
- Paletas.
- Projetos editáveis.
- Exportação em lote.
- Ampliações por Nearest Neighbor.

Preserve rigorosamente a resolução nativa, as cores e a transparência durante a exportação, respeitando as limitações de cada formato.

Quando um formato não suportar alguma característica do projeto, informe explicitamente a limitação.

Permita exportar também:

- Metadados de spritesheets.
- Coordenadas dos frames.
- Mapas de materiais.
- Máscaras.
- Mapas de iluminação.
- Mapas de diferenças.
- Resultados de análises.
- Relatórios de experimentos.
- Dados de paletas.
- Histórico de versões.
- Arquivos de configuração.
- Datasets autorizados para treinamento.

Implemente exportações compatíveis com diferentes motores de jogos, quando necessário.

Não redimensione automaticamente um sprite durante a exportação sem autorização.

Garanta que arquivos PNG em resolução nativa possam ser importados novamente sem alterações nos pixels.

## 19. Desempenho e arquitetura híbrida

O programa deverá funcionar eficientemente em computadores modestos, sem exigir obrigatoriamente uma GPU moderna.

As funções básicas de edição, análise e gerenciamento deverão funcionar localmente.

Priorize:

- Operações vetorizadas com NumPy.
- Processamento nativo através de OpenCV.
- Compilação de algoritmos críticos com Numba.
- Processamento paralelo de candidatos independentes.
- Reutilização de buffers de memória.
- Cache de análises e referências.
- Análise incremental de regiões modificadas.
- Carregamento sob demanda.
- Processamento em lote.
- Tarefas assíncronas e canceláveis.
- Separação entre processamento computacional e interface gráfica.
- Minimização de conversões e cópias desnecessárias de imagens.

Evite loops Python individuais para operações intensivas sobre grandes quantidades de pixels quando existirem alternativas vetorizadas ou nativas mais eficientes.

Implemente ferramentas de profiling e benchmarks desde o início.

Caso sejam identificados gargalos que não possam ser resolvidos eficientemente com as bibliotecas existentes, implemente os respectivos algoritmos em C++20/23, utilizando pybind11 para integração com Python.

Utilize CMake para gerenciamento dos componentes nativos.

Considere OpenMP, SIMD e AVX2 quando houver benefícios comprovados.

Não torne AVX2 obrigatório para computadores que não possuam suporte a essa tecnologia. Implemente alternativas compatíveis quando necessário.

O sistema deverá funcionar inicialmente em CPU, mas permitir aceleração por GPU quando disponível e compatível.

A arquitetura deverá permitir a substituição progressiva de módulos por versões otimizadas, sem alterar os contratos de comunicação ou comprometer funcionalidades existentes.

Modelos pesados de inteligência artificial poderão ser executados localmente, em servidores remotos ou através de APIs externas.

Considere as limitações do GIL ao planejar paralelização em Python.

Utilize threads, processos independentes ou processamento nativo conforme a natureza de cada operação.

Evite a criação de múltiplos sistemas de paralelização concorrentes que provoquem excesso de threads e degradação de desempenho.

Evite executar análises completas a cada alteração individual de pixel.

Permita configurar limites de:

- Uso de CPU.
- Quantidade de workers.
- Memória.
- Tempo de processamento.
- Candidatos simultâneos.
- Iterações.
- Chamadas de modelos externos.
- Orçamento financeiro das APIs.

Não realize otimizações prematuras.

Utilize medições reais de tempo de execução, CPU, GPU, memória e throughput para identificar os gargalos prioritários.

Manipular um único sprite de 32 × 32 é uma operação extremamente pequena. A arquitetura deverá considerar que os principais gargalos provavelmente estarão na geração em massa, avaliação, modelos de IA, análise de grandes bibliotecas e experimentos evolutivos.

## 20. Validação e testes

Crie uma suíte de testes que valide:

- Alteração individual de pixels.
- Preservação da resolução.
- Preservação da transparência.
- Bloqueio de regiões.
- Histórico de alterações.
- Importação e exportação sem perda.
- Consistência de paletas.
- Comparação de versões.
- Comunicação com a IA.
- Geração e edição de frames.
- Ciclos automatizados de autocorreção.

Crie também benchmarks visuais utilizando objetos em 16 × 16, 32 × 32 e 64 × 64.

Compare a geração direta em pixels com a conversão convencional de imagens de alta resolução.

Documente resultados reais, limitações e falhas encontradas, sem inventar métricas de qualidade.

Implemente:

- Testes unitários.
- Testes de integração.
- Testes de regressão.
- Testes de desempenho.
- Testes de preservação de arquivos.
- Testes de determinismo.
- Testes dos contratos entre módulos.
- Testes de comunicação MCP e API.
- Testes da interface gráfica.
- Testes de recuperação após falhas.
- Testes de cancelamento de tarefas.
- Testes de execução prolongada.
- Testes de consistência entre implementações Python e C++.

Crie conjuntos de sprites de referência autorizados para validar os diferentes algoritmos.

Separe referências utilizadas durante o desenvolvimento de referências destinadas à validação de modelos, quando houver treinamento.

Implemente testes visuais automatizados para verificar se atualizações no programa não alteram indevidamente os resultados de algoritmos existentes.

Utilize comparações de pixels para operações determinísticas e avaliações perceptivas para tarefas que envolvam geração ou reconstrução visual.

## 21. Diretrizes para implementação

Antes de começar a escrever código, desenvolva a arquitetura, os contratos entre módulos, o formato interno dos sprites e o plano de implementação.

Divida o desenvolvimento em etapas funcionais.

Comece pelo motor de pixels, editor básico, ferramentas de comunicação com a IA, visualização em resolução nativa e sistema de análise.

Depois implemente geração iterativa, banco de conhecimento visual, experimentação automática, animação e modelos especializados.

Não crie funcionalidades falsas, botões decorativos sem implementação, respostas simuladas de IA ou placeholders apresentados como recursos concluídos.

Não declare que o sistema possui capacidade de aprendizado, compreensão visual ou geração autônoma sem que essas capacidades estejam efetivamente implementadas e testadas.

O objetivo final é construir uma ferramenta que permita à inteligência artificial trabalhar como um verdadeiro artista de pixel art, utilizando ferramentas especializadas, referências, análise visual, experimentação e correção contínua.

Desenvolva o projeto de forma incremental, mas mantenha todos os requisitos no planejamento.

Não remova funcionalidades futuras do planejamento apenas porque ainda não serão implementadas na primeira etapa.

Priorize inicialmente a construção de um núcleo funcional que possa ser utilizado e testado de maneira real.

## 22. Técnicas avançadas de análise e geração de pixel art

Esta seção deverá orientar a investigação e a implementação de algoritmos especializados.

Não limite o programa a filtros convencionais de processamento de imagens.

Investigue as técnicas abaixo, realizando testes comparativos para determinar quais produzem benefícios reais na geração de sprites.

### 22.1. Connected Component Analysis

Utilize análise de componentes conectados para identificar agrupamentos de pixels e regiões estruturalmente relacionadas.

Aplicações:

- Identificar silhuetas.
- Separar componentes.
- Detectar pixels isolados.
- Identificar regiões desconectadas.
- Analisar agrupamentos de sombras.
- Analisar regiões de iluminação.
- Identificar detalhes de materiais.

Considere conectividade de quatro e oito direções.

### 22.2. Distance Transform

Utilize transformadas de distância para analisar a distribuição espacial dos pixels.

Aplicações:

- Estimar espessura de objetos.
- Identificar regiões internas.
- Analisar contornos.
- Gerar camadas de sombra.
- Estimar a distância de um pixel até a borda.
- Auxiliar na construção de volume.
- Investigar proporções.

Por exemplo, uma lâmina de espada poderá ser analisada para determinar sua espessura em diferentes regiões.

### 22.3. Skeletonization

Utilize esqueletização para extrair a estrutura central de formas e objetos.

Aplicações:

- Espadas.
- Cajados.
- Lanças.
- Galhos.
- Membros de personagens.
- Estruturas alongadas.
- Objetos com ramificações.

A estrutura central poderá auxiliar na geração de novas silhuetas, preservando características fundamentais.

### 22.4. Graph-Based Pixel Analysis

Represente pixels e agrupamentos como estruturas de grafos.

Cada pixel ou agrupamento poderá ser representado como um nó, enquanto as conexões poderão representar:

- Vizinhança.
- Similaridade de cor.
- Continuidade espacial.
- Relações de iluminação.
- Relações estruturais.
- Proximidade com contornos.
- Pertencimento provável ao mesmo material.

Investigue o uso de grafos para compreender a organização interna dos sprites e orientar mutações inteligentes.

### 22.5. Shape Descriptors

Implemente descritores de formas para comparar silhuetas e estruturas.

Considere:

- Área.
- Perímetro.
- Centroide.
- Proporção.
- Orientação.
- Compactação.
- Convexidade.
- Momentos de imagem.
- Momentos de Hu.
- Projeções horizontais e verticais.
- Descritores de contorno.

Utilize essas informações para localizar referências semelhantes, comparar candidatos e preservar características essenciais durante a geração.

### 22.6. CIELAB e OKLab

Investigue espaços de cores orientados à percepção humana.

Não limite toda a análise de cores ao RGB convencional.

Utilize CIELAB, OKLab e métricas de diferença perceptiva de cores quando apropriado.

Aplicações:

- Identificar cores visualmente próximas.
- Analisar contraste perceptivo.
- Criar paletas coerentes.
- Agrupar tonalidades.
- Identificar sombras.
- Identificar destaques.
- Ajustar saturação.
- Melhorar a transição entre materiais.

Não utilize essas métricas como substituto absoluto para avaliação visual.

### 22.7. Color Quantization

Implemente quantização de cores para criar e otimizar paletas limitadas.

Investigue:

- Median Cut.
- Octree Quantization.
- K-Means.
- Quantização perceptiva.
- Quantização condicionada por regiões.
- Quantização com cores protegidas.
- Quantização baseada em materiais.

Permita reduzir uma paleta preservando os pixels visualmente mais importantes.

Uma cor pouco utilizada pode representar um reflexo essencial. Portanto, não elimine cores apenas com base em sua frequência.

### 22.8. Cellular Automata

Investigue autômatos celulares para geração procedural e aprimoramento de estruturas.

Possíveis aplicações:

- Folhagens.
- Texturas naturais.
- Rochas.
- Fogo.
- Magias.
- Terrenos.
- Materiais orgânicos.
- Agrupamentos de pixels.
- Crescimento controlado de regiões.

Permita definir regras personalizadas de vizinhança e evolução.

Não utilize autômatos celulares indiscriminadamente em objetos nos quais não produzam benefícios.

### 22.9. Genetic Algorithms

Implemente experimentos com algoritmos genéticos e estratégias evolutivas.

Cada candidato poderá ser representado por:

- Matriz indexada de pixels.
- Estrutura de regiões.
- Paleta.
- Parâmetros procedurais.
- Silhueta.
- Configuração de materiais.
- Configuração de iluminação.

Permita mutações, cruzamentos, seleção e preservação de candidatos promissores.

Investigue representações híbridas que evitem tratar cada sprite exclusivamente como uma sequência de pixels independentes.

Mutações estruturais poderão ser mais eficientes que modificações totalmente aleatórias.

### 22.10. Simulated Annealing

Investigue Simulated Annealing para otimização progressiva de sprites.

Permita explorar modificações que eventualmente apresentem piora temporária em determinadas métricas, caso contribuam para encontrar soluções melhores posteriormente.

Utilize limites de processamento, regiões protegidas e funções de avaliação configuráveis.

Compare os resultados com busca local convencional e algoritmos evolutivos.

### 22.11. Discrete Diffusion Models

Investigue modelos de difusão que trabalhem diretamente com representações discretas.

Em vez de gerar imagens convencionais em alta resolução, explore modelos que possam produzir grades de pixels, índices de paletas ou tokens visuais discretos.

Considere geração condicionada por:

- Categoria do objeto.
- Texto.
- Silhueta.
- Paleta.
- Referência visual.
- Orientação.
- Material.
- Partes preservadas.

A implementação ou treinamento desses modelos deverá depender de viabilidade técnica, disponibilidade de dados autorizados e recursos computacionais.

Não simule a existência de um modelo especializado que ainda não foi desenvolvido ou integrado.

### 22.12. Vector Quantization

Investigue quantização vetorial para identificar e representar padrões visuais recorrentes.

O objetivo é estudar se agrupamentos, pequenos patches e estruturas recorrentes podem ser representados por vocabulários discretos de padrões.

Possíveis aplicações:

- Identificação de padrões metálicos.
- Representação de reflexos.
- Transições entre tonalidades.
- Texturas.
- Contornos diagonais.
- Estruturas recorrentes.
- Compressão de representações visuais.
- Treinamento de modelos especializados.

Avalie técnicas como VQ-VAE ou outras arquiteturas adequadas, quando houver condições para experimentação real.

### 22.13. Multi-objective Optimization

Implemente otimização multiobjetivo.

A geração de pixel art envolve objetivos que podem entrar em conflito:

- Contraste.
- Silhueta.
- Legibilidade.
- Originalidade.
- Similaridade estilística.
- Quantidade de cores.
- Nível de detalhes.
- Consistência da iluminação.
- Coerência dos materiais.

Não transforme obrigatoriamente todos os objetivos em uma única pontuação fixa.

Investigue conjuntos de soluções de Pareto e permita que o usuário ou a IA selecione candidatos de acordo com diferentes prioridades.

Um sprite com menos cores pode ser mais legível, enquanto outro pode apresentar representação superior de determinado material.

### 22.14. Vision-Language Models

Integre modelos multimodais capazes de avaliar imagens e interpretar instruções textuais.

Aplicações:

- Identificação do objeto representado.
- Avaliação de legibilidade.
- Comparação entre candidatos.
- Análise estilística.
- Identificação de problemas visuais.
- Sugestões de alterações.
- Avaliação de materiais.
- Análise de consistência entre frames.
- Seleção de referências.
- Interpretação de instruções do usuário.

A IA deverá receber versões em diferentes escalas, incluindo a resolução nativa e ampliações sem interpolação.

Considere que modelos multimodais podem redimensionar internamente imagens pequenas ou interpretar incorretamente pixels e coordenadas.

Por isso, combine avaliação visual com dados estruturados e não dependa exclusivamente da interpretação do modelo.

### 22.15. Perceptual Loss e métricas perceptivas

Investigue métricas que avaliem diferenças visuais além da comparação direta dos valores dos pixels.

Considere:

- Diferenças perceptivas de cores.
- Similaridade estrutural.
- Descritores de formas.
- Comparação de silhuetas.
- Comparação de agrupamentos.
- Embeddings visuais.
- Métricas perceptivas aprendidas.

Avalie experimentalmente técnicas como SSIM e LPIPS, considerando suas limitações em imagens de resolução muito pequena.

Não presuma que uma métrica desenvolvida para fotografias convencionais funcionará corretamente em sprites de 16 × 16 ou 32 × 32.

Valide sua relação com avaliações humanas antes de utilizá-la como critério de qualidade.

## 23. Compreensão perceptiva e reconstrução visual

Desenvolva um sistema especializado em investigar como um conjunto limitado de pixels produz a percepção de um objeto complexo.

Esta seção é especialmente importante porque a pixel art profissional não depende apenas da precisão geométrica.

Frequentemente, um artista utiliza pixels aparentemente incomuns, agrupamentos irregulares e cores que, quando observadas isoladamente, parecem não fazer sentido.

Entretanto, em resolução nativa, esses elementos formam uma representação visual convincente.

### 23.1. Análise da importância dos pixels

Implemente experimentos nos quais pixels ou agrupamentos são temporariamente removidos, alterados ou substituídos.

Avalie o impacto dessas mudanças sobre:

- Reconhecimento do objeto.
- Silhueta.
- Profundidade.
- Material.
- Iluminação.
- Contraste.
- Legibilidade.
- Similaridade visual.

O objetivo é investigar quais pixels possuem maior importância perceptiva e quais podem ser modificados com menor impacto.

Considere testes de ablação, análise de sensibilidade e mapas de importância.

Não trate esses mapas como medições absolutas da percepção humana. Eles deverão ser validados experimentalmente.

### 23.2. Análise de materiais

Desenvolva perfis especializados para materiais como:

- Metal.
- Ouro.
- Prata.
- Ferro.
- Madeira.
- Pedra.
- Cristal.
- Vidro.
- Líquidos.
- Tecido.
- Couro.
- Pele.
- Pelagem.
- Folhas.
- Fogo.
- Energia mágica.

Investigue como cada material pode ser representado com poucos pixels.

Por exemplo, um metal pode ser sugerido por transições abruptas de contraste, enquanto madeira pode utilizar padrões direcionais e diferenças menos intensas de luminosidade.

Essas características deverão ser tratadas como hipóteses estilísticas dependentes das referências.

### 23.3. Reconstrução hierárquica

Investigue a criação de sprites por níveis:

1. Identidade do objeto.
2. Silhueta.
3. Estrutura.
4. Proporções.
5. Regiões semânticas.
6. Materiais.
7. Cores principais.
8. Sombras.
9. Reflexos.
10. Detalhes essenciais.

Permita que a IA trabalhe em um nível específico sem modificar os demais desnecessariamente.

### 23.4. Representação semântica

Além da matriz de pixels, permita representar o sprite através de regiões semânticas.

Exemplo de uma espada:

- Lâmina.
- Fio da lâmina.
- Centro da lâmina.
- Guarda.
- Cabo.
- Pomo.
- Pedra preciosa.
- Contorno.
- Sombra.
- Reflexos.

Essas regiões poderão ser armazenadas como máscaras independentes.

O sistema deverá permitir editar um material ou componente sem afetar as demais partes do objeto.

### 23.5. Aprendizado de padrões locais

Investigue padrões de pixels em pequenas janelas, como:

- 2 × 2.
- 3 × 3.
- 4 × 4.
- 5 × 5.
- 8 × 8.

Analise como esses padrões aparecem em diferentes categorias, materiais e condições de iluminação.

Considere dicionários de patches, análise de frequência, relações de vizinhança, modelos probabilísticos e outras técnicas apropriadas.

O objetivo é compreender estruturas recorrentes e utilizá-las na construção de novos sprites originais.

### 23.6. Avaliação em contexto real

Permita inserir os sprites gerados em ambientes de teste.

Exemplos:

- Inventário de MMORPG.
- Personagem equipado.
- Chão de jogo.
- Cenário de floresta.
- Ambiente de pedra.
- Interface de loja.
- Área de combate.

Avalie se os sprites parecem pertencer ao mesmo universo visual das referências.

A prioridade não é produzir uma imagem que impressione quando ampliada, mas um objeto reconhecível, convincente e consistente no contexto em que será utilizado.

## 24. Laboratório de experimentação e pesquisa

Crie uma área dedicada à experimentação de algoritmos, modelos e hipóteses.

O laboratório deverá permitir que novos métodos sejam adicionados sem modificar o funcionamento principal do editor.

### Recursos

- Cadastro de experimentos.
- Configuração de parâmetros.
- Seleção de referências.
- Seleção de datasets.
- Geração em lote.
- Comparação entre algoritmos.
- Ranqueamento de candidatos.
- Registro de desempenho.
- Avaliação visual.
- Avaliação humana.
- Histórico experimental.
- Reprodutibilidade.
- Cancelamento de tarefas.
- Exportação de relatórios.
- Comparação entre CPU e GPU.
- Comparação entre implementações Python e C++.

Permita executar experimentos como:

- Comparar geração direta com redimensionamento convencional.
- Comparar diferentes algoritmos de quantização.
- Comparar estratégias de sombreamento.
- Comparar diferentes intensidades de mutação.
- Comparar avaliações humanas com métricas automáticas.
- Comparar modelos multimodais.
- Comparar diferentes métodos de geração.
- Investigar a influência da quantidade de cores.
- Investigar a influência da espessura dos contornos.
- Investigar a influência de diferentes padrões de reflexos.

Registre parâmetros, versões dos algoritmos, sementes aleatórias, dependências, modelos, hardware e resultados.

Implemente uma interface de comparação lado a lado, incluindo visualizações em resolução nativa.

Permita que a IA proponha novas hipóteses experimentais, execute testes através das ferramentas autorizadas, analise os resultados e registre suas conclusões.

Não permita que experimentos modifiquem permanentemente o núcleo do programa sem revisão.

Uma técnica experimental deverá ser integrada ao sistema principal somente quando demonstrar benefícios e estabilidade suficientes.

## 25. Memória de trabalho e continuidade da IA

O projeto deverá incluir mecanismos que permitam à inteligência artificial trabalhar em sessões prolongadas sem depender exclusivamente do histórico da conversa.

### 25.1. Memória das sessões de geração

Armazene:

- Pedido original.
- Objetivos.
- Referências utilizadas.
- Restrições.
- Paleta.
- Características aprovadas.
- Regiões bloqueadas.
- Versões produzidas.
- Problemas identificados.
- Alterações realizadas.
- Hipóteses testadas.
- Resultados.
- Próximas ações possíveis.

Permita interromper uma geração e retomá-la posteriormente.

Uma nova sessão de IA deverá conseguir consultar o estado atual do trabalho sem precisar reconstruir todo o contexto.

### 25.2. Memória de decisões visuais

Registre decisões como:

- O usuário aprovou determinada silhueta.
- O usuário rejeitou determinada paleta.
- A versão anterior apresentava reflexos melhores.
- O cabo não deve ser modificado.
- O contraste precisa ser mantido.
- Determinada técnica introduziu ruído.
- Determinado método apresentou resultados inferiores.

Essas decisões deverão influenciar as operações futuras.

### 25.3. Histórico de falhas

Registre também o que não funcionou.

Exemplos:

- Uma quantização removeu reflexos importantes.
- Uma mutação destruiu a silhueta.
- Uma métrica favoreceu sprites visualmente inferiores.
- Uma técnica produziu resultados inconsistentes.
- Um modelo apresentou dificuldade para compreender imagens pequenas.

Utilize essas informações para evitar repetir experimentos malsucedidos sem uma nova justificativa.

### 25.4. Documentação persistente do desenvolvimento

Crie e mantenha arquivos de documentação para preservar a continuidade do projeto durante o desenvolvimento por agentes de IA.

Considere arquivos como:

- `AGENTS.md`
- `ARCHITECTURE.md`
- `REQUIREMENTS.md`
- `ROADMAP.md`
- `FEATURE_MATRIX.md`
- `DECISIONS.md`
- `MODULES.md`
- `API_REFERENCE.md`
- `EXPERIMENTS.md`
- `BENCHMARKS.md`
- `KNOWN_ISSUES.md`
- `CHANGELOG.md`

Esses arquivos deverão documentar:

- Arquitetura atual.
- Funcionalidades existentes.
- Funcionalidades planejadas.
- Dependências.
- Contratos entre módulos.
- Decisões arquiteturais.
- Restrições.
- Estado de implementação.
- Testes existentes.
- Problemas conhecidos.
- Próximas etapas.

Não transforme a documentação em um conjunto desorganizado de arquivos redundantes.

Cada arquivo deverá possuir responsabilidade definida.

A documentação deverá ser atualizada quando funcionalidades forem implementadas, alteradas ou removidas mediante autorização.

### 25.5. Matriz de rastreabilidade dos requisitos

Transforme todos os requisitos deste prompt em identificadores rastreáveis.

Cada requisito deverá possuir:

- Identificador.
- Descrição.
- Módulo responsável.
- Prioridade.
- Dependências.
- Estado atual.
- Testes associados.
- Evidências de implementação.
- Limitações conhecidas.

Estados possíveis:

- Planejado.
- Em desenvolvimento.
- Implementado.
- Testado.
- Experimental.
- Bloqueado.
- Adiado com justificativa.

Nenhuma funcionalidade deverá desaparecer do planejamento durante o desenvolvimento sem registro explícito.

## 26. Regras fundamentais de desenvolvimento e critérios de conclusão

Siga rigorosamente estas regras durante todo o desenvolvimento.

### Preservação de funcionalidades

- Não remova funcionalidades existentes para simplificar a implementação de novas.
- Não recrie módulos funcionais sem justificativa técnica.
- Não substitua implementações existentes por versões inferiores.
- Não ignore requisitos porque o contexto da conversa ficou longo.
- Não invente nomes de módulos, arquivos ou funções sem verificar o código existente.
- Não duplique funcionalidades já implementadas.
- Não declare concluído o que ainda não foi testado.
- Não altere comportamentos existentes sem registrar as consequências.
- Não elimine requisitos planejados apenas porque são complexos.

### Desenvolvimento baseado em evidências

- Utilize testes reais.
- Utilize benchmarks reais.
- Compare resultados visualmente.
- Registre erros.
- Registre limitações.
- Diferencie hipóteses de resultados comprovados.
- Não invente percentuais de desempenho.
- Não invente pontuações de qualidade.
- Não apresente funcionalidades simuladas como implementadas.

### Ordem sugerida de desenvolvimento

**Fase 1 — Fundação**

- Arquitetura.
- Motor de pixels.
- Formato de projetos.
- Editor básico.
- Visualização múltipla.
- Importação e exportação.
- Histórico de alterações.
- Testes iniciais.

**Fase 2 — Ferramentas para inteligência artificial**

- API local.
- CLI.
- MCP.
- Operações em lote.
- Consulta de matrizes.
- Feedback visual.
- Bloqueio de regiões.
- Checkpoints.

**Fase 3 — Análise visual**

- Análise de paletas.
- Silhuetas.
- Contornos.
- Pixel Clusters.
- Componentes conectados.
- Descritores de formas.
- Análise de contraste.
- Engenharia reversa de referências.

**Fase 4 — Banco de conhecimento**

- Biblioteca.
- SQLite.
- Metadados.
- Busca.
- Perfis de estilo.
- Similaridade.
- Perfis de materiais.

**Fase 5 — Geração**

- Construção direta pela IA.
- Geração procedural.
- Geração condicionada.
- Geração assistida por referências.
- Reconstrução de imagens.
- Geração híbrida.

**Fase 6 — Avaliação e autocorreção**

- Métricas.
- Avaliação multimodal.
- Comparação de candidatos.
- Iterações automáticas.
- Rollback.
- Preservação de regiões.
- Ranqueamento.

**Fase 7 — Laboratório experimental**

- Algoritmos evolutivos.
- Simulated Annealing.
- Otimização multiobjetivo.
- Análise de grafos.
- Padrões locais.
- Experimentação em lote.
- Avaliação de hipóteses.

**Fase 8 — Animação**

- Frames.
- Spritesheets.
- Onion skin.
- Direções.
- Consistência temporal.
- Exportação de animações.

**Fase 9 — Modelos especializados**

- Integração de modelos disponíveis.
- ONNX Runtime.
- Experimentação com PyTorch.
- Modelos discretos.
- Vector Quantization.
- Treinamento e fine-tuning, quando viáveis.

**Fase 10 — Otimização e consolidação**

- Profiling.
- Benchmarks.
- Numba.
- Módulos C++.
- pybind11.
- Otimização de memória.
- Paralelização.
- Testes de regressão.
- Empacotamento e distribuição.

As fases são uma orientação de desenvolvimento. A ordem poderá ser ajustada quando houver justificativa técnica, desde que nenhum requisito seja perdido.

### Critérios fundamentais de sucesso

O sistema deverá demonstrar, através de testes reais, que consegue:

1. Criar sprites diretamente em resolução nativa.
2. Permitir que uma IA manipule pixels e agrupamentos.
3. Analisar referências visuais.
4. Trabalhar com paletas limitadas.
5. Gerar alternativas.
6. Comparar candidatos.
7. Corrigir regiões específicas.
8. Preservar regiões aprovadas.
9. Realizar ciclos iterativos de geração e avaliação.
10. Aprender preferências de maneira persistente.
11. Exportar imagens sem distorções ou perdas indevidas.
12. Manter desempenho adequado.
13. Permitir experimentação com novos métodos.
14. Preservar a consistência entre frames.
15. Integrar modelos especializados quando disponíveis.
16. Retomar sessões anteriores de trabalho.
17. Demonstrar se os métodos implementados melhoram ou não os resultados em relação às abordagens convencionais.

O objetivo não será atingido simplesmente pela existência de uma interface bonita, ferramentas de desenho ou integração com um chatbot.

O diferencial deverá estar na capacidade comprovada de combinar geração, análise, experimentação, referências, edição e avaliação visual para produzir pixel art real.

**A prioridade absoluta é a qualidade do sprite em sua resolução original, não sua aparência quando ampliado.**