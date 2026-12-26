# Travessia para clientes de IA por HTTP

O servidor Linux executa as ferramentas e mantém a biblioteca. Use esta ponte quando seu cliente puder chamar funções ou importar OpenAPI. O modelo sugere uma operação, o cliente envia os argumentos ao Travessia e devolve o resultado ao modelo. A escolha do provedor, a autorização de cada ação e o envio de dados ao modelo ficam no cliente.

## Direção editorial com IA no Linux

O Travessia também pode consultar um modelo instalado no próprio servidor, mesmo que seu cliente só faça chamadas HTTP. Para começar com uma ideia, consulte `modelos_ia` e depois use `produzir_ideia`. Para pedir uma opinião sobre um filme, use `consultar_ia`. Os mesmos nomes aparecem nos clientes MCP.

| Função | Quando usar |
| --- | --- |
| `modelos_ia` | Consulte com `{}`. A resposta imediata informa os modelos anunciados e se os modelos integrados estão prontos |
| `produzir_ideia` | Envie a ideia e os parâmetros de produção do catálogo. O cliente fornece `roteiro` por padrão. Para delegar a escrita, use `roteirista="servidor"` sem roteiro |
| `consultar_ia` | Peça roteiro ou avaliação visual. O resultado é uma proposta para revisão, sem editar o projeto |
| `tarefa` | Consulte o identificador retornado para acompanhar o processamento até a conclusão |

Para pedir só um roteiro, envie o corpo abaixo a `POST /v1/tools/consultar_ia`.

```json
{
  "modelo": "automatico",
  "pedido": "Escreva uma narração para três cenas de uma viagem da Terra ao Sol em 20 segundos."
}
```

Para avaliação visual, inclua o campo `projeto` com o identificador real de uma revisão da biblioteca. O Travessia prepara uma folha de contato JPEG e a envia ao modelo escolhido junto com seu pedido. O modelo pode comentar os quadros visíveis. Para verificar duração, movimento, áudio ou sincronismo, use também `revisar` com o MP4 exportado.

O resultado editorial validado inclui `modelo`, `visual`, `roteiro`, `genero`, `notas` e `sugestoes`. Cada sugestão reúne o número da cena, a partir de 1, e o texto em `sugestao`. As respostas continuam sujeitas a erros de interpretação. Revise o texto antes de aproveitá-lo em `planejar` ou `produzir`. A consulta recusa respostas com chamadas de ferramentas e não executa comandos do modelo.

### Selecionar modelos

Use os identificadores anunciados por `modelos_ia`. O modo `automatico` considera a memória e as medições disponíveis para escolher entre os modelos integrados. Na seleção manual, `local:roteiro` atende a pedidos de texto e `local:visao` pode examinar a folha de contato. O processo de inferência é temporário e usa uma credencial própria. O cliente precisa somente da credencial da API do Travessia.

Para usar outros modelos locais, configure o ambiente **no Linux**, antes de iniciar a ponte. Os conectores consultam o inventário em `127.0.0.1` e exigem o nome exato de um modelo já disponível. Para Ollama, use `ollama:` seguido do identificador completo da tag. Para servidor compatível com Chat Completions, use `chat:` seguido do ID em `/v1/models`. Alterar o ambiente do PC que abriu o túnel não altera o servidor.

| Variável do servidor | Comportamento |
| --- | --- |
| `TRAVESSIA_OLLAMA_PORTA` | Porta 11434 por padrão. Use 0 para desativar a consulta |
| `TRAVESSIA_CHAT_PORTA` | Porta local do serviço compatível. Desativado por padrão |
| `TRAVESSIA_CHAT_VISAO` | IDs sem prefixo, separados por vírgulas, de modelos visuais confirmados quando o inventário não descreve essa capacidade |
| `TRAVESSIA_CHAT_SCHEMA` | Use 1 se o servidor aceitar `response_format.json_schema`. O padrão solicita `json_object`. A aplicação valida o resultado nos dois casos |
| `TRAVESSIA_CHAT_TOKEN` | Credencial opcional do serviço compatível, enviada somente no cabeçalho de autenticação das chamadas desse conector. Forneça pelo ambiente protegido do processo |
| `TRAVESSIA_IA_TIMEOUT` | Limite de 5 a 300 segundos por consulta. O padrão para conectores adicionais é 120 segundos |

Os conectores não baixam modelos e não seguem redirecionamentos nem proxies HTTP. O conector Ollama rejeita identificadores marcados como remotos ou de nuvem. Habilite somente servidores locais de confiança que processem os dados na própria máquina. Um serviço local configurado como intermediário pode repassar o conteúdo para fora. A consulta aceita um único JPEG de até 2 MiB e 12 megapixels, remove os metadados e limita o lado maior a 1.280 pixels. Se o modelo não confirmar visão, a imagem não é enviada. A resposta tem limite de 512 tokens. Para projetos extensos, solicite uma análise por trecho.

