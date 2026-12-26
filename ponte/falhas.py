"""Stable machine-readable failures alongside the original short task message."""
import errno
import subprocess


def classificar(exc,etapa):
    enviada=getattr(exc,'falha',None)
    if isinstance(enviada,dict) and enviada.get('codigo'):
        return dict({'etapa':etapa,'recuperavel':False},**enviada)
    msg=str(exc)[:650]
    texto=msg.casefold()
    def falha(codigo,recuperavel,acao):
        return dict(codigo=codigo,etapa=etapa,mensagem=msg,recuperavel=recuperavel,acao=acao)
    if isinstance(exc,(TimeoutError,subprocess.TimeoutExpired)) or 'tempo excedido' in texto:
        return falha('TEMPO_EXCEDIDO',True,'Confira o nó e o prazo. Use o mesmo pedido para retomar um redesenho.')
    if 'vram' in texto or 'cuda out of memory' in texto:
        return falha('VRAM_INSUFICIENTE',True,'Verifique a memória livre do nó. Tente um lote menor ou aguarde.')
    if isinstance(exc,MemoryError) or 'memória livre' in texto or 'out of memory' in texto:
        return falha('RAM_INSUFICIENTE',True,'Confira a RAM livre e tente um trecho menor.')
    if getattr(exc,'errno',None)==errno.ENOSPC or any(k in texto for k in ('espaço livre','espaço insuficiente','mib livres')):
        return falha('DISCO_INSUFICIENTE',True,'Consulte o espaço de saída, checkpoints e temporários.')
    if 'prévia alterada' in texto or 'prévia inválida' in texto:
        return falha('REVISAO_VISUAL',False,'Revise a prévia atual antes de exportar.')
    if isinstance(exc,ImportError) or any(k in texto for k in ('instale ','modelo ausente','pesos ausentes','modelo indisponível','configure crossing_blender')):
        return falha('DEPENDENCIA_AUSENTE',False,'Verifique diagnosticar e recursos_acao. Configure a dependência pedida.')
    if isinstance(exc,(ValueError,FileNotFoundError)):
        return falha('ENTRADA_INVALIDA',False,'Confira os parâmetros e arquivos da etapa.')
    return falha('FALHA_PROCESSAMENTO',False,'Consulte o diagnóstico da etapa e tente reproduzir com um trecho curto.')


def interrupcao(etapa):
    return dict(codigo='PROCESSO_INTERROMPIDO',etapa=etapa,recuperavel=False,
                acao='Verifique se há uma saída válida antes de repetir o pedido.')
