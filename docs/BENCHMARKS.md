# Benchmarks locais

Medições em CPU no Windows 10 x64 com Python 3.14.2, NumPy 2.4.2, SciPy 1.17.1 e Pillow 12.1.0. Usamos semente 42, três objetos por resolução e 15 repetições por operação após aquecimento. Os tempos são a mediana dos resultados de espada, poção e árvore para cada dimensão.

| Resolução | Criação na grade | Redução convencional | Reconstrução estrutural | Análise completa |
| --- | ---: | ---: | ---: | ---: |
| 16 × 16 | 0,845 ms | 0,877 ms | 2,020 ms | 3,249 ms |
| 32 × 32 | 0,879 ms | 1,335 ms | 3,011 ms | 4,593 ms |
| 64 × 64 | 1,014 ms | 2,777 ms | 10,664 ms | 10,143 ms |

Um lote de 64 pixels seguido de desfazer levou 1,213 ms de mediana e 2,511 ms no percentil 95 estimado. A busca em feixe em uma espada de 64 × 64 avaliou 351 versões em 2,429 s de tempo total e 2,312 s de CPU. O pico medido pelo `tracemalloc` foi 6,308 MiB de alocações rastreadas. A pontuação configurada foi de 0,8543 para 0,8705. Os tempos de execução variam com hardware e carga.

## Redução, reconstrução e arte nativa

A [comparação visual](../artifacts/benchmarks/comparison.png) inclui as amostras em 1:1 e a ampliação nearest neighbor. Os três métodos mantêm a resolução pedida. A redução convencional da imagem grande deixou entre 74 e 504 pixels com alfa intermediário nas nove amostras. A reconstrução estrutural produziu alfa binário em todas elas. Para a mesma imagem de origem, o IoU entre a silhueta convencional e a estrutural ficou entre 0,581 e 0,873. Assim, a reconstrução cumpre a decisão de alfa binário, com alteração mensurável do contorno e custo maior de CPU. A ordem de preferência artística depende do sprite e do fundo.

A grade procedural desenha geometria própria. Sua comparação em 1:1 mostra alternativas de silhueta e composição. A matriz de resultados inclui contraste em OKLab, contagem de cores RGBA, componentes, pixels isolados, SSIM e diferenças entre as duas reconstruções. [Medições brutas](../artifacts/benchmarks/results.json)

## Restauração categórica

Um modelo local de 40 tokens foi treinado em 20 sprites originais autorizados e avaliado com quatro sprites distintos. Em 328 pixels com RGB ocultado e alfa conhecido, restaurou exatamente 235 cores. O baseline do vizinho conhecido mais próximo restaurou 204. Na espada azul, o baseline teve 32 correspondências exatas contra 28 do modelo, embora o modelo tenha reduzido o erro médio absoluto dos canais. O corpus é pequeno e procedural. O resultado mede reparação de cor nesses exemplos. [Avaliação por imagem](../artifacts/native-model/evaluation.json)

## Reprodução

```powershell
python -m unittest discover -s tests -v
python -m benchmarks.run
python -m benchmarks.run --output local/profiling --profile
python -m benchmarks.train_demo
```

As novas medições e o treino de demonstração gravam em `local/` por padrão. Os resultados publicados em `artifacts/` servem como referência. O profiling usa `cProfile`. O [relatório do executável](../artifacts/desktop-smoke-final.json) confirma startup nativo, sete modos, busca, round-trip PNG e edição da janela via JSON‑RPC.

## Grade e animação

**Medições.** No caso sintético de 16 × 12, ampliado em 7 × 5 e recortado com deslocamento, a detecção encontrou o passo de 7 × 5 e a fase de 4 × 3. A grade recuperada teve zero pixels RGBA diferentes do original. A reconstrução estrutural direta para 16 × 12 teve 30 diferenças nesse caso. Em uma sequência original de ataque de cinco quadros, o maior desvio da âncora em relação ao quadro de referência foi 2 pixels no eixo horizontal e 1 no vertical. Depois do alinhamento, os cinco quadros usaram a mesma âncora. A paleta compartilhada recoloriu 122 pixels. A emenda da sequência base manteve zero pixels diferentes.

