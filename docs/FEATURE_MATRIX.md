# Rastreabilidade

A [especificação original](REQUIREMENTS.md) está preservada. A [matriz granular em CSV](FEATURE_MATRIX.csv) identifica as cláusulas por seção e linha da especificação. Evidência de código e teste na mesma linha permite revisar o atendimento sem perder itens condicionais ou propostas de investigação.

| Seção | Entrega e evidência | Estado |
| --- | --- | --- |
| 1–2. Objetivo e resolução nativa | Grade RGBA, editor, autonomia por ferramentas, execução iterativa e inspeção 1:1 | Testado |
| 3. Arquitetura | Módulos Qt e headless, contratos de matrizes, adaptadores e SQLite | Testado |
| 4. Motor de pixels | Lote, linha, preenchimento, transformação, composição, máscaras, alfa binário e gradual, indexed round-trip | Testado |
| 5. Comunicação | CLI, MCP stdio ao vivo ou headless, JSON‑RPC, esquemas, PNGs reais e transações | Testado em `test_native_mcp_clients_share_visible_canvas_and_respect_pause` e `test_mcp_stdio_and_real_images` |
| 6. Visualização | Seis escalas inteiras, grade, contexto e comparação entre arquivo, checkpoint, referência e proposta | Testado |
| 7. Engenharia reversa | Paleta, adjacência, contornos, contrastes, agrupamentos, forma e hipóteses com confiança | Experimental para inferências |
| 8. Clusters | Conectividade 4/8, distâncias perceptivas, mapas, remoção, proteção, recoloração e movimento | Testado para operações e medidas |
| 9. Repositório | Referências com licença, hash, busca, perfis e exportação de conjuntos | Testado |
| 10. Geração | 21 categorias, construção nativa e condicionada, referência, reconstrução, otimização, alternativas por direção artística e prévia de grade com paleta | Testado localmente. O conector externo foi testado com respostas simuladas |
| 11. Autocorreção | Orçamento, escopo, ranking, ramificações, rollback, histórico e propostas multimodais opcionais | Testado localmente. Resultados do modelo externo precisam de validação |
| 12. Qualidade | Critérios ponderados, comparação pareada, Pareto, heurísticas e adaptação por preferência | Experimental para qualidade subjetiva |
| 13. Alternativas | Cinco métodos, cinco tipos de mutação/recombinação, semente e candidatos rejeitados | Testado |
| 14. Editor | Ferramentas, mão para navegar no zoom, camadas, proteção, superfícies de revisão, checkpoint e quantização | Testado |
| 15. Animação | Frames, grupos, pivôs, onion skin, montagem de poses em camadas, efeitos sincronizados, prévia em loop, revisão de escala e apoio por quadro, alinhamento de contatos marcados, importação PNG + JSON e exportação | Fluxo nativo testado localmente. A confirmação de escala e apoio estimados é visual. As poses do adaptador Retro Diffusion passaram por testes com respostas simuladas |
| 16. Preferências | Aprovações, escolhas pareadas, perfil persistente e influência em avaliações futuras | Testado. Aprendizado estatístico experimental |
| 17. Interface | Oito áreas de trabalho, incluindo configurador visual de folhas, biblioteca e abertura do pedido pelo MCP. Pasta inicial para abrir e salvar projetos editáveis, importação de imagens, temas, docks e painel de atividade MCP | Testado |
| 18. Exportação | PNG, GIF, APNG, ICO, spritesheets, JSON, GPL, datasets, lotes e projeto editável | Testado |
| 19. Desempenho | NumPy/SciPy, cache de análise, jobs, limites temporais e memória, executável Windows | Testado no Windows usado no desenvolvimento |
| 20. Validação | Testes Qt, motores, regressões, comunicação, cancelamento, proteção e benchmarks | Testado para implementações disponíveis |
| 21. Implementação | Arquitetura e contratos documentados com evidência reproduzível | Implementado |
| 22. Técnicas avançadas | CCA, distância, esqueleto, grafos, formas, OKLab/CIELAB, quantização, autômatos, evolução, annealing, VQ, Pareto, interface VLM e SSIM | Implementado conforme a técnica. Difusão neural, VQ‑VAE e LPIPS permanecem em investigação |
| 23. Percepção | Ablação, vocabulários locais, estrutura semântica e cenário de teste | Experimental para interpretação humana |
| 24. Pesquisa | Relatórios e reprodução com sementes, comparação de métodos, anotação humana e treinamento categórico | Testado em CPU. C++ e GPU condicionados |
| 25. Continuidade | Sessões, logs, preferências, histórico de falhas, snapshots e requisitos rastreáveis | Testado |
| 26. Sucesso | Testes e evidências locais, benchmarks e requisitos condicionais registrados | Verificado para as capacidades entregues |

