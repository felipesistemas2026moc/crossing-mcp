"""Per-attempt accounting for one task per worker, with no process enumeration."""
import math
import os
import sys
import time

try:
    import resource
except ImportError:  # Windows clients
    resource = None


def _uso(filhos=False):
    if resource is None:
        return None, None
    try:
        amostra = resource.getrusage(resource.RUSAGE_CHILDREN if filhos else resource.RUSAGE_SELF)
        cpu = amostra.ru_utime + amostra.ru_stime
        # Linux reports KiB. For children this is the largest individual peak.
        rss = amostra.ru_maxrss if sys.platform.startswith('linux') else 0
        return cpu, round(rss/1024, 3) if rss > 0 else None
    except (AttributeError, OSError, ValueError, OverflowError):
        return None, None


def _custo(tarifa, segundos):
    if tarifa:
        try:
            taxa = float(tarifa)
            valor = taxa * (segundos/3600)
            if math.isfinite(valor) and taxa >= 0:
                return dict(estado='estimado', valor=round(valor, 8),
                            base='Duração da execução na unidade da tarifa horária configurada.')
        except (ValueError, OverflowError):
            pass
    return dict(estado='indisponivel')


class Medidor:
    def __init__(self):
        self._inicio = time.monotonic()
        self._cpu = time.process_time()
        self._filhos, _ = _uso(filhos=True)
        self._tarifa = os.getenv('CROSSING_COST_PER_HOUR')

    def resumo(self):
        segundos = max(0., time.monotonic()-self._inicio)
        cpu = max(0., time.process_time()-self._cpu)
        _, pico = _uso()
        filhos, pico_filho = _uso(filhos=True)
        delta = None if self._filhos is None or filhos is None else round(max(0., filhos-self._filhos), 6)
        return dict(duracao_s=round(segundos, 6), cpu_processo_s=round(cpu, 6),
                    cpu_filhos_s=delta, pico_rss_processo_mib=pico,
                    pico_rss_maior_filho_mib=pico_filho, custo=_custo(self._tarifa, segundos),
                    gpu=dict(estado='indisponivel', motivo='Uso da GPU sem atribuição confiável à tarefa.'),
                    escopo='Execução atual. Filhos encerrados e aguardados. Picos RSS independentes '
                           'desde o início do processo. Serviços externos ficam fora da medição.')
