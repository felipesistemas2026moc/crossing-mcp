"""Internal, trusted Blender batch script. Input is numeric pose and mesh data only."""
import json
import math
from pathlib import Path
import sys

import numpy as np


def _unit(v,alt):
    d = np.linalg.norm(v)
    return v/d if d>1e-7 else np.asarray(alt,float)


def _bones(sample):
    """Rest and animated endpoints. Convert Crossing (X,Y,Z) to Blender (X,-Z,Y)."""
    p = {key:np.array([x,-z,y],float) for key,(x,y,z) in sample['pose'].items()}
    e = sample['expressao']
    up = np.array([0.,0.,1.])
    base,chest,neck,head = [p[k] for k in ('pelvis','chest','neck','head')]
    face = _unit(p['nose']-head,[0,-1,0])
    side = _unit(np.cross(up,face),[1,0,0])
    face = _unit(math.cos(e['virar'])*face+math.sin(e['virar'])*side+e['inclinar']*up,face)
    side = _unit(np.cross(up,face),side)
    vertical = _unit(np.cross(face,side),up)
    bones = {}
    def add(name,parent,a,b):
        if np.linalg.norm(b-a)<.0005:
            b = a+.005*up
        bones[name] = (parent,a,b)
    spine = .46*base+.54*chest
    add('Root',None,base-.13*up,base)
    add('Pelvis','Root',base,base+.22*(spine-base))
    add('Spine','Pelvis',base,spine)
    add('Spine.001','Spine',spine,chest)
    add('Chest','Spine.001',chest,neck)
    add('Neck','Chest',neck,head)
    add('Head','Neck',head,head+.115*vertical)
    add('Nose','Head',head+.05*face,head+.108*face)
    add('Jaw','Head',head-.04*vertical,head-(.09+.036*e['boca'])*vertical+.085*face)
    for suffix,sign in (('l',1),('r',-1)):
        code = '.'+suffix.upper()
        def joint(name):
            return p[name+'_'+suffix]
        shoulder,elbow,wrist = map(joint,('shoulder','elbow','wrist'))
        hip,knee,ankle,toe = map(joint,('hip','knee','ankle','toe'))
        add('Clavicle'+code,'Chest',chest,shoulder)
        add('UpperArm'+code,'Clavicle'+code,shoulder,elbow)
        add('Forearm'+code,'UpperArm'+code,elbow,wrist)
        palm = _unit(wrist-elbow,face)
        palm_side = _unit(np.cross(palm,up),side)*sign
        knuckle = wrist+.069*palm
        add('Hand'+code,'Forearm'+code,wrist,knuckle)
        add('Thumb'+code,'Hand'+code,wrist+.018*palm,knuckle+.045*palm_side)
        for j,finger in enumerate(('Index','Middle','Ring','Little')):
            a = knuckle+(.026-j*.017)*palm_side
            add(finger+code,'Hand'+code,a,a+(.041-.004*j)*palm-.012*up)
        add('Thigh'+code,'Pelvis',hip,knee)
        add('Shin'+code,'Thigh'+code,knee,ankle)
        add('Foot'+code,'Shin'+code,ankle,toe)
        add('Toe'+code,'Foot'+code,toe,toe+.045*_unit((toe-ankle)*[1.,1.,0.],face))
        eye = head+face*.074+side*.041*sign+vertical*.017
        sight = face+.29*e['olhar_x']*side+.28*e['olhar_y']*vertical
        add('Eye'+code,'Head',eye,eye+.031*sight)
        brow = eye+.025*face+vertical*(.025-.01*e['sobrancelhas'])
        add('Brow'+code,'Head',brow-.018*side*sign,brow+.018*side*sign+.015*vertical*e['sobrancelhas'])
        lid = eye+.027*face
        add('Lid'+code,'Head',lid,lid+(.018-.016*e['piscar'])*vertical)
        lip = head+.099*face-.057*vertical
        add('Lip'+code,'Jaw',lip,lip+.032*sign*side+.01*vertical*e['sorriso'])
    return bones


def _weights(vertices,bones):
    """Single influence per vertex. The inverse bind cancels it exactly in each sampled pose."""
    best = np.full(len(vertices),np.inf)
    ids = np.zeros(len(vertices),np.int32)
    for i,(name,(_,a,b)) in enumerate(bones.items()):
        if name=='Root':
            continue
        delta = b-a
        rel = vertices-a
        u = np.clip(np.sum(rel*delta,axis=1)/(delta@delta),0.,1.)
        d = np.sum((rel-u[:,None]*delta)**2,axis=1)
        ids[d<best] = i
        best = np.minimum(best,d)
    return ids


