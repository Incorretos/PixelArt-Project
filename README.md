# Pixel Art Intelligence Studio

Estúdio desktop em Python e Qt para editar, analisar e gerar sprites RGBA em resolução nativa. Inclui biblioteca de referências, animação, laboratório de candidatos, histórico reversível e controle por agentes.

## Iniciar no Windows

Abra `Iniciar.cmd` ou `dist/atual/PixelArtStudio/PixelArtStudio.exe`. A versão Windows x64 é portátil. Ao mover a distribuição, mantenha os dois executáveis e a pasta `_internal` juntos.

O editor abre um sprite original de demonstração. Abra [lamina.pixelstudio](examples/lamina.pixelstudio) pelo menu **Arquivo** para experimentar frames, checkpoints e regiões protegidas. O modo **Geração** cria propostas originais. No **Laboratório**, uma busca registra candidatos. Você pode compará-los em 1:1 e iniciar outra busca a partir de qualquer versão registrada.

O **MCP ao vivo** abre o estúdio ou reutiliza a janela da pasta autorizada. O canvas acompanha cada lote e **Ferramentas → MCP ao vivo** mostra o cliente, as chamadas e as áreas alteradas. O mesmo painel permite pausar o acesso. Use `PixelArtStudioMcp.exe` na configuração stdio de um cliente MCP. [Configuração e limites de acesso](docs/API_REFERENCE.md#mcp)

Em **Geração**, use **Abrir imagem para limpar a grade** para comparar a reconstrução e ajustar a resolução ou a paleta. Em **Animação**, importe um manifesto JSON com as folhas PNG ao lado, ajuste o apoio dos pés, aplique uma paleta ao clipe e adicione brilho, faíscas ou corte em camadas editáveis. [Formatos e ferramentas](docs/API_REFERENCE.md#grade-e-animação)

Para criar um personagem, use **Geração → Gerar alternativas com IA** com o Retro Diffusion configurado, ou **Trazer alternativas PNG** com imagens locais. Compare o resultado em 1:1, escolha a base e use **Painel de IA → Pedir revisão** para propor retoques. Em **Animação**, você pode gerar poses a partir do quadro aprovado ou articular camadas localmente. [Direção artística e poses](docs/API_REFERENCE.md#direção-artística-e-poses)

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
