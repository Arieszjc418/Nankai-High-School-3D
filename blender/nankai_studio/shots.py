import bpy
import math
from mathutils import Matrix,Vector


def setup(scene,width,height,samples=8):
    r=scene.render
    r.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=samples
    scene.cycles.max_bounces=3;scene.cycles.diffuse_bounces=2;scene.cycles.use_denoising=True
    r.resolution_x=width;r.resolution_y=height;r.resolution_percentage=100
    r.image_settings.file_format='PNG';r.image_settings.color_mode='RGB';r.film_transparent=False
    r.use_compositing=False;r.use_sequencer=False
    scene.view_settings.view_transform='Khronos PBR Neutral';scene.view_settings.exposure=0.
    world=bpy.data.worlds.new('Neutral • daylight')
    scene.world=world;world.use_nodes=True
    nodes=world.node_tree.nodes;link=world.node_tree.links.new
    bg=next(n for n in nodes if n.type=='BACKGROUND')
    bg.inputs['Color'].default_value=(.52,.52,.52,1.)
    mix=nodes.new('ShaderNodeMixShader');env=nodes.new('ShaderNodeBackground')
    env.inputs['Color'].default_value=(.86,.85,.81,1.)
    link(nodes.new('ShaderNodeLightPath').outputs['Is Camera Ray'],mix.inputs[0]);link(bg.outputs[0],mix.inputs[1]);link(env.outputs[0],mix.inputs[2]);link(mix.outputs[0],next(n for n in nodes if n.type=='OUTPUT_WORLD').inputs[0])
    sun=bpy.data.lights.new('Neutral • sun','SUN');sun.energy=2.55;sun.angle=.09
    lamp=bpy.data.objects.new('Daylight',sun);scene.collection.objects.link(lamp)
    lamp.rotation_euler=Vector((-.52,.56,-.84)).to_track_quat('-Z','Y').to_euler()
    lamp.location=(50,-75,180);lamp.hide_set(True)


def camera(scene,spec):
    data=bpy.data.cameras.new(spec['id']);cam=bpy.data.objects.new('View/'+spec['id'],data)
    scene.collection.objects.link(cam)
    cam.location=spec['position'];cam.rotation_euler=Matrix(spec['rotation']).to_euler()
    cam['view_id']=spec['id'];data.sensor_fit='HORIZONTAL';data.sensor_width=36
    data.clip_start=.035;data.clip_end=4000
    if spec.get('intrinsics'):
        k=spec['intrinsics'];w=spec['width'];h=spec['height'];ratio=k[0][0]/k[1][1]
        data.lens=36*k[0][0]/w;data.shift_x=(w/2-k[0][2])/w;data.shift_y=(k[1][2]-h/2)*ratio/w
        scene.render.pixel_aspect_x=max(1.,1/ratio);scene.render.pixel_aspect_y=max(1.,ratio)
    else:data.type='ORTHO';data.ortho_scale=spec['ortho_scale']
    return cam


def render(scene,cam,path,width,height):
    scene.camera=cam;r=scene.render
    r.resolution_x=width;r.resolution_y=height;r.filepath=str(path)
    if bpy.ops.render.render(write_still=True)!={'FINISHED'} or not path.is_file():raise RuntimeError('render failed: '+str(path))


def save_scene(scene,path):
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type!='VIEW_3D':continue
            space=area.spaces.active;space.clip_end=4500;space.clip_start=.1
            space.shading.color_type='MATERIAL';space.shading.light='STUDIO';space.shading.show_cavity=True
            space.overlay.show_floor=False;space.overlay.show_axis_x=False;space.overlay.show_axis_y=False;space.overlay.show_extras=False
            if scene.camera:
                space.region_3d.view_perspective='CAMERA';space.camera=scene.camera
                space.region_3d.view_location=Vector(scene.camera.location)-scene.camera.rotation_euler.to_matrix().col[2]*scene.camera.data.ortho_scale
                space.region_3d.view_distance=220
    if bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True,relative_remap=False)!= {'FINISHED'}:raise RuntimeError('save failed')