def _correct(vertices,indices,transforms):
    """Map the simulated surface back through the current rest-to-pose transform."""
    m = np.asarray(transforms,dtype=np.float32)[indices]
    return np.einsum('nij,nj->ni',m[:,:3,:3],vertices)+m[:,:3,3]


def _material(bpy,rgb):
    name = 'Paint %06X'%rgb
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    color = tuple(((rgb>>shift&255)/255.)**2.2 for shift in (16,8,0))+(1.,)
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = color
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    if bsdf:
        bsdf.inputs['Base Color'].default_value = color
        bsdf.inputs['Roughness'].default_value = .58
    return mat


def _actor(bpy,collection,index,bones,vertices,root):
    label = 'Actor %d'%(index+1)
    rig = bpy.data.objects.new(label+' | FK + IK',bpy.data.armatures.new(label+' skeleton'))
    collection.objects.link(rig)
    rig.show_in_front = True
    rig.data.display_type = 'STICK'
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for name,(parent,a,b) in bones.items():
        bone = rig.data.edit_bones.new(name)
        bone.head = a.tolist()
        bone.tail = b.tolist()
        if parent:
            bone.parent = rig.data.edit_bones[parent]
        bone.use_connect = False
        bone.inherit_scale = 'NONE'
        bone.use_deform = name!='Root'
    bpy.ops.object.mode_set(mode='OBJECT')
    rig.select_set(False)
    targets = {}
    for side in ('.L','.R'):
        for name,parent in (('Forearm','UpperArm'),('Shin','Thigh')):
            bone = rig.pose.bones[name+side]
            ik = bone.constraints.new('IK')
            ik.name = 'Optional IK | '+name+side
            ik.influence = 0.
            ik.chain_count = 2
            ik.use_stretch = False
            ik.use_tail = True
            for pole in (False,True):
                obj = bpy.data.objects.new(label+(' | Pole ' if pole else ' | IK ')+name+side,None)
                obj.empty_display_type = 'SPHERE' if pole else 'CUBE'
                obj.empty_display_size = .045
                obj.hide_render = True
                collection.objects.link(obj)
                targets[name+side,parent+side,pole] = obj
                if pole:
                    ik.pole_target = obj
                else:
                    ik.target = obj
    faces = np.load(root/f'faces-{index}.npy',allow_pickle=False)
    colors = np.load(root/f'cores-{index}.npy',allow_pickle=False)
    mesh = bpy.data.meshes.new(label+' | costume')
    mesh.from_pydata(vertices.tolist(),[],faces.tolist())
    mesh.update()
    surface = bpy.data.objects.new(label+' | performance',mesh)
    collection.objects.link(surface)
    palette,ids = np.unique(colors,return_inverse=True)
    for rgb in palette:
        mesh.materials.append(_material(bpy,int(rgb)))
    mesh.polygons.foreach_set('material_index',ids.astype(np.int32).ravel())
    mesh.polygons.foreach_set('use_smooth',np.ones(len(faces),dtype=bool))
    weights = _weights(vertices,bones)
    for i,name in enumerate(bones):
        group = surface.vertex_groups.new(name=name)
        subset = np.flatnonzero(weights==i)
        if len(subset):
            group.add(subset.tolist(),1.,'REPLACE')
    deform = surface.modifiers.new('Pose corrections','ARMATURE')
    deform.object = rig
    deform.use_deform_preserve_volume = False
    deform.use_vertex_groups = True
    surface.parent = rig
    surface.shape_key_add(name='Basis',from_mix=False)
    surface.data.shape_keys.use_relative = True
    return rig,surface,weights,targets,{},{}


