# Limites verificados

- Material, perspectiva, direção da luz e artefatos são inferências ou indicadores. Nenhum deles mede reconhecimento humano. A validação artística e o uso em contexto dependem de inspeção humana ou de um avaliador visual configurado.
- O vocabulário procedural cobre as categorias documentadas e um conjunto de materiais, cores e orientações. Instruções arbitrárias de linguagem e decisões perceptivas dependem de um modelo multimodal configurado pelo operador.
- Os projetos aceitam até 256 pixels por eixo, 128 frames, 32 camadas por frame e um orçamento de 48 MiB para dados de edição. Uma prévia PNG produz até 40 milhões de pixels por imagem. As prévias Qt ampliadas desenham a matriz original na área visível e oferecem rolagem.
- GIF trabalha com paleta limitada, transparência binária e duração em centésimos de segundo. Use PNG, APNG ou o projeto editável para preservar alfa gradual.
- As sequências de demonstração usam poses procedurais, deslocamentos discretos e efeitos. Perspectivas e anatomia redesenhadas para cada direção podem ser editadas quadro a quadro a partir da arte de base.
- A detecção de grade é heurística. Imagens com células de tamanhos variados podem exigir resolução manual. O apoio automático também é uma estimativa. Defina a âncora `pé` quando gestos, saltos ou efeitos dificultarem localizar o apoio.
- A importação de atlas do Forge usa quadros PNG e metadados editáveis. Eventos, políticas especiais de reprodução e arquivos de vídeo permanecem no pacote de origem.
- Os movimentos locais articulam camadas e preservam as partes estáticas. A arte precisa ter as partes móveis separadas e espaço para a pose. A qualidade da animação gerada depende do provedor e da inspeção dos quadros.
- O adaptador do Retro Diffusion foi testado com respostas simuladas. Uma execução real com credencial e créditos ainda é necessária para verificar latência, formato das respostas da conta e qualidade da geração.
- O cancelamento é cooperativo entre avaliações. Uma chamada multimodal em andamento termina conforme o timeout do adaptador. O orçamento de modelo usa o custo estimado por chamada informado pelo operador.
- Os testes multimodais validam o contrato HTTP e o envio de PNG, com endpoint de teste. Avaliações artísticas por modelos reais exigem configuração externa. A inferência ONNX foi verificada com um grafo identidade. Treinamento e fine-tuning com dados reais exigem corpus adequado e validação separada.
- As medições atuais são de CPU. Backends C++ com pybind11, GPU experimental e comparações com LPIPS dependem de implementação, corpus ou hardware adequado e estão registrados na matriz de rastreabilidade.
