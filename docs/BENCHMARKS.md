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