def _pose(actor,bones,verts,frame):
    from mathutils import Matrix,Vector
    rig,obj,weights,targets,history,quats = actor
    inverses,world = [],{}
    for name,(parent,a,b) in bones.items():
        pb = rig.pose.bones[name]
        bone = pb.bone
        rest = bone.matrix_local
        axis = Vector(b-a)
        last = history.get(name,rest.to_quaternion())
        # Parallel transport avoids discontinuous rolls near a vertical arm or leg.
        d = last@Vector((0.,1.,0.))
        q = d.rotation_difference(axis.normalized())@last
        q.normalize()
        history[name] = q
        target = Matrix.LocRotScale(Vector(a),q,Vector((1.,axis.length/bone.length,1.)))
        kwargs = {}
        if parent:
            kwargs.update(parent_matrix=world[parent],parent_matrix_local=rig.data.bones[parent].matrix_local)
        pb.rotation_mode = 'QUATERNION'
        pb.matrix_basis = bone.convert_local_to_pose(target,rest,invert=True,**kwargs)
        if name in quats and pb.rotation_quaternion.dot(quats[name])<0:
            pb.rotation_quaternion.negate()
        quats[name] = pb.rotation_quaternion.copy()
        for prop in ('location','rotation_quaternion','scale'):
            pb.keyframe_insert(data_path=prop,frame=frame,group=name)
        world[name] = bone.convert_local_to_pose(pb.matrix_basis,rest,**kwargs)
        inverses.append(np.asarray(rest@world[name].inverted_safe(),dtype=np.float32))
    for (name,parent,pole),target in targets.items():
        a = bones[parent][1]
        _,b,c = bones[name]
        target.location = (b+.36*_unit(b-(a+c)*.5,[0,-1,0]) if pole else c).tolist()
        target.keyframe_insert(data_path='location',frame=frame)
    if frame>1:
        key = obj.shape_key_add(name='Motion %04d'%frame,from_mix=False)
        coords = _correct(verts,weights,inverses)
        key.data.foreach_set('co',np.ascontiguousarray(coords,dtype=np.float32).ravel())
        for t,k in ((frame-1,0.),(frame,1.),(frame+1,0.)):
            key.value = k
            key.keyframe_insert(data_path='value',frame=t)


def _studio(bpy,scene,doc):
    from mathutils import Vector
    lo,hi = np.asarray(doc['minimo']),np.asarray(doc['maximo'])
    center = Vector((lo+hi)*.5)
    size = hi-lo
    distance = 1.9*max(size[0],size[2]*16/9,1.)+.6*size[1]
    camera = bpy.data.objects.new('Camera | master',bpy.data.cameras.new('Master'))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.lens = 50
    camera.data.clip_end = max(100.,distance*3)
    camera.location = center+Vector((0,-distance,.055*distance))
    camera.rotation_euler = (center-camera.location).to_track_quat('-Z','Y').to_euler()
    for name,offset,color,power in [('Key',(-3,-4,4),(1.,.85,.72),650),
                                    ('Fill',(4,-2,2),(.57,.76,1.),440),
                                    ('Edge',(1,3,3),(.83,.89,1.),900)]:
        lamp = bpy.data.lights.new(name,'AREA')
        lamp.energy,lamp.size,lamp.color = power,4.,color
        ob = bpy.data.objects.new(name,lamp)
        scene.collection.objects.link(ob)
        ob.location = center+Vector(offset)
        ob.rotation_euler = (center-ob.location).to_track_quat('-Z','Y').to_euler()
    bpy.ops.mesh.primitive_plane_add(size=max(16.,distance*3),location=(center.x,center.y,-.005))
    floor = bpy.context.object
    floor.name = 'Floor | Y = 0 in Crossing'
    floor.data.materials.append(_material(bpy,0x2B3447))
    floor.select_set(False)


