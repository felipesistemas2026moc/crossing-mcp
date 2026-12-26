# Contribuir com o Crossing MCP

Uma contribuição pode começar com um exemplo que mostra um corte ruim, uma correção de legenda, uma tradução ou uma descrição de uma etapa confusa. O [guia principal](README.md) reúne os exemplos e a instalação.

## Avaliar uma versão

Use o [modelo de avaliação](.github/ISSUE_TEMPLATE/feedback.md) ao abrir uma issue. Informe a versão, o objetivo, a ferramenta usada e o resultado observado. Se o problema aparece num vídeo, indique o instante e a resolução. Se puder, reproduza com um dos [exemplos públicos](exemplos/README.md).

Ao comparar qualidade ou desempenho, mantenha a mesma mídia, duração, taxa de quadros e configuração. Identifique o uso de cache e se a medição incluiu voz, geração de clipes ou exportação. Separe o que mediu do que estimou.

Remova dados privados antes de compartilhar trechos de erro, imagens ou projetos. Relate problemas de segurança pelo procedimento de [SECURITY.md](SECURITY.md).

## Preparar uma alteração

1. Use uma cópia de desenvolvimento em uma pasta gravável e instale o [perfil básico](instalacao/README.md) com Python 3.12 de 64 bits. Para testar recursos de voz ou modelos, selecione o perfil correspondente.
2. Crie uma branch e mantenha o foco em uma mudança. Explique qual comportamento deseja corrigir ou acrescentar.
3. Preserve a compatibilidade das ferramentas e dos projetos salvos. Se mudar um contrato, documente os valores padrão e mostre como o cliente deve chamar a ferramenta. Em `produzir_ideia`, quem escreve o roteiro por padrão é o cliente. A delegação ao servidor exige uma escolha explícita.
4. Teste com dados sintéticos em um diretório temporário exclusivo. Use `TRAVESSIA_MCP_HOME` para isolar a biblioteca e `TRAVESSIA_HOME` para isolar o Studio. Evite chamadas externas e downloads nos testes automáticos.
5. Atualize os guias e acrescente um teste para o comportamento corrigido. Se introduzir uma dependência ou um ativo, indique a origem e os termos aplicáveis em [TERCEIROS.md](TERCEIROS.md).

## Executar os testes

Na raiz do projeto, após instalar o perfil básico, o teste de capítulos usa uma biblioteca temporária própria.

**Windows · PowerShell**

```powershell
& ".\.venv\Scripts\python.exe" -I -B ".\ponte\test_capitulos.py" -v
```

**Linux · terminal**

```sh
.venv/bin/python -I -B ponte/test_capitulos.py -v
```

Troque o nome do arquivo pelo teste do módulo alterado. A [integração contínua](.github/workflows/testes.yml) mostra como executar os testes de `ponte/` e `instalacao/` em processos separados. Para mudanças de vídeo, confira também a reprodução do MP4, o áudio, o enquadramento e o tempo das legendas. Ao alterar a fila, verifique cancelamento e retomada.

## Enviar uma contribuição

Descreva no pull request o problema, a mudança, os testes executados e o que ainda precisa ser verificado. Se houver mudanças visuais, prefira comparações feitas com os exemplos públicos. Mantenha bibliotecas pessoais, modelos baixados, ambientes virtuais, chaves, logs e saídas temporárias fora do envio.

Ao enviar código original para o Crossing MCP, você concorda em disponibilizá-lo sob a GNU GPL versão 3 ou posterior (GPL-3.0-or-later). Consulte [LICENSE](LICENSE) para os termos do projeto. Inclua apenas material que possa compartilhar e identifique os componentes de terceiros.