**Inspeção visual.** A referência do cavaleiro W apresentou confiança de 0,019 na grade automática. Na prévia manual de 96 × 96 com 44 cores, o rosto e o W continuaram legíveis, com bordas mais definidas do que na redução convencional da mesma resolução. A demonstração do ataque mostra o corte em uma camada separada, que pode ser ocultada para revisar as poses. As imagens dessa inspeção ficaram em `local/`.

Os testes reproduzíveis estão em `tests/test_sprite_workflows.py` e no fluxo `test_grid_preview_and_editable_animation_from_desktop` em `tests/test_desktop.py`.

O executável portátil do Windows foi verificado com MCP stdio na janela. A grade de teste recuperou células de 6 × 6, e a animação foi importada, alinhada e recebeu um corte em camada separada. A releitura do projeto confirmou cinco quadros e suas durações de 180, 120, 80, 130 e 190 ms.

## Direção artística e poses

**Medições.** A base do cavaleiro do brejo foi preparada em 32 × 32 e resultou em 20 cores visíveis. A verificação via MCP aceitou cinco retoques e recusou um pixel de uma área protegida. A animação usou o mesmo sprite com 4 pixels extras de margem por lado. O projeto reaberto contém a base e seis quadros por ação, em repouso, caminhada e ataque. A igualdade byte a byte das camadas que deveriam ficar estáticas foi verificada em todos os quadros.

**Inspeção visual.** Comparei a saída procedural e uma base original criada com a ferramenta de imagem do Codex, ambas em 32 × 32. A base gerada tem rosto, escudo e armadura mais reconhecíveis. A prova tem um personagem e os movimentos são articulações das camadas. Os PNGs, projetos e GIFs da demonstração ficaram em `local/`.

Os testes em `tests/test_art_direction.py` incluem geração e animação com respostas simuladas do Retro Diffusion. O teste desktop verifica seleção de alternativas e confirmação dos quadros antes da inserção. O executável portátil também foi verificado pelo MCP em uma janela separada, com uma proposta de 32 × 32, 20 cores e leitura dos 19 quadros do projeto.

## Biblioteca de prompts

O teste `DesktopTests.test_prompt_catalog_search_preview_and_copy` abre a aba no Qt, encontra 17 prompts do estúdio e um arquivo pessoal de exemplo, filtra por origem e busca palavras com e sem acento. Confere a prévia como texto, a cópia por clique e a revisão do documento antes e depois. Um arquivo de texto inválido é sinalizado e arquivos de outros tipos ficam fora do catálogo.

O empacotamento Windows inclui os mesmos 17 arquivos de texto. Os hashes foram conferidos com os arquivos do código-fonte.

## Importação do PixelFX

O teste `SpriteWorkflowTests.test_pixelfx_import_preserves_order_duration_anchor_and_alpha` usa uma folha RGBA original de 32 × 12 e um manifesto com duas células de 16 × 12. Confere a ordem do JSON, as durações de 83 e 125 ms, o pivô (8, 9) e a igualdade por pixel, inclusive o alfa de 124. Caminhos externos e células fora da folha são rejeitados sem substituir o documento aberto.

## Montagem e efeitos pelo MCP

**Medições.** Foi gravada uma prova original com 7 quadros de pulo e 6 de golpe em 64 × 64. O MCP copiou as poses em ordem de reprodução, incluindo as camadas do braço e da espada. A poeira entrou nos dois últimos quadros do pulo e o impacto ocupou os quadros 19 e 20 do documento, com durações de 58 e 90 ms. O teste `test_pose_assembly_and_timed_effects_preserve_source` confere ordem, âncoras, prévia sem edição, camadas, desfazer e rejeição quando uma área está protegida. `test_native_mcp_clients_share_visible_canvas_and_respect_pause` confere iniciar e pausar a reprodução na janela. A montagem e o efeito também foram conferidos no pacote Windows.