def _tomada(bpy,scene,doc):
    from mathutils import Matrix
    scene.render.engine='CYCLES' if doc.get('motor_blender')=='cycles' else 'BLENDER_EEVEE_NEXT'
    cam=scene.camera
    cam.rotation_mode='QUATERNION'
    prev=None
    rot=Matrix(((1,0,0),(0,0,-1),(0,1,0)))
    for n,frame in enumerate(doc.get('camera_frames',()),1):
        x,y,z=frame['eye']
        cam.location=(x,-z,y)
        basis=Matrix(frame['basis']).transposed()
        q=(rot@basis@Matrix.Diagonal((1,-1,-1))).to_quaternion()
        if prev is not None:q.make_compatible(prev)
        prev=q.copy()
        cam.rotation_quaternion=q
        cam.data.lens=frame['lente']
        cam.keyframe_insert(data_path='location',frame=n)
        cam.keyframe_insert(data_path='rotation_quaternion',frame=n)
        cam.data.keyframe_insert(data_path='lens',frame=n)
    if doc.get('ambiente')!='floresta':return
    rng=np.random.default_rng(doc.get('semente',42))
    floor=bpy.data.objects['Floor | Y = 0 in Crossing']
    floor.data.materials[0]=_material(bpy,0x324835)
    def rigid(ob,passive=False):
        bpy.ops.object.select_all(action='DESELECT')
        ob.select_set(True)
        bpy.context.view_layer.objects.active=ob
        bpy.ops.rigidbody.object_add()
        rb=ob.rigid_body
        rb.type='PASSIVE' if passive else 'ACTIVE'
        rb.collision_shape='BOX' if passive else 'CONVEX_HULL'
        rb.restitution=.24
        rb.friction=.72
        return rb
    rigid(floor,True)
    scene.rigidbody_world.point_cache.frame_end=scene.frame_end
    scene.rigidbody_world.substeps_per_frame=8
    # Each point cloud holds a different species. Only the meshes of the prototypes
    # and the per-tree points are stored in the scene.
    for species,col in enumerate((0x126455,0x3B7952,0x86A640)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=9,radius=.24,depth=6,location=(0,0,3))
        trunk=bpy.context.object
        trunk.data.materials.append(_material(bpy,0x4C362B))
        bpy.ops.object.transform_apply(location=True,rotation=False,scale=False)
        parts=[trunk]
        for j in range(5):
            angle=2.4*j
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=1.0,
                 location=(.95*math.cos(angle),.95*math.sin(angle),4.5+j*.6))
            obj=bpy.context.object
            obj.scale=(1.75,1.55,1.35)
            obj.data.materials.append(_material(bpy,col if j<3 else 0x68A052))
            parts.append(obj)
        bpy.ops.object.select_all(action='DESELECT')
        for ob in parts:ob.select_set(True)
        bpy.context.view_layer.objects.active=trunk
        bpy.ops.object.join()
        trunk.name='Tree prototype %d'%species
        trunk.hide_render=True
        trunk.hide_set(True)
        coords=[]
        for i in range(44):
            a=rng.uniform(0,math.tau)
            distance=rng.uniform(6.3,27)
            coords.append((distance*math.cos(a),distance*math.sin(a),0))
        mesh=bpy.data.meshes.new('Planting points')
        mesh.from_pydata(coords,[],[])
        grove=bpy.data.objects.new('Grove %d'%species,mesh)
        scene.collection.objects.link(grove)
        mod=grove.modifiers.new('Gusts','NODES')
        tree=bpy.data.node_groups.new('Canopy %d'%species,'GeometryNodeTree')
        mod.node_group=tree
        for direction in ('INPUT','OUTPUT'):
            tree.interface.new_socket(name='Geometry',in_out=direction,socket_type='NodeSocketGeometry')
        src=tree.nodes.new('NodeGroupInput')
        src.location=(-480,200)
        inst=tree.nodes.new('GeometryNodeInstanceOnPoints')
        template=tree.nodes.new('GeometryNodeObjectInfo')
        template.location=(-480,-120)
        template.inputs['Object'].default_value=trunk
        dest=tree.nodes.new('NodeGroupOutput')
        dest.location=(280,0)
        tree.links.new(src.outputs['Geometry'],inst.inputs['Points'])
        tree.links.new(template.outputs['Geometry'],inst.inputs['Instance'])
        tree.links.new(inst.outputs['Instances'],dest.inputs['Geometry'])
        scale=1.-.085*species
        inst.inputs['Scale'].default_value=(scale,scale,scale)
        sway=inst.inputs['Rotation']
        for n in range(1,scene.frame_end+10,8):
            t=n/doc['fps']
            sway.default_value=(0,.005*doc.get('vento',1)*(math.sin(2.5*t+species)+.42*math.sin(6*t)),species)
            sway.keyframe_insert(data_path='default_value',frame=n)
    bpy.ops.object.light_add(type='SUN',rotation=(.48,-.6,.3))
    bpy.context.object.data.energy=2.4
    bpy.context.object.data.angle=.08
    # Animate launch and let Bullet resolve the remaining flight and floor contacts.
    for beat in doc.get('impactos',[]):
        t=round(beat['segundo']*doc['fps'])+1
        if t>=scene.frame_end-1:continue
        x,y,z=beat['ponto']
        for i in range(3):
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=float(rng.uniform(.045,.095)),
                                                   location=(x,-z,max(y,.13)))
            ob=bpy.context.object
            ob.name='Impact debris'
            ob.data.materials.append(_material(bpy,0xA78560))
            body=rigid(ob)
            body.mass=.045
            body.kinematic=True
            body.keyframe_insert(data_path='kinematic',frame=t+1)
            ob.hide_render=True
            ob.keyframe_insert(data_path='hide_render',frame=t-1)
            ob.hide_render=False
            ob.keyframe_insert(data_path='hide_render',frame=t)
            ob.keyframe_insert(data_path='location',frame=t)
            a=math.tau*i/3
            v=(1.8+beat.get('intensidade',1))/doc['fps']
            ob.location=(x+math.cos(a)*v,-z+math.sin(a)*v,max(y,.13)+v*.9)
            ob.keyframe_insert(data_path='location',frame=t+1)
            body.kinematic=False
            body.keyframe_insert(data_path='kinematic',frame=t+2)
    bpy.ops.object.select_all(action='DESELECT')


