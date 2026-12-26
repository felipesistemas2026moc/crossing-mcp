"""Exportador interno do Crossing. O Blender recebe só dados numéricos preparados."""
import json
from pathlib import Path
import sys


def criar(raiz):
    import bpy
    from mathutils import Matrix,Vector

    bpy.ops.wm.read_factory_settings(use_empty=True)
    cena = bpy.context.scene
    cena.name = 'Bloqueio de ação'
    cena.world = bpy.data.worlds.new('Estúdio')
    cena.world.color = (.026,.035,.058)
    cena.render.resolution_percentage = 100
    cena.render.image_settings.file_format = 'PNG'
    cena.render.filepath = '//quadros/'
    cena['Profundidade'] = 'Estimativa de pose 2D. Os volumes são editáveis.'
    cena.view_layers[0].use_pass_z = True
    cena.view_layers[0].use_pass_object_index = True
    bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'

    def grupo(nome):
        col = bpy.data.collections.new(nome)
        cena.collection.children.link(col)
        return col

    grupos = {j:grupo(f'Ator {j}') for j in (1,2)}
    estudio = grupo('Câmeras e iluminação')
    def material(rgb):
        m = bpy.data.materials.new('Cor %02x%02x%02x'%tuple(rgb))
        m.diffuse_color = tuple((c/255.)**2.2 for c in rgb)+(1.,)
        m.roughness = .37
        return m

    bpy.ops.mesh.primitive_plane_add(size=26)
    piso = bpy.context.object
    piso.name = 'Piso de referência'
    # A distância ao chão é desconhecida. Preserve a referência no visor
    # sem ocultar pés em saltos, agachamentos ou aproximações da câmera.
    piso.display_type = 'WIRE'
    piso.hide_render = True
    piso.data.materials.append(material([33,47,67]))
    for nome,pos,forca,cor in (('Principal',(-4,-4,5),860,(.79,.93,1.)),
                               ('Recorte',(3,3,3),1060,(1.,.67,.48)),
                               ('Preenchimento',(4,-2,1),350,(.49,.69,1.))):
        luz = bpy.data.lights.new(nome,'AREA')
        luz.energy,luz.size,luz.color = forca,4.,cor
        obj = bpy.data.objects.new(nome,luz)
        estudio.objects.link(obj)
        obj.location = pos
        obj.rotation_euler = (-Vector(pos)).to_track_quat('-Z','Y').to_euler()

    bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=16,radius=1)
    molde = bpy.context.object
    malha = molde.data
    for pol in malha.polygons:
        pol.use_smooth = True
    bpy.data.objects.remove(molde,do_unlink=True)
    malhas,atores,cameras = {},{},{}
    with (raiz/'cena.jsonl').open(encoding='utf8') as dados:
        meta = json.loads(next(dados))
        cena.frame_start,cena.frame_end = 1,meta['quadros']
        cena.render.resolution_x,cena.render.resolution_y = meta['largura'],meta['altura']
        cena.render.fps = round(meta['fps'])
        cena.render.fps_base = cena.render.fps/meta['fps']
        cena['Primeiro quadro de origem'] = meta['inicio_quadro']
        piso.location.z = meta['piso']
        for n,linha in enumerate(dados,1):
            visores,pecas = json.loads(linha)
            for nome,m in visores.items():
                if nome not in cameras:
                    dados_cam = bpy.data.cameras.new(nome)
                    dados_cam.sensor_fit = 'VERTICAL'
                    dados_cam.sensor_height = 24.
                    dados_cam.lens = 24.*meta['focal']
                    cam = bpy.data.objects.new(nome,dados_cam)
                    estudio.objects.link(cam)
                    cam.rotation_mode = 'QUATERNION'
                    cameras[nome] = cam
                cam = cameras[nome]
                cam.location = m['posicao']
                base = Matrix((m['direita'],m['cima'],-Vector(m['frente'])))
                cam.rotation_quaternion = base.transposed().to_quaternion()
                if n==1 or nome in ('orbita','aproximar'):
                    cam.keyframe_insert(data_path='location',frame=n)
                    cam.keyframe_insert(data_path='rotation_quaternion',frame=n)
            presentes = set()
            for nome,ator,cor,centro,eixo,raio,comprimento in pecas:
                chave = (ator,nome)
                if chave not in atores:
                    rgb = tuple(cor)
                    if rgb not in malhas:
                        mesh = malha.copy()
                        mesh.materials.append(material(rgb))
                        malhas[rgb] = mesh
                    obj = bpy.data.objects.new(f'{ator} {nome}',malhas[rgb])
                    grupos[ator].objects.link(obj)
                    obj.pass_index = ator
                    obj.rotation_mode = 'QUATERNION'
                    if n>1:
                        obj.scale = (0.,0.,0.)
                        obj.keyframe_insert(data_path='scale',frame=n-1)
                    atores[chave] = obj
                obj = atores[chave]
                presentes.add(chave)
                obj.location = centro
                q = Vector(eixo).to_track_quat('Z','Y')
                if q.dot(obj.rotation_quaternion)<0:
                    q.negate()
                obj.rotation_quaternion = q
                obj.scale = (raio,raio,comprimento)
                for prop in ('location','rotation_quaternion','scale'):
                    obj.keyframe_insert(data_path=prop,frame=n)
            for chave,obj in atores.items():
                if chave not in presentes:
                    obj.scale = (0.,0.,0.)
                    obj.keyframe_insert(data_path='scale',frame=n)
    if n!=cena.frame_end or not atores:
        raise ValueError('Quadros ausentes no bloqueio 3D.')
    cena.camera = cameras[meta['camera']]
    cena.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(raiz/'cena.blend'),check_existing=False,compress=False)


if __name__=='__main__':
    criar(Path(sys.argv[sys.argv.index('--')+1]).resolve())
