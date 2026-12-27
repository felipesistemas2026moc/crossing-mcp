"""Páginas de vinculação sem scripts, fontes, imagens ou cookies de terceiros."""
from html import escape
from starlette.responses import HTMLResponse


def pagina(titulo,texto,corpo='',status=200):
    return HTMLResponse("""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>"""+escape(titulo)+""" · Crossing</title>
<style>
*{box-sizing:border-box}html{color-scheme:dark}
body{margin:0;min-height:100svh;display:grid;place-items:center;background:radial-gradient(ellipse at 5% 5%,#143648,transparent 56%),#091019;color:#eef5fa;font:16px/1.55 system-ui,sans-serif;padding:22px}
main{width:min(100%,490px)}header{display:flex;align-items:center;font-size:20px;font-weight:650;gap:11px;margin-bottom:35px}
svg{width:38px;height:38px}small{margin-left:auto;font-size:12px;font-weight:500;letter-spacing:.08em;color:#90b4c7}
h1{font-size:clamp(25px,6vw,34px);line-height:1.17;letter-spacing:-.035em;margin:0}
p{color:#bed0de;margin:16px 0}b{color:#f0f6f9}section{margin:23px 0;padding:22px;background:#132533;border:1px solid #2b4958;border-radius:16px}
strong{display:block;letter-spacing:.07em;font:650 clamp(24px,7vw,37px) ui-monospace,monospace;color:#72f0cf}
em{font-style:normal;font-size:14px;color:#a6c1d1}
button{font:inherit;font-weight:650;width:100%;background:#76efd3;color:#092620;padding:13px 10px;border:none;border-radius:10px;cursor:pointer}
button+button{background:transparent;color:#c5dae6;margin-top:6px}
button:focus-visible{outline:3px solid #fff}code{overflow-wrap:anywhere;color:#7de8d1}footer{color:#8eabba;font-size:13px;margin-top:25px;border-top:1px solid #25404c;padding-top:16px}
</style></head><body><main>
<header><svg viewBox="0 0 40 40" aria-hidden="true"><rect width="40" height="40" rx="12" fill="#78f4d5"/><path d="M30 10H20a10 10 0 1 0 0 20h10M8 20h24m-6-6 6 6-6 6" stroke="#103240" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>Crossing <small>FELIPE SISTEMAS</small></header>
<h1>"""+escape(titulo)+'</h1><p>'+texto+'</p>'+corpo+
"""<footer>Conexão privada · Crossing MCP</footer></main></body></html>""",status_code=status)


def consentir(codigo,destino,csrf,repetir=False):
    numero=' '.join(codigo[i:i+3] for i in (0,3,6))
    aviso='<p><b>Aguardando a aprovação do administrador.</b> Depois, tente concluir novamente.</p>' if repetir else ''
    return pagina('Autorizar a conexão',
        'O aplicativo em <b>'+escape(destino)+'</b> poderá criar, consultar e exportar arquivos na biblioteca dele por 30 dias. O proprietário pode estender o vínculo até revogação. Seus outros projetos ficam separados.',
        '<section><em>Código de conexão</em><strong>'+escape(numero)+'</strong><em>O pedido vale por 10 minutos.</em></section>'+
        '<p>Abra <b>Conexões de IA</b> no servidor Linux ou pelo atalho administrativo autorizado. Escolha <b>1</b>, digite os nove números, confira o destino e confirme com <b>S</b>. Só então volte aqui e conclua.</p>'+
        '<p>Se você não iniciou este pedido, cancele. Não compartilhe o código pelo chat.</p>'+aviso+
        '<form method="post" action="/consentir"><input type="hidden" name="csrf" value="'+escape(csrf)+'"><button name="acao" value="aceitar">Concluir conexão</button>'+
        '<button name="acao" value="negar">Cancelar</button></form>')
