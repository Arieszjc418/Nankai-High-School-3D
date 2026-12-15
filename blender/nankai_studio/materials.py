import bpy


def linear(s):
    return s/12.92 if s<=.04045 else ((s+.055)/1.055)**2.4


def create_material(spec,textures):
    m=bpy.data.materials.new(spec['id'])
    m.use_nodes=True
    nodes=m.node_tree.nodes
    link=m.node_tree.links.new
    bs=next(n for n in nodes if n.type=='BSDF_PRINCIPLED')
    color=tuple(linear(v) for v in spec['base_color'])+(spec['alpha'],)
    m.diffuse_color=color
    m.metallic=spec['metallic'];m.roughness=spec['roughness']
    for name,value in [('Base Color',color),('Metallic',m.metallic),('Roughness',m.roughness),('Alpha',spec['alpha']),('Emission Strength',0.)]:
        bs.inputs[name].default_value=value
    def tex(key,y):
        node=nodes.new('ShaderNodeTexImage'); node.location=(-850,y)
        node.image=bpy.data.images.load(str(textures[spec[key]]),check_existing=False)
        node.image.colorspace_settings.name='sRGB' if key=='albedo' else 'Non-Color'
        node.image.pack();node.image.filepath='//'+node.image.name
        return node
    if spec.get('albedo'):
        t=tex('albedo',430);link(t.outputs['Color'],bs.inputs['Base Color'])
        if t.image.channels==4 and spec.get('use_alpha',False):link(t.outputs['Alpha'],bs.inputs['Alpha'])
    if spec.get('normal'):
        node=nodes.new('ShaderNodeNormalMap');node.location=(-420,-410)
        link(tex('normal',-410).outputs['Color'],node.inputs['Color']);link(node.outputs['Normal'],bs.inputs['Normal'])
    if spec.get('orm'):
        split=nodes.new('ShaderNodeSeparateColor');split.location=(-540,30)
        link(tex('orm',30).outputs['Color'],split.inputs['Color'])
        link(split.outputs['Green'],bs.inputs['Roughness']);link(split.outputs['Blue'],bs.inputs['Metallic'])
        group=bpy.data.node_groups.get('glTF Material Output')
        if not group:
            group=bpy.data.node_groups.new('glTF Material Output','ShaderNodeTree')
            group.interface.new_socket(name='Occlusion',in_out='INPUT',socket_type='NodeSocketFloat')
            group.nodes.new('NodeGroupInput');group.nodes.new('NodeGroupOutput')
        ao=nodes.new('ShaderNodeGroup');ao.node_tree=group;ao.location=(-180,-560)
        link(split.outputs['Red'],ao.inputs['Occlusion'])
    return m