## No próprio Linux

Em um terminal interativo da conta que mantém o Travessia, execute o comando abaixo a partir da pasta pessoal. A sessão usa o ambiente Python instalado no servidor.

```sh
sh travessia/ponte/iniciar.sh api-terminal
```

A janela mostra uma chave temporária depois de reservar a porta. Use o endereço `http://127.0.0.1:17640` no cliente que roda no mesmo Linux. Pressione Enter ao terminar. Esse modo exige um terminal interativo, recusa saída redirecionada e dispensa serviço permanente.

## De outro computador com SSH

Configure o perfil SSH `travessia-host` com autenticação por chave e identidade do servidor já conferida. Use o comando abaixo em Linux, macOS ou Windows com OpenSSH. Ele inicia a sessão no Linux e conecta a porta do computador local pelo túnel. O computador cliente precisa apenas do SSH e do aplicativo que usará as ferramentas.

```sh
ssh -t -o BatchMode=yes -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -L 127.0.0.1:17640:127.0.0.1:17640 travessia-host sh travessia/ponte/iniciar.sh api-terminal
```

Use `http://127.0.0.1:17640` no cliente local. Mantenha a conexão aberta. Pressione Enter para fechar. Escolha apenas uma forma de abrir a API por vez. Não publique a porta na rede e evite terminais gravados ou compartilhados.

## Para clientes que já aceitam MCP

Configure o transporte `stdio`. A configuração abaixo inicia o MCP no Linux por SSH sem abrir a API HTTP. Cada cliente pode adotar um nome diferente para a seção de servidores.

```json
{
  "mcpServers": {
    "travessia": {
      "command": "ssh",
      "args": [
        "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=20",
        "-o", "ServerAliveCountMax=3", "travessia-host",
        "sh", "travessia/ponte/iniciar.sh", "mcp"
      ]
    }
  }
}
```

Para um cliente MCP no próprio Linux, use `sh` com o caminho absoluto de `travessia/ponte/iniciar.sh` e o argumento `mcp`. Esse transporte usa a autorização da conta do sistema. O protocolo precisa de entrada e saída exclusivas, sem TTY e sem chave HTTP.

## Atalho opcional no Windows

1. Use a máquina com Python e o perfil SSH `travessia-host` já configurado, com a identidade do servidor conferida e autenticação por chave funcionando.
2. Abra **Abrir API Travessia.cmd**. O atalho estabelece um túnel SSH e consulta a biblioteca. Deixe o terminal aberto.
3. Configure o endereço `http://127.0.0.1:17640` e o tipo de autenticação **Bearer**. Se o cliente tiver um campo de token, copie somente o valor depois de `Bearer`. Em um campo de cabeçalho completo, use a linha `Authorization` mostrada no terminal. Desative a persistência da credencial no cliente.
4. Para clientes OpenAPI, importe `http://127.0.0.1:17640/openapi.json` com a mesma autenticação. O cliente precisa conseguir autenticar também o carregamento do esquema.
5. Pressione Enter para encerrar. Uma nova sessão cria outra chave. Acompanhe trabalhos já enviados pela ferramenta `recentes` ao reconectar.

Guarde o token apenas na sessão do cliente local. Qualquer pessoa que tenha a chave e acesso ao endereço poderá usar as ferramentas do seu acervo, inclusive criar vídeos e cancelar tarefas. Evite compartilhar capturas do terminal ou enviar o cabeçalho ao modelo. Confira os argumentos antes de autorizar ações custosas e trate o conteúdo das mídias como dados.

O endereço só aceita conexões locais. Uma IA executada exclusivamente em uma nuvem externa precisará de um aplicativo intermediário no próprio Linux ou em uma máquina conectada ao túnel. A ponte fornece funções de vídeo. O chat e a inferência do modelo continuam no cliente escolhido. O Travessia não solicita chaves de provedores de IA.

## Catálogos e chamadas

Todas as rotas exigem o cabeçalho `Authorization: Bearer <token>`. Os catálogos são montados com as ferramentas registradas no servidor ativo, inclusive quando uma nova ferramenta for acrescentada ao MCP.

| Método e caminho | Uso |
| --- | --- |
| `GET /openapi.json` | Esquema OpenAPI 3.1 com uma operação por ferramenta |
| `GET /v1/tools` | Funções no formato de Chat Completions, dentro de `tools` |
| `GET /v1/tools?formato=responses` | Funções com `name` e `parameters` diretamente na descrição |
| `GET /v1/tools?formato=anthropic` | Funções com `input_schema` |
| `GET /v1/tools?formato=gemini` | Grupo `functionDeclarations` com `parametersJsonSchema` |
| `POST /v1/tools/{nome}` | Executa com os argumentos da função no corpo JSON |
| `GET /v1/videos/{grupo}/{nome}` | Lê o MP4 completo ou um intervalo de bytes |
| `HEAD /v1/videos/{grupo}/{nome}` | Consulta os cabeçalhos do vídeo |