**Inspeção visual e piloto com ImageGen.** Na primeira prova, o rosto e a direção do olhar eram difíceis de ler. Uma nova folha de seis poses mostrou o focinho, o olho e o contorno da raposa com mais clareza. A folha foi recortada, convertida para células de 96 × 96, normalizada para 23 cores compartilhadas e montada via MCP. Os sete quadros do clipe duram 155, 94, 63, 108, 83, 92 e 118 ms. O primeiro pixel visível no eixo vertical está nas linhas 25, 31, 12, 9, 17, 30 e 25. O estudo de imagem é local em `local/`. A comparação visual é deste personagem e deste pulo.

## Configuração de prompts e importação da folha planejada

O teste da biblioteca conferiu um pedido novo sem descrição, a combinação de um guia de pulo com o assunto escolhido, a remoção do guia e a distinção visual do exemplo do gato cavaleiro. Pelo MCP, o exemplo pode ser lido por inteiro e é recusado como guia de outro pedido. A suíte passou com 54 testes.

O teste de ajuste em lote aplicou 10 quadros por direção à caminhada e ao pulo. Com três direções e uma pose única por direção, o pedido ficou com 63 quadros e seis folhas. O teste do configurador pelo código confirmou que uma quantidade específica por ação tem prioridade sobre o valor geral. A suíte passou com 53 testes.

Os testes do configurador comparam o plano e os prompts por folha, confirmam as opções visuais, abrem a prévia pelo MCP ao vivo e importam duas folhas RGBA originais. Um PNG opaco que invade as margens e um caminho fora da pasta de trabalho são rejeitados. Na prova ao vivo com ImageGen, “cachorro subindo uma árvore” foi configurado como Escalada, uma folha 3 × 2 e seis quadros de 96 × 96 a 110 ms cada. O MCP importou e reproduziu o projeto editável. A folha gerada e a animação de prova ficam em `local/`.

## Reprodução da linha do tempo

O teste `test_playback_scope_keeps_order_duration_and_clip_direction` confere a alternância entre clipe e linha do tempo, a duração de cada quadro, a volta ao início e a sincronização do seletor entre Editor e Animação. O teste MCP cobre a reprodução por clipe e da linha do tempo inteira, além da pausa.

Com o projeto local do cavaleiro de 96 × 96, o temporizador do Editor percorreu os 101 quadros em ordem e voltou ao primeiro. A soma das durações configuradas é 9.864 ms. A suíte passou com 55 testes.

## Abertura de projetos e navegação no canvas

O teste de abertura confere a pasta sugerida, o filtro de projetos, a reabertura dos clipes com as durações originais e a importação separada de um PNG RGBA. A cópia do projeto do cavaleiro abriu a partir de uma pasta que continha somente o arquivo `.pixelstudio`, com 101 quadros e as camadas de poeira, corte e faíscas.

O teste da ferramenta de mão arrasta a vista ampliada em 32× com o botão esquerdo e com o botão do meio. Confere o deslocamento, o zoom, a seleção, os pixels RGBA e a revisão do documento.

## Escala e apoio nas animações

**Medições.** Nas folhas originais do cavaleiro, após aplicar a grade em 96 × 96, a altura da silhueta passou de 46 para 62 px entre os quadros 34 e 35. O quadro 35 está na folha 3, célula 11. O último quadro do pulo estava com sua base visível em Y=77, 6 px acima da referência em Y=83. Na montagem final, o alinhamento levou o pouso para Y=83 e a diferença de altura entre as mesmas poses permaneceu.

**Inspeção visual.** A altura da silhueta inclui a flexão das pernas, o equipamento e a extensão do corpo. A base do maior componente é uma estimativa de apoio quando a bota não está marcada. A lista de avisos ajuda a localizar os quadros para comparar a cabeça, os membros e o contato. Sombras desenhadas na mesma camada também podem mudar a medição.

A revisão sinalizou 15 dos 101 quadros nas folhas e 14 no arquivo editável. O arquivo editável manteve o mesmo SHA-256 durante a auditoria. O teste de importação localiza a variação de escala e o deslocamento nas duas células da segunda folha sem substituir o projeto aberto. O teste de alinhamento ignora a camada de faíscas durante a revisão, desloca somente o contato marcado no eixo vertical, preserva uma pose aérea e confirma o desfazer. Foram executados 59 testes.
