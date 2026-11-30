# Decisões de projeto

| Decisão | Consequência |
| --- | --- |
| NumPy RGBA, Qt no módulo de apresentação e Pillow na composição | Testes e automação podem executar sem janela ou GPU. |
| SciPy e scikit-image para funções vetorizadas que já usam código compilado | C++ e Numba dependem de medição que justifique outro backend. |
| Checkpoints e desfazer em estados completos com teto de memória | Operações como alterar máscara, mover camada ou restaurar uma sequência têm rollback consistente. |
| Projeto ZIP sem extração em disco, com manifesto e PNGs por camada | Permite inspeção e round-trip, inclusive de RGB sob alfa zero em camadas individuais. |
| As candidatas de laboratório são instantâneos com IDs e pais | Aplicar ou rejeitar permanece reversível e a busca pode ramificar de versões anteriores. |
| Busca por descritores explícitos e inferência rotulada | Perfis e referências podem ser avaliados sem serviço externo de embeddings. |
| Adaptadores externos configurados por escolha do operador | A edição, a geração e o laboratório permanecem utilizáveis offline. |
| Modelo discreto com dados verificáveis e baseline independente | A evidência local mede restauração experimental sem presumir desempenho em arte externa. |
| Implementação própria das melhorias e interoperabilidade por PNG e JSON | Folhas e manifestos de animação podem ser lidos localmente sem instalar skills, executar código dos pacotes ou usar serviços externos. |
