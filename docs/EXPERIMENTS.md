# Laboratório

1. Abra um sprite original ou crie um documento nativo.
2. Para conservar componentes, selecione uma máscara ou use **Bloquear seleção** no editor.
3. Abra **Geração** para indicar o objeto, o estilo e, se desejar, um perfil visual obtido de referências autorizadas.
4. Abra **Laboratório**, escolha método, intensidade, semente e limite de iterações. Ative a restrição à seleção para limitar as propostas a uma parte do sprite.
5. Compare candidatos em 1:1 antes de aplicá-los ou registre uma preferência pareada.
6. Use **Exportar relatório** para obter configuração, ambiente, decisões, métricas e relações entre versões.

A busca local expande a melhor proposta aceita. Simulated Annealing pode aceitar uma queda temporária conforme a temperatura. Busca em feixe e otimização Pareto exploram propostas com diferentes perfis de objetivos. A busca genética intercala mutações e recombinação espacial. Os registros incluem duplicatas e propostas rejeitadas.

Cada valor automático corresponde a uma função de cobertura, contraste, limpeza, paleta, densidade, transparência, estilo, estrutura ou hipóteses registradas. Um ganho de pontuação indica progresso nessa função. Reconhecimento, qualidade artística e compatibilidade com um jogo precisam de validação visual.

A análise de sensibilidade usa ablação real para cada máscara, com mapa local heurístico. A ferramenta `learn_patch_vocabulary` ajusta representantes de padrões em CIELAB com alfa, usando as referências selecionadas ou o sprite ativo. Ela devolve patches e erro de reconstrução, que podem servir de ponto de partida para outras técnicas.

A reconstrução estrutural compara cobertura alfa por célula, escolhe a silhueta nativa, quantiza cor em OKLab e protege um reflexo interno quando há amostras suficientes. A abordagem convencional reduz com interpolação bilinear e median cut. O benchmark usa os mesmos arquivos de origem para reconstrução e baseline. Os sprites nativos foram produzidos diretamente e têm geometria própria.