def criar(raiz):
    import bpy
    from contextlib import ExitStack
    doc = json.loads((raiz/'rig.json').read_text(encoding='utf-8'))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cena = bpy.context.scene
    cena.world = bpy.data.worlds.new('Studio')
    cena.world.color = (.027,.041,.059)
    cena.unit_settings.system = 'METRIC'
    cena.render.fps = round(doc['fps'])
    cena.render.fps_base = cena.render.fps/doc['fps']
    cena.frame_start,cena.frame_end = 1,doc['quadros']
    cena.render.resolution_x,cena.render.resolution_y = 1920,1080
    cena.render.resolution_percentage = 100
    cena.render.filepath = '//frames/'
    bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
    bpy.context.preferences.edit.use_global_undo = False
    bpy.context.preferences.filepaths.save_version = 0
    for i,e in enumerate(doc['eventos']):
        cena.timeline_markers.new('Beat %d | actor %d'%(i+1,e['ator']+1),
                                  frame=1+round(e['segundo']*doc['fps']))
    _studio(bpy,cena,doc)
    _tomada(bpy,cena,doc)
    atores = []
    with ExitStack() as stack:
        arquivos = [stack.enter_context((raiz/f'malha-{i}.bin').open('rb')) for i in range(doc['atores'])]
        poses = stack.enter_context((raiz/'poses.jsonl').open(encoding='utf-8'))
        for frame in range(1,doc['quadros']+1):
            grupo = json.loads(poses.readline())
            for i,sample in enumerate(grupo):
                bones = _bones(sample)
                n = doc['objetos'][i]['vertices']
                v = np.fromfile(arquivos[i],dtype='<f4',count=3*n).reshape(n,3)
                if frame==1:
                    colecao = bpy.data.collections.new('Actor %d'%(i+1))
                    cena.collection.children.link(colecao)
                    atores.append(_actor(bpy,colecao,i,bones,v,raiz))
                _pose(atores[i],bones,v,frame)
    # Check the evaluated armature and shape keys against independent mesh samples.
    maior = 0.
    for frame in sorted({1,1+doc['quadros']//2,doc['quadros']}):
        cena.frame_set(frame)
        deps = bpy.context.evaluated_depsgraph_get()
        for i,(_,obj,*_) in enumerate(atores):
            n = doc['objetos'][i]['vertices']
            valores = np.empty(n*3,np.float32)
            obj.evaluated_get(deps).data.vertices.foreach_get('co',valores)
            with (raiz/f'malha-{i}.bin').open('rb') as fp:
                fp.seek((frame-1)*n*12)
                original = np.fromfile(fp,dtype='<f4',count=3*n)
            erro = float(np.linalg.norm((valores-original).reshape(-1,3),axis=1).max())
            if not math.isfinite(erro) or erro>.005:
                raise ValueError(f'Verificação do rig falhou no quadro {frame} do ator {i}: {erro:.6f} m.')
            maior = max(maior,erro)
    cena['Crossing | max sampled error (m)'] = maior
    cena.frame_set(1)
    bpy.context.view_layer.objects.active = atores[0][0]
    atores[0][0].select_set(True)
    bpy.ops.wm.save_as_mainfile(filepath=str(raiz/'rig.blend'),compress=False,check_existing=False)


if __name__=='__main__':
    criar(Path(sys.argv[sys.argv.index('--')+1]).resolve())
