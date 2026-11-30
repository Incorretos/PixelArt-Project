# Controle por agentes

O mesmo catálogo atende Python, CLI, JSON‑RPC e MCP. O comando `python -m pixelstudio tools` expõe a assinatura e o esquema JSON de cada ferramenta. Uma instância mantém um projeto ativo e usa SQLite para sessões e resultados persistentes. Instâncias independentes trocam projetos, sprites e propostas por arquivo.

## CLI e Python

```powershell
python -m pixelstudio tools
python -m pixelstudio script examples/edicao.json
python -m pixelstudio --workspace examples call load_sprite '{"path":"lamina.pixelstudio"}'
```

No Windows PowerShell, utilize um arquivo UTF‑8 se o shell retirar as aspas do JSON. Por exemplo, grave `{"prompt":"Espada de cristal turquesa","width":32,"height":32,"seed":12}` em `pedido.json` na pasta do projeto e execute `python -m pixelstudio call generate_variation '@pedido.json'`.

```python
from pixelstudio.service import Service

studio = Service("examples")
try:
    studio.call("load_sprite", {"path": "lamina.pixelstudio"})
    result = studio.call("get_visual_feedback", {"scales": [1, 4], "include_matrix": True})
    print(result["sprite"])
finally:
    studio.close()
```

`script` mantém o mesmo documento até o fim da lista. Cada `call` inicia uma nova instância. Use `save_sprite` e `load_sprite` para continuar a edição em outro processo.

## MCP

O comando `mcp` acompanha a janela por padrão. Ao executar a primeira ferramenta, ele reutiliza o estúdio associado à pasta autorizada ou abre o estúdio se estiver fechado. Clientes stdio que usam inicialização até 2025-11-25 ou descoberta 2026-07-28 podem compartilhar a mesma janela. [Transporte stdio do MCP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports)

### Distribuição portátil do Windows

```json
{
  "command": "C:/PixelStudio/PixelArtStudioMcp.exe",
  "args": ["mcp"]
}
```

Troque o caminho do exemplo pela localização real do executável. Para usar o código-fonte, configure o cliente com o diretório do projeto como pasta de trabalho ou instale o pacote com `python -m pip install -e .`. Use `python -m pixelstudio mcp` como comando.

Sem `--workspace`, a janela e o MCP usam a pasta do estúdio em `%LOCALAPPDATA%\PixelStudio`. Para uma pasta de sprites dedicada, use `--workspace "C:/MeusSprites" mcp` no cliente e `python -m pixelstudio --workspace "C:/MeusSprites" gui` para abrir manualmente a janela correspondente. Use a mesma pasta nas duas configurações para compartilhar o documento aberto.

### Acompanhamento no editor

Em **Ferramentas → MCP ao vivo**, a lista mostra o nome informado pelo cliente, o comando e o resultado. As áreas alteradas ganham um contorno temporário. Propostas geradas aparecem como prévias, e o progresso dos experimentos é exibido no Laboratório. Divida o desenho em chamadas `set_pixels` para ver o sprite surgir por etapas. Uma transação atômica aparece como uma única mudança. Ajuste o intervalo no painel ou desmarque **Acompanhar no canvas** para manter a aba atual.

### Limites de acesso

- A ponte usa IPC do Qt restrito ao usuário local, com uma credencial aleatória por janela armazenada no perfil. Ela não abre uma porta TCP para o MCP. O nome que aparece no painel é apenas o nome informado pelo cliente.
- Os comandos se limitam às ferramentas do estúdio. Operações de arquivo exigem caminhos relativos à pasta autorizada. A exportação verifica a extensão e o formato. A importação aceita imagens raster e projetos do estúdio.
- O MCP ao vivo não expõe shell, execução de scripts ou os adaptadores multimodais. Experimentos chamados pelo agente usam avaliação local. Uma operação que substituiria o documento exige que o projeto atual esteja salvo.
- Desmarque **Permitir acesso local** para pausar leitura e escrita, inclusive de clientes conectados. Acrescente `--read-only` antes de `mcp` na configuração de um cliente que deva apenas consultar. A configuração não altera as permissões que um cliente instalado já tem fora do estúdio.

