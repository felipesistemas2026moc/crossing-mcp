# Crossing MCP 0.1.0-beta.5

[**Eclipse • Confronto**](https://felipesistemas2026moc.github.io/crossing-mcp/#confronto) · [1080p MP4](https://github.com/felipesistemas2026moc/crossing-mcp/releases/download/v0.1.0-beta.5/confronto.mp4) · [720p MP4](https://github.com/felipesistemas2026moc/crossing-mcp/releases/download/v0.1.0-beta.5/confronto-720p.mp4)

A quinta beta dá à IA conectada o controle de poses, cortes e efeitos. Consulte `recursos_acao` antes de produzir. O perfil `movimento` adiciona captura DWPose com até dois atores. A CPU permite editar, reanimar e interpolar trechos. O Blender opcional salva a cena 3D editável. Os sete fluxos do ComfyUI dependem de nós, modelos e GPU compatíveis. Validamos a integração neural por simulação. A demonstração usa o motor de CPU.

Beta 5 adds editable choreography, camera cues, passes, optical flow, optional two-person capture and Blender scene export. Run `recursos_acao` first. Seven optional ComfyUI workflows require compatible nodes, weights and a GPU. The workflow tests used a simulated service. The new demo runs on CPU. [Motion guide](https://github.com/felipesistemas2026moc/crossing-mcp/blob/v0.1.0-beta.5/GUIDE.en.md#choreography).

[Quatro passes em sincronia • Four synchronized passes](https://felipesistemas2026moc.github.io/crossing-mcp/#passes) · [MP4](https://github.com/felipesistemas2026moc/crossing-mcp/releases/download/v0.1.0-beta.5/passes.mp4)

### Histórico / History

A quarta beta adiciona um duelo de nove segundos com dois atores articulados. A IA conectada pode gerar e enviar imagens e áudio, alterar os cinco tempos de contato, posicionar sons em estéreo, ouvir trechos e comparar mixagens mantendo a imagem original. O diagnóstico de fluidez confere os tempos dos quadros e aponta trechos para revisão. O motor inclui uma coreografia própria. Os geradores de imagens, música e voz do cliente continuam opcionais e externos.

Beta 4 adds a two-character animated duel with five adjustable contacts. Clients can upload original art and audio, place sound cues, audition short excerpts, compare mixes without re-encoding the picture and inspect frame cadence. Image, music and speech models are supplied by the connected client. [Workflow](https://github.com/felipesistemas2026moc/crossing-mcp/blob/v0.1.0-beta.5/GUIDE.en.md#eclipse).

**Crossing MCP** is the new name of Travessia MCP. This release licenses the original code under GPL-3.0-or-later. The [English field guide](https://github.com/felipesistemas2026moc/crossing-mcp/blob/v0.1.0-beta.5/GUIDE.en.md) covers setup, a 3D shot, character animation, API access and English subtitles for six Portuguese demos. Existing media paths and MCP tool names remain compatible.

[Watch Hana • Prism in Full HD at 60 fps](https://github.com/felipesistemas2026moc/crossing-mcp/releases/download/v0.1.0-beta.5/acao.mp4). The new `@acao` scene animates a full-body sprint and jump with adjustable timing. Hana now anticipates gestures and shifts her gaze as the camera moves. The 3D lake features a banked flight, birds and animated reflections. The new `desfocar` and `panorama` transitions connect shots. The first eight MP4s use externally supplied sound.

A terceira beta traz o nome Crossing MCP, a licença GPL-3.0 ou posterior para o código original e material em inglês. A biblioteca, os identificadores dos projetos e as variáveis de ambiente continuam compatíveis. As vozes, fontes e modelos mantêm as próprias licenças. A personagem Hana ganhou gestos articulados, olhar e cenário em movimento. O voo 3D passa entre ilhas e aves. A montagem incorpora panorâmica e mudança de foco. As novas demonstrações usam voz e efeitos do cliente. Para exigir voz externa, defina `TRAVESSIA_VOZ=cliente`.

A segunda beta corrigiu a criação do cache no Windows quando o dono padrão dos arquivos é um grupo. Diretórios e arquivos novos recebem o identificador do usuário atual. As verificações de propriedade e de redirecionamento permanecem ativas. A mixagem limita o preenchimento ao número exato de amostras e impõe um teto de bytes no WAV temporário. As mídias, os formatos de projeto e a API são iguais aos da primeira beta.

A primeira beta foi a 0.1.0-beta.1. Os números anteriores identificavam etapas internas de desenvolvimento e versões do Studio. Esta linha segue [versionamento semântico](https://semver.org/lang/pt-BR/). O contrato pode mudar durante a beta.

- Instalação por perfil no Windows ou Linux. Diagnóstico de recursos e indicação da técnica antes de produzir.
- Direção pelo cliente conectado e locução própria ou voz brasileira. Escrita por modelos do servidor apenas quando selecionada.
- Personagem Hana, câmera e poses por quadro, sprites, Lume com boca animada e um ambiente 3D de montanha e lago.
- Continuidade, efeitos sonoros, duração em quadros, revisão de movimento, estilos e notas privadas.
- Capítulos com reaproveitamento e retomada de tarefas locais interrompidas.

O pacote de código inclui receitas e onze vídeos em HD e Full HD. [Guia e instalação](https://github.com/felipesistemas2026moc/crossing-mcp/tree/v0.1.0-beta.5) · [Avaliar a versão](https://github.com/felipesistemas2026moc/crossing-mcp/issues/new?template=feedback.md)

**Limites conhecidos.** A verificação de referências é uma triagem. As vozes, o sincronismo e as sugestões visuais precisam de revisão. A animação usa personagens e desenhos dirigidos em camadas. O modo Wan depende de GPU e não foi validado na máquina usada para as demonstrações. A duração longa foi verificada no planejamento e em junções curtas. Os pesos de IA não estão no pacote.
