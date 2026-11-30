# Desenvolver e publicar o PixelArt

Abra no Codex ou no VS Code a pasta `Projeto PixelArt`. É nela que você edita, testa e salva as versões com o Git. O GitHub é o destino das versões que você decide publicar.

## O que fica em cada pasta

| Pasta | Conteúdo |
| --- | --- |
| `pixelstudio/`, `tests/`, `docs/` e `packaging/` | Código, testes, documentação e receita para montar o programa. |
| `examples/` | Exemplos originais ou autorizados e revisados para publicação. |
| `local/` | Rascunhos, projetos pessoais, exportações de teste e novas medições. O Git ignora a pasta. |
| `artifacts/` | Evidências antigas já publicadas. O Git ignora arquivos novos aqui, mas continua acompanhando as evidências existentes. |
| `dist/` e `build/` | Programa empacotado e arquivos temporários da compilação. O ZIP portátil vai em Releases. |

Guarde chaves, senhas e dados pessoais fora da pasta do projeto sempre que possível. O `.gitignore` impede que arquivos novos correspondentes às regras entrem por padrão. O arquivo `.env.example` pode documentar variáveis com valores fictícios. Imagens e relatórios em pastas públicas também precisam de revisão.

## Como uma mudança chega ao GitHub

1. **Crie uma branch por mudança.** Uma branch é uma linha de trabalho. Use a `main` atualizada como ponto de partida.

   ```powershell
   git switch main
   git pull --ff-only
   git switch -c melhora-animacao
   ```

2. **Edite e teste.** Registre decisões de produto no [plano de melhorias](PLANO_DE_MELHORIAS.md). Para rodar os testes, use `python -m unittest discover -s tests -v`.

3. **Selecione e confira os arquivos.** Use `git status --short` para ver o que mudou. Adicione os arquivos que você revisou, pelo nome. O exemplo abaixo salva uma alteração em `README.md`.

   ```powershell
   git status --short
   git add -- README.md
   git diff --cached --stat
   git diff --cached
   git commit -m "Atualiza instruções do projeto"
   ```

   Abra imagens e outros binários separadamente. Procure chaves, tokens, endereços, caminhos pessoais, nomes em capturas e dados em metadados. Revise o que foi incluído ao longo de toda a branch, mesmo quando a pasta já estiver limpa.

4. **Confira a branch antes de enviar.** Compare com a `main` do GitHub e confira a autoria dos commits novos. Nas linhas de autor e de committer, use o endereço `@users.noreply.github.com` da sua conta no lugar do e-mail pessoal.

   ```powershell
   git fetch origin
   git log origin/main..HEAD --format="%h %an <%ae> | %cn <%ce>"
   git diff --name-status origin/main...HEAD
   git diff origin/main...HEAD
   ```

   Se removeu algo sensível num commit posterior, confira os commits anteriores da branch também, pois eles seguem no histórico. Um commit ainda fica só no PC. A branch de um repositório público passa a ser pública assim que você faz o push, antes de abrir a revisão.

5. **Publique quando você decidir.** No seu PowerShell, rode `git push -u origin melhora-animacao` com o nome da sua branch. O Git pode pedir login. No GitHub, abra um **pull request** para comparar a branch com a `main`. Em **Files changed**, confirme a lista antes de clicar em **Merge**.

No checkout atual, um `git push` sem destino e branch explícitos falha pela configuração local `push.default=nothing`. Essa trava ajuda com comandos acidentais. Para a IA trabalhar no dia a dia, use **Pedir aprovação** no Codex e deixe a publicação na sua mão.

Nas [preferências de e-mail do GitHub](https://github.com/settings/emails), você pode ativar o [bloqueio de pushes que exponham o e-mail privado](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/blocking-command-line-pushes-that-expose-your-personal-email-address). O [bloqueio de segredos do GitHub](https://docs.github.com/en/code-security/concepts/secret-security/command-line-push-protection) cobre padrões compatíveis de credenciais. A revisão dos arquivos continua sendo a etapa para encontrar dados pessoais comuns.

## ZIP do programa

Para atualizar o código em **Code**, envie os commits pelo fluxo acima. Para distribuir o programa pronto, prepare e teste o ZIP portátil e publique-o em **Releases**. Abra o ZIP antes de publicar e confira se ele contém os executáveis, dependências, avisos de licenças e exemplos revisados. Ao compartilhar só o código, o GitHub também gera um ZIP a partir dos arquivos da versão escolhida.
