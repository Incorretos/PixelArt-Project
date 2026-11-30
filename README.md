# Pixel Art Intelligence Studio

Estúdio desktop em Python e Qt para editar, analisar e gerar sprites RGBA em resolução nativa. Inclui biblioteca de referências, animação, laboratório de candidatos, histórico reversível e controle por agentes.

## Iniciar no Windows

Abra `Iniciar.cmd` ou `dist/atual/PixelArtStudio/PixelArtStudio.exe`. A versão Windows x64 é portátil. Ao mover a distribuição, mantenha os dois executáveis e a pasta `_internal` juntos.

O editor abre um sprite original de demonstração. Abra [lamina.pixelstudio](examples/lamina.pixelstudio) pelo menu **Arquivo** para experimentar frames, checkpoints e regiões protegidas. O modo **Geração** cria propostas originais. No **Laboratório**, uma busca registra candidatos. Você pode compará-los em 1:1 e iniciar outra busca a partir de qualquer versão registrada.

Use **Abrir projeto** ou **Ctrl+O** para retomar um arquivo `.pixelstudio`. Um arquivo reúne as camadas, os quadros e suas durações. **Arquivo → Escolher pasta de projetos** define onde abrir e onde sugerir o salvamento de projetos novos. Para carregar um PNG ou outra imagem como sprite, use **Arquivo → Importar imagem**.

Com a tela ampliada, selecione **Mover vista** no painel **Ferramentas** ou aperte **H** e arraste. Você também pode arrastar com o botão do meio do mouse enquanto usa outra ferramenta.

O **MCP ao vivo** abre o estúdio ou reutiliza a janela da pasta autorizada. O canvas acompanha cada lote e **Ferramentas → MCP ao vivo** mostra o cliente, as chamadas e as áreas alteradas. O mesmo painel permite pausar o acesso. Use `PixelArtStudioMcp.exe` na configuração stdio de um cliente MCP. [Configuração e limites de acesso](docs/API_REFERENCE.md#mcp)

Em **Geração**, use **Abrir imagem para limpar a grade** para comparar a reconstrução e ajustar a resolução ou a paleta. Em **Animação**, importe um manifesto JSON com as folhas PNG ao lado, ajuste o apoio dos pés, aplique uma paleta ao clipe e adicione brilho, faíscas ou corte em camadas editáveis. [Formatos e ferramentas](docs/API_REFERENCE.md#grade-e-animação)

Para criar um personagem, use **Geração → Gerar alternativas com IA** com o Retro Diffusion configurado, ou **Trazer alternativas PNG** com imagens locais. Compare o resultado em 1:1, escolha a base e use **Painel de IA → Pedir revisão** para propor retoques. Em **Animação**, você pode gerar poses a partir do quadro aprovado ou articular camadas localmente. [Direção artística e poses](docs/API_REFERENCE.md#direção-artística-e-poses)

Em **Prompts → Configurar**, escolha os movimentos, direções, quadros por ação, dimensões, paleta, número de folhas e detalhes como poeira no pouso. Copie o pedido completo ou o prompt de uma folha. Com os PNGs prontos, use **Importar folhas**. Nomeie os arquivos em ordem, como `folha-01.png` e `folha-02.png`.

Em **Movimentos e direções**, informe **Quadros por direção** e clique em **Aplicar às selecionadas** para definir a quantidade de uma vez. Você pode ajustar cada ação depois.

Comece em **Configurar** e descreva o que quer desenhar. Use a **Biblioteca** quando quiser instruções extras sobre uma técnica, como animar um pulo. Com **Adicionar guia ao pedido**, a técnica entra na prévia mantendo o assunto e as opções escolhidas. O gato cavaleiro está marcado como exemplo pronto para copiar. Para adicionar um prompt próprio, clique em **Abrir pasta pessoal** e salve um `.txt` em UTF-8 com o nome, o resumo e a palavra `PROMPT`, cada um em uma linha, seguidos pelo texto. Clique em **Atualizar** para carregar o arquivo. A pasta fica em `local/prompts/` dentro do workspace do estúdio.

Com o MCP conectado, você pode pedir à IA algo como “Crie no programa um cachorro subindo uma árvore”. O MCP descreve como configurar o pedido, abrir a prévia e importar as folhas. A IA pode gerar a arte se o cliente tiver o ImageGen disponível. [Pedidos por frase pelo MCP](docs/API_REFERENCE.md#pedidos-de-sprites-por-frase)

Para abrir um efeito exportado do PixelFX ou uma animação do Agent Sprite Forge, mantenha o PNG junto do JSON e selecione o JSON em **Arquivo → Importar animação (JSON + PNG)**. O estúdio abre os quadros para edição. [Formatos e limites de importação](docs/API_REFERENCE.md#grade-e-animação)

Um agente conectado ao **MCP ao vivo** também pode desenhar as poses, montar e revisar a ação, aplicar efeitos por instante e reproduzir na janela. O fluxo usa as ferramentas do estúdio para editar os quadros e desenhar os efeitos. [Animação pelo MCP](docs/API_REFERENCE.md#produção-de-animação-pelo-mcp)

## Executar pelo código-fonte

```powershell
python -m pip install -r requirements.txt
python -m pixelstudio
python -m unittest discover -s tests -v
```

Para executar o treino categórico de demonstração, use `python -m benchmarks.train_demo`. Para análise multimodal, configure o endpoint e o modelo no Painel de IA. A edição, a geração procedural e os experimentos locais funcionam offline.

Consulte [arquitetura](docs/ARCHITECTURE.md), [rastreabilidade](docs/FEATURE_MATRIX.md), [benchmarks](docs/BENCHMARKS.md) e [limites verificados](docs/KNOWN_ISSUES.md). Para refazer o executável com PyInstaller, execute `powershell -ExecutionPolicy Bypass -File packaging/build.ps1`.


## Demonstrações

A pasta [examples/demonstracoes](examples/demonstracoes) reúne o rato, as espadas de veneno e as versões da espada de cristal azul em PNG e no formato editável. A distribuição portátil acompanha os avisos das dependências na pasta `Licencas`, junto aos executáveis.

## Desenvolvimento

Use o [guia de desenvolvimento e publicação](docs/DESENVOLVIMENTO.md) para preparar mudanças no Git. O [plano de melhorias](docs/PLANO_DE_MELHORIAS.md) registra as ideias avaliadas e o que falta validar.
