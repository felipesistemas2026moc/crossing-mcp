"""Turn a brief into time-ordered instructions without changing the requested cast."""
import re
import tomadas

# Each event happens once. Additional windows refine that event, not the entire action.
_FASES={
    'combate':(
        'Establish distance and the line of action','Read the leading gaze and guard',
        'Shift weight into the preparation','Show the opposing reaction on the same axis',
        'Close distance along the line of action','Follow the change of guard and counter motion',
        'Resolve the exchange at the point of contact','Carry momentum into recovery and separation'),
    'poder':(
        'Locate the effect source','Show the quiet change just before activation',
        'Frame the source and foreground occlusion','Begin the energy at its origin',
        'Concentrate the energy without hiding the source','Follow its directional release',
        'Resolve the effect at its destination','Let residual light and debris settle'),
    'corrida':(
        'Establish travel direction','Shift weight forward','Push off against the ground',
        'Accelerate along the path','Match speed with a side view of the torso',
        'Pass the first foreground plane','Follow through the next depth plane',
        'Carry velocity through the exit'),
    'paisagem':(
        'Establish the horizon and depth','Reveal the nearest layer','Follow motion in the middle distance',
        'Bring the main feature into view','Resolve its texture','Follow light across the surface',
        'Reveal the far layer','Settle on the new composition'),
    'dialogo':(
        'Establish the eyeline','Hold the first expression','Read the first gesture',
        'Follow the gaze','Hold for the response','Read the reaction',
        'Resolve the gesture','Return to stillness'),
    'geral':(
        'Establish the main subject in its surroundings','Reveal a defining detail',
        'Show the onset of change','Follow the initial motion','Sustain the motion through depth',
        'Emphasize the defining detail in motion','Resolve the main movement','Settle into the final state')
}
_CAMERAS=('Establishing view','Tight detail','Medium framing','Reverse detail on the same axis',
          'Track the subject','Follow through','Focus on the result','Steady closing view')
_ETAPAS=('enter the beat gently','increase the displacement','sustain the direction',
         'carry motion through the center','pass the midpoint','follow the trailing motion',
         'release the tension','ease into the next beat')
_CAMERA=re.compile(r'\b(?:c[aâ]mera|tracking|zoom|pan(?:ning)?|panor[aâ]mica|travelling|static|fixed|locked|plano fixo|dolly)\b',re.I)


def _dividir(total,n):
    # Distribute pairs first so that a 120 s script is not fragmented into >64 jobs.
    if total<2*n:
        return [1+(i<total-n) for i in range(n)]
    pares,extra=divmod(total//2,n)
    return [2*(pares+(i<extra))+(i==n-1 and total%2) for i in range(n)]


def planejar(op):
    partes=[t.strip() for t in op['prompt'].split('|')]
    if not all(partes):
        raise ValueError('Indique uma ação entre os cortes.')
    tipos=op.get('tipos_fluxo') or ['wan']*len(partes)
    trechos=tomadas.separar(partes,tipos,op['segundos'])
    planos=[]
    for (texto,tipo,ligar),dur in zip(trechos,_dividir(op['segundos'],len(trechos))):
        if tipo in tomadas.ESPACO and dur<=7:
            planos.append(dict(acao=texto,motor='espaco',segundos=dur))
            continue
        if tipo!='wan':
            raise ValueError('Separe o plano procedural em tomadas de até 7 segundos.')
        perfil=tomadas.perfil(texto,tipo)
        n=(dur+1)//2
        # Two windows should show an action followed by its resolution, not two poses.
        fases=({1:[4],2:[3,6],3:[2,5,7],4:[0,2,5,7]}.get(n)
               or [round(i*7/(n-1)) if n<=8 else i*8//n for i in range(n)])
        for i,k in enumerate(fases):
            continuo=ligar or i>0
            passo=_FASES[perfil][k]
            if fases.count(k)>1:
                j=fases[:i].count(k)
                passo+=', '+_ETAPAS[round(j*7/(fases.count(k)-1))]
            camera='Keep the specified camera path' if _CAMERA.search(texto) else _CAMERAS[k]
            if continuo:
                camera+='. Match the preceding frame and direction, no restart'
            acao=texto
            if n>1:
                if len(texto)+len(passo)+2<=2500:
                    acao+='. '+passo
                else:
                    camera=passo+'. '+camera
            planos.append(dict(acao=acao,camera=camera if n>1 or continuo else '',motor='comfyui',
                               referencia=op['fotos'][0] if op['fotos'] and not continuo else None,
                               segundos=min(2,dur-2*i),continuar=continuo))
    return planos
