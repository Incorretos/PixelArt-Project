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
