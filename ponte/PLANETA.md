# One-shot orbital descent · Descida orbital

Pass the following object to `criar_sequencia`. The same seeded spherical world is sampled from orbit, through the cloud bank and over the volcano. No images or network connection are required. After validation set `validar_apenas` to `false`, check `previa` at several times and run `revisar` before `exportar`.

```json
{
  "fps": 24,
  "resolucao": "hd",
  "validar_apenas": true,
  "planos": [{
    "tipo": "planeta",
    "duracao": 15,
    "semente": 42,
    "exigencias": ["terreno", "atmosfera", "nuvens", "vulcao", "lava", "trajetoria"],
    "planeta": {
      "vento": 1,
      "nuvens": 1,
      "lava": 1,
      "exposicao": 1
    }
  }]
}
```

For custom flight paths, add `chaves` inside `planeta`. The default path is equivalent to this array.

```json
[
  {"progresso": 0, "altitude": 3, "latitude": -33, "mergulho": 87, "inclinacao": 0},
  {"progresso": 0.28, "altitude": 0.47, "latitude": -15, "mergulho": 69, "inclinacao": -6},
  {"progresso": 0.52, "altitude": 0.08, "latitude": -6.3, "mergulho": 49, "inclinacao": 5},
  {"progresso": 0.72, "altitude": 0.026, "latitude": -3.4, "mergulho": 24, "inclinacao": -4},
  {"progresso": 1, "altitude": 0.0116, "latitude": -1.58, "mergulho": 12, "inclinacao": 0}
]
```

Use 2–48 ordered keys from 0 to 1 in shot time. Altitude is measured above the base sphere in planet radii, between 0.011 and 12. Latitude is measured along the meridian through the summit at 0°. The camera faces increasing latitude. Pitch (`mergulho`) is measured below the horizon, roll (`inclinacao`) about the optical axis and vertical field of view (`campo_visual`, default 44°) in degrees. The camera uses piecewise cubic Hermite interpolation with logarithmic altitude. For a locked camera use two identical poses at progress 0 and 1. Use the outer `velocidade` to change the motion of clouds, ash and lava independently of flight time.

The planet is an artistic simulation. Relief is resolved near the volcanic site. The cloud and ash layers use finite ray samples. Atmospheric scattering is approximate and distances are compressed. The renderer has no map of Venus, external sky, ocean, subsurface fluid solver or scientific scale model. Work scales with resolution and the number of rays near the ground. Preview at the target framing before a long render.

## Português

Envie o primeiro exemplo a `criar_sequencia`. Para dirigir o voo, copie a segunda lista para `planeta.chaves`. Use de 2 a 48 chaves crescentes de 0 a 1. A altitude acima da esfera é medida em raios planetários. A latitude acompanha o meridiano do vulcão, cuja cratera fica no zero. O mergulho mede graus abaixo do horizonte, a inclinação controla a rotação da câmera e o campo visual vertical padrão é de 44°. Duas posições iguais no início e no fim mantêm a câmera fixa com o mundo em movimento.

A atmosfera, o relevo local e a lava são aproximações artísticas. Não há mapa real de Vênus, oceano ou simulação física de fluidos. Depois de validar, use `validar_apenas=false` e confira a prévia em 0, 8, 10 e 14,9 segundos antes da revisão e da exportação.