## Condições das técnicas de expansão

As entregas do [plano de melhorias](PLANO_DE_MELHORIAS.md) estão vinculadas a testes no núcleo, na janela e nas ferramentas de automação. As medições de grade, ancoragem e retoques estão em [BENCHMARKS.md](BENCHMARKS.md).

O corpus original pequeno permite treinar e validar o modelo categórico de vizinhança. Um modelo neural de difusão, VQ‑VAE, treinamento de redes com arte de produção e validação humana perceptiva rigorosa requerem outros dados, hardware ou estudo controlado. Uma implementação nativa em C++ requer evidência de gargalo que o backend atual não resolve. Comparações com GPU e C++ terão base quando houver dois backends comparáveis. As interfaces e o pipeline mantêm essas técnicas acessíveis como extensões.

Os registros de benchmark e os limites de validação estão em [BENCHMARKS.md](BENCHMARKS.md) e [KNOWN_ISSUES.md](KNOWN_ISSUES.md).

## Critérios de aceitação

| Critério da especificação | Verificação reproduzível |
| --- | --- |
| 1. Criar diretamente na resolução nativa | `GenerationTests.test_native_non_square_deterministic_and_semantic` |
| 2. Manipular pixels e agrupamentos por IA | `InterfaceTests.test_mcp_stdio_and_real_images` e `AnalysisTests.test_topology_connectivity_and_multi_criteria` |
| 3. Analisar referências | `KnowledgeTests.test_licensed_library_search_preference_and_resume` |
| 4. Usar paletas limitadas | `GenerationTests.test_condition_and_quantization` |
| 5. Gerar alternativas | `InterfaceTests.test_parallel_generation_keeps_deterministic_order` |
| 6. Comparar alternativas | `AnalysisTests.test_patch_and_temporal_measurements` e benchmark visual |
| 7. Corrigir regiões específicas | `InterfaceTests.test_atomic_operations_schema_and_diff` e API do documento ao vivo |
| 8. Preservar regiões aprovadas | `GenerationTests.test_algorithms_keep_protections_and_reproduce` |
| 9. Iterar geração e avaliação | Cinco estratégias verificadas nos testes dos motores e 351 versões no benchmark |
| 10. Persistir preferências | `KnowledgeTests.test_licensed_library_search_preference_and_resume` |
| 11. Exportar sem perda indevida | `ImagingTests.test_png_raw_rgba_and_integer_scaling` e `ImagingTests.test_sheet_gif_apng_and_ico` |
| 12. Manter desempenho | Benchmarks em 16, 32 e 64, teste portátil e profiling |
| 13. Experimentar novos métodos | Busca, vocabulário CIELAB, restauração categórica e relatórios exportáveis |
| 14. Preservar consistência temporal | `AnalysisTests.test_patch_and_temporal_measurements` e teste de sequência protegida |
| 15. Integrar modelos quando disponíveis | `ResearchTests.test_grid_inference_with_real_onnx_runtime` e contrato multimodal HTTP |
| 16. Retomar sessões | `InterfaceTests.test_directory_restrictions_and_session` |
| 17. Comparar com abordagens convencionais | Comparação de reconstrução e restauração categórica versus dois baselines, com resultados publicados |