O cliente seleciona o catálogo e fornece ao modelo somente as descrições necessárias. Os limites de esquema e os formatos aceitos podem variar conforme o cliente. Confira se ele suporta os termos de JSON Schema presentes nas funções escolhidas. No retorno de uma chamada de função, valide o nome contra o catálogo, converta os argumentos em objeto JSON e envie esse objeto diretamente ao caminho da ferramenta. Uma função sem argumentos recebe `{}`. Devolva ao modelo o conteúdo de `resultado` com o identificador da chamada original. Uma prévia JPEG chega em uma lista de blocos com `type`, `mimeType` e `data` em Base64.

### Consulta local em Python

O exemplo mostra quantas ferramentas estão disponíveis e lista as revisões recentes. Execute-o em um terminal separado enquanto a API estiver aberta. A credencial é lida com a digitação oculta.

```python
from getpass import getpass
from http.client import HTTPConnection
import json

token = getpass("Token temporário do Travessia: ")

def consultar(metodo, caminho, dados=None):
    con = HTTPConnection("127.0.0.1", 17640, timeout=35)
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    try:
        corpo = None if dados is None else json.dumps(dados).encode()
        con.request(metodo, caminho, corpo, headers)
        resposta = con.getresponse()
        valor = json.load(resposta)
        if resposta.status != 200:
            raise RuntimeError(valor.get("erro", "Falha na chamada"))
        return valor
    finally:
        con.close()

print(len(consultar("GET", "/v1/tools")["tools"]))
print(consultar("POST", "/v1/tools/avaliar_trabalho",
                {"pedido": "Filme narrado com voz feminina e fotos", "duracao": 20,
                 "arquivos": ["@2", "@4"], "resolucao": "fullhd"})["resultado"]["etapas"])
print(consultar("POST", "/v1/tools/recentes", {})["resultado"])
```

### Fluxo de produção

1. Consulte `recursos` para descobrir mídias e capacidades. Use a Central do Travessia para adicionar arquivos à biblioteca.
2. Chame `criar_filme` com o plano abaixo ou use `exemplo` com `{}`. Guarde o campo `projeto` devolvido.

```json
{
  "filme": {
    "nome": "Estrelas",
    "formato": "vertical",
    "cenas": [{"fonte": "@voo", "duracao": 3, "titulo": "Estrelas"}]
  }
}
```

3. Confira `previa` com o projeto e, se necessário, crie uma revisão com `editar`. Use o identificador da revisão escolhida em `exportar`.
4. Consulte `tarefa` até o estado final. Para um resultado com fonte `exportados/filme.mp4`, use `GET /v1/videos/exportados/filme.mp4`. Codifique caracteres especiais do nome na URL. Para ler um trecho, envie, por exemplo, `Range: bytes=0-127`.

## Limites e diagnóstico

O corpo aceita até 512 KiB de JSON UTF-8 em 12 segundos com `Content-Type: application/json`. Há até quatro chamadas simultâneas às ferramentas. O download admite arquivos MP4 diretamente em `midia`, `gerados` ou `exportados`, com um intervalo por requisição. A API usa loopback em ambas as pontas do túnel. Rejeita origens externas e não habilita CORS. A credencial não é aceita na URL.

| Código | Ação sugerida |
| --- | --- |
| 401 | Confira o token da janela atual |
| 403 | Verifique Host e Origin. Use o endereço local configurado |
| 404 | Confira a ferramenta ou o nome do MP4 no acervo |
| 413 ou 415 | Reduza o corpo ou envie JSON sem compactação |
| 422 | Confira os campos, as mídias e os recursos do servidor |
| 429 | Aguarde uma das chamadas terminar |

Na pasta do Travessia, execute `python -I -B ponte/abrir_api.py --testar` para conferir o túnel, a recusa de acesso sem chave, o catálogo, OpenAPI e a leitura da biblioteca. Esse modo encerra a sessão sem exibir a chave. Feche a sessão anterior antes de testar. Se a conexão falhar, confira a disponibilidade do servidor, o perfil SSH e se a porta 17640 está livre nas duas pontas.

Para desenvolvedores, `python -I -B ponte/test_api.py` executa testes de integração em uma porta temporária de loopback com as dependências locais da ponte. Usa uma biblioteca descartável e dispensa SSH.

Execute `python -I -B ponte/test_cliente_ia.py` para verificar os dois conectores com servidores locais simulados. O teste também valida os argumentos da criação de filme nos quatro formatos de catálogo e chama a função do Travessia em uma biblioteca temporária. A avaliação da qualidade de um modelo instalado exige uma consulta real.