`tools/list` inclui esquemas de entrada. `tools/call` devolve `structuredContent`, texto e blocos MCP `image` para PNGs reais. `content_image` indica a posição da imagem no array `content`. Erros de ferramenta usam `isError`. Use `mcp --headless` para manter uma sessão independente, por exemplo para tarefas de CI e testes sem janela.

## JSON‑RPC em loopback

```powershell
python -m pixelstudio --workspace . serve --port 8840
```

Leia o token impresso no terminal ou configure `PIXELSTUDIO_RPC_TOKEN` antes de iniciar. O endpoint recebe `POST /rpc`, `Authorization: Bearer <token>` e `Content-Type: application/json`.

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "set_pixels",
  "params": {"pixels": [[2, 5, [114, 203, 217, 255]], [3, 4, [213, 252, 241, 255]]]}
}
```

Use `list_tools` para descoberta e `apply_transaction` para agrupar edições em uma requisição indivisível. Sessões estendidas com `begin_transaction`, `commit_transaction` e `rollback_transaction` estão disponíveis em MCP e Python. O transporte serializa o acesso ao documento. A API HTTP traz imagens como PNG em base64.

O menu **Ferramentas → API local da janela** expõe o documento que está aberto no Qt com o mesmo protocolo. O estúdio informa a porta, a pasta autorizada e um token para aquela sessão. Edições recebidas aparecem no canvas e entram no histórico. Para substituir o documento pela API, salve primeiro as alterações da janela. Chamadas diretas aos adaptadores pesados usam a interface headless ou o Painel de IA.

## Fluxos

| Objetivo | Ferramentas |
| --- | --- |
| Criar e editar | `create_sprite`, `set_pixels`, `fill_region`, `transform_region`, `apply_pixel_patch`, `apply_transaction` |
| Imagem e inspeção | `get_visual_feedback`, `get_pixel_matrix`, `analyze_pixel_clusters`, `get_pixel_cluster`, `analyze_sensitivity` |
| Proteções | `lock_region`, `create_palette`, `configure_layer`, `set_semantic_region`, `create_checkpoint` |
| Biblioteca e estilo | `import_reference`, `find_similar_references`, `create_style_profile`, `render_context`, `export_dataset` |
| Propor e revisar | `generate_variation`, `generate_batch`, `reconstruct_image`, `evaluate_candidate`, `rank_candidates`, `apply_candidate` |
| Executar laboratório | `start_generation_experiment`, `get_experiment_results`, `get_experiment_candidate`, `cancel_experiment` |
| Aprender preferências | `record_preference`, `get_preferences` |
| Persistir contexto | `save_work_session`, `append_session_event`, `resume_work_session` |
| Animação | `generate_animation`, `configure_frame`, `analyze_frame_consistency`, `export_frames` |

Coordenadas começam em zero e seguem `[x,y]`. Edições em lote usam `[x,y,[r,g,b,a]]`. Um retângulo usa `[x,y,largura,altura]`. As matrizes percorrem linhas de cima para baixo. Máscaras usam booleanos. Diferenças usam `[x,y,antes,depois]` e conferem o estado anterior. Campos `changed` e `blocked` são listas de coordenadas.

Acesso por arquivo requer caminhos relativos à pasta autorizada. Nomes reservados, pastas internas e caminhos que resolvem fora da pasta são rejeitados. A chave do adaptador multimodal permanece em variável de ambiente do operador.

## Grade e animação

- `recover_pixel_grid(path, colors, width, height)` analisa a concentração das bordas por eixo e sugere resolução e paleta. Omitir as duas dimensões permite escolher a grade automaticamente. O resultado tem RGBA, prévias 1:1 e 4×, paleta, passo e deslocamento quando detectados e um indicador de confiança. Quando a grade é incerta, a prévia usa reconstrução estrutural. Em **Geração**, altere a resolução ou o limite de cores, clique em **Recalcular prévia** e aceite em **Comparação**.
- `import_animation(path)` aceita o manifesto `pixelstudio/spritesheet/1` exportado pelo estúdio, com o PNG de mesmo nome, ou um `animation.json` 3.0 do Agent Sprite Forge com páginas PNG de fallback. Mantenha os PNGs na pasta do manifesto. A importação usa até 128 quadros de até 256 pixels por eixo. Preserva as ações, as durações editáveis de 10 a 60.000 ms e as âncoras do estúdio. No Forge, o nome do pacote vira a ação, a direção inicial é S e o pivô é arredondado para um pixel dentro do quadro. A reprodução no estúdio usa o ciclo da ação. Eventos e transportes de vídeo do pacote ficam fora da importação.
- `normalize_animation(align_feet, colors)` ajusta a ação e a direção do quadro ativo. O ponto de referência é a âncora `pé` quando definida. A estimativa automática usa a base do maior componente visível. `colors` é opcional e limita a paleta aprendida do quadro ativo, ou usa a paleta existente quando ela está bloqueada. O alfa das camadas é preservado. Movimentos que cortariam pixels ou afetariam quadros protegidos são rejeitados em conjunto.
- `analyze_frame_consistency` também mostra as posições de apoio e a diferença entre o último e o primeiro quadro da ação. A diferença na emenda é uma medida para comparar com o restante do movimento.
- `add_animation_effect(kind, radius, position, whole_clip)` desenha `Brilho`, `Faíscas` ou `Corte` em uma camada acima do personagem. Sem posição explícita, usa a primeira âncora disponível entre `efeito`, `arma` e `pivô`, ou o centro aproximado do sprite. A opção de clipe inteiro distribui as fases do efeito por toda a ação e direção atuais. Os efeitos podem ser alterados, ocultados ou desfeitos.

## Direção artística e poses

- Em **Geração**, escolha o tamanho final, o número de cores e o pedido. **Gerar alternativas com IA** abre os campos de perspectiva, luz, estilo, referência opcional e paleta. Configure RD Core ou RD Pro em **Configurar gerador** com uma chave do [Retro Diffusion](https://retrodiffusion.ai/app/guide/api). O estúdio mantém a chave em memória durante a sessão ou lê `PIXELSTUDIO_RD_API_KEY` se você deixar o campo em branco. O pedido e a referência selecionada vão ao provedor quando você confirma a geração, que usa créditos. O conector lê as imagens PNG/GIF que vêm incorporadas na resposta.
- **Trazer alternativas PNG** prepara até quatro imagens locais na resolução e no limite de cores escolhidos. Escolha a alternativa e a base de comparação, compare em 1:1 e em ampliação, e use **Criar novo sprite** para aceitar. Quando uma imagem precisa ser redimensionada, a preparação mantém suas proporções e centraliza a silhueta com transparência binária.
- **Pedir revisão** usa o revisor multimodal configurado no **Painel de IA**. A solicitação inclui as prévias do sprite, medidas, paleta, seleção e proteções. A proposta filtra coordenadas inválidas, entradas duplicadas e pixels protegidos. Revise em **Comparação** antes de aplicar. Quando o quadro ou a camada ativa mudam, o estúdio pede outra revisão.
- **Gerar poses com IA** usa o quadro ativo como referência para repouso, caminhada ou ataque. O adaptador envia o quadro e a descrição ao Retro Diffusion. O estúdio mostra cada quadro com sua duração e a referência antes de inserir. As poses usam a paleta do personagem.
- **Articular camadas** funciona offline. Associe o tronco ao repouso, duas camadas de pernas à caminhada ou a arma ao ataque. Nas propriedades do quadro, âncoras chamadas `tronco`, `perna esquerda`, `perna direita` ou `arma` definem os pivôs. Os quadros novos preservam as camadas estáticas. A operação tem uma entrada no histórico e rejeita poses que cortariam a arte ou alterariam pixels protegidos.
- No MCP local, `preview_directed_sprite` prepara PNGs, `preview_pixel_review` devolve o antes e depois por pixel para `apply_pixel_patch`, `append_sprite_poses` insere PNGs nativos e `generate_rig_animation` cria poses articuladas. Essas ferramentas operam no workspace ou no documento ativo. A geração pelo Retro Diffusion fica no programa e exige confirmação na janela.

## Modelos opcionais

Configure `PIXELSTUDIO_VISION_ENDPOINT` e `PIXELSTUDIO_VISION_MODEL`, ou use **Painel de IA → Configurar revisor visual**. O adaptador envia PNGs em 1×, 4× e 8× a um endpoint compatível com o contrato Chat Completions indicado pelo operador. Use `PIXELSTUDIO_API_KEY` quando o endpoint exigir autenticação. A resposta estruturada contém `summary`, `confidence`, `notes` e uma lista `patch` de até 128 pixels. O editor valida e apresenta a proposta para aprovação. Em execuções assíncronas, as chamadas acontecem apenas quando `model_calls` é maior que zero.

`PIXELSTUDIO_ONNX_MODEL` indica um arquivo ONNX local fornecido pelo operador. O adaptador usa ONNX Runtime e espera uma entrada e uma saída float32 `[1,4,H,W]` em RGBA, com valores normalizados entre 0 e 1. A instalação opcional é `python -m pip install -r requirements-models.txt`. O modelo precisa estar preparado para o contrato e as dimensões usadas. O teste automatizado usa um grafo identidade para verificar inferência, dimensões e fidelidade RGBA.

`PIXELSTUDIO_GRID_MODEL` aceita ONNX ou o manifesto JSON de um modelo discreto treinado localmente. Para ONNX, `PIXELSTUDIO_ONNX_PROVIDERS` aceita providers instalados separados por vírgula, começando pelo preferido. O padrão é CPU. Use **Geração → Modelo de grade** para abrir o modelo pelo editor.

```powershell
python -m benchmarks.train_demo
python -m pixelstudio train-grid local/native-model/training local/native-model/validation local/modelo.json local/validacao.json --colors 40 --seed 42
```

Os datasets exigem manifestos gerados por `export_dataset` ou pelo benchmark, com proveniência e licença. O treino valida os hashes e recusa o mesmo sprite nos dois conjuntos.

## Experimentos

Os métodos `local`, `annealing`, `genetic`, `beam` e `pareto` aceitam semente, iterações, limite de tempo, intensidade, silhueta protegida, pesos, paleta, área e perfis. Os campos opcionais `cpu_seconds`, `candidate_memory_mib`, `patience`, `color_limit`, `target_score`, `procedural_seeds` e `model_calls` controlam a execução. `prompt` inicializa uma camada vazia. A opção `initialize` pede uma nova base procedural na área autorizada. `parent_experiment` e `parent_candidate` criam uma ramificação de um candidato persistido. `model_calls` limita o número de requisições, inclusive quando o serviço de modelo cobra por chamada. Os limites de CPU e memória, respectivamente, medem tempo do processo e bytes das matrizes candidatas.

Registre avaliações pareadas com `decision: "left"` ou `"right"`, IDs dos candidatos e suas métricas em `context.left` e `context.right`. O perfil reaproveita essas preferências no peso dos critérios em futuras execuções. Priorize a inspeção 1:1 para confirmar decisões sugeridas por métricas e estimativas.

As avaliações com IDs de referências ajustam a ordem da biblioteca e da seleção automática. Para gerar lotes independentes fora da janela, `generate_batch` permite de um a quatro workers e mantém o resultado na ordem das sementes. Para impor um orçamento a chamadas de modelo, informe `model_budget` e `model_cost_per_call` na mesma unidade. O limite usa o custo estimado informado e o relatório guarda o total de chamadas tentadas.
