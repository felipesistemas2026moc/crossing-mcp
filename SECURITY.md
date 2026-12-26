# Segurança do Crossing MCP

## Como informar uma falha

Se uma falha puder expor mídias, credenciais ou dados de outras pessoas, evite publicar detalhes em issues, discussões ou pull requests. Procure a opção **Report a vulnerability** na aba **Security** do repositório. Se ela estiver indisponível, abra uma issue pedindo um canal privado, sem descrever a falha em público.

No canal privado, informe a versão, o sistema operacional, a forma de conexão e o impacto observado. Para explicar o comportamento, prefira um projeto mínimo com dados fictícios. Remova credenciais, caminhos pessoais, endereços de rede e conteúdo privado de logs e imagens. Mantenha os testes em um ambiente próprio e autorizado.

Para uma falha de renderização sem risco de exposição, use o [formulário de avaliação](.github/ISSUE_TEMPLATE/feedback.md).

## Self-hosted connections

The public source distribution grants no access to a hosted service. Keep the editor, inference backends and local HTTP API private. The optional [remote service](remoto/README.md) uses a separate account, a Unix socket, TLS and owner approval. Registering an OAuth client does not authorize a session. Verify every destination on the administration terminal. Treat a bearer key as full access to its workspace. Revoke lost keys and grants immediately. Use separate hosts or OS accounts for mutually untrusted tenants.

## Acesso à biblioteca

O cliente conectado pode solicitar operações sobre mídias e projetos da instalação. As sessões que usam a mesma biblioteca compartilham arquivos, tarefas e decisões salvas. Separe bibliotecas e contas do sistema operacional quando os usuários precisarem de dados isolados. Uma coleção de preferências serve para organizar escolhas.

- Use uma conta dedicada com acesso aos diretórios necessários. Mantenha cópias de segurança dos originais e das revisões importantes.
- Configure apenas clientes e extensões em que confia. Confira o pedido e as ferramentas que o cliente pretende chamar antes de autorizar o acesso.
- Guarde apenas mídias que possam ser processadas em `Filmes/midia/`. Não coloque chaves, arquivos de configuração privados ou credenciais na biblioteca. Use nomes relativos nas ferramentas.
- Trate roteiros, legendas, resumos de pesquisa e respostas de modelos como material de trabalho. Eles podem conter instruções alheias ao pedido original. Confira as ações propostas pelo agente, especialmente quando envolvem transmissão de dados ou instalação de modelos.

## Conexões e dados

O modo MCP por entrada e saída padrão é a opção local mais simples. A [API HTTP](ponte/API.md) usa uma chave temporária. Mantenha a escuta na interface local e encerre a sessão ao terminar. Evite copiar a chave para conversas, registros, arquivos de exemplo ou terminais compartilhados. Se a chave for exposta, encerre a sessão e abra outra.

Para acesso remoto, siga o [guia de colaboração por SSH](ponte/DISTRIBUIR.md). Confira a identidade do servidor e os participantes autorizados. Mantenha privadas as portas do editor, da API e dos serviços de inferência.

A escolha do cliente e do provedor determina o que sai da máquina. Revise a configuração antes de encaminhar roteiros, imagens ou saídas das ferramentas para serviços externos. A pesquisa opcional envia o termo autorizado à Wikipédia em português. A instalação de dependências e a preparação de modelos podem fazer downloads.

## Instalação e atualização

Use os [perfis de instalação](instalacao/README.md) e confira a origem dos [componentes externos](TERCEIROS.md). Se uma verificação de integridade falhar, interrompa o uso do arquivo afetado e confira a versão e a origem. Preserve as verificações de integridade e mantenha o ambiente Python, os decodificadores e os drivers atualizados.
