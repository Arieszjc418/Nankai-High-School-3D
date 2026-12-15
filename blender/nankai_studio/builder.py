"""Blender-only assembly. Importing this module never touches a scene."""
import hashlib
import json
from pathlib import Path
import bpy
from mathutils import Vector
from .components import geometry
from .materials import create_material


def sub(parent, key):
    existing = parent.children.get(key)
    if existing is not None:
        return existing
    group = bpy.data.collections.new(key)
    parent.children.link(group)
    return group


def campus_parent(area):
    return sub(sub(bpy.context.scene.collection, 'Campus'), area)


def empty_scene():
    if not bpy.app.background:
        raise RuntimeError('refusing to reset live scene')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.
    bpy.context.preferences.filepaths.save_version = 0
    return scene


def uv_project(mesh, sizes):
    uv=mesh.uv_layers.new(name='UVMap')
    for polygon in mesh.polygons:
        n=polygon.normal
        u=Vector((1.,0.,0.)) if abs(n.z)>.9999 else Vector((-n.y,n.x,0.)).normalized()
        v=n.cross(u)
        for k in polygon.loop_indices:
            point=mesh.vertices[mesh.loops[k].vertex_index].co
            uv.data[k].uv=(point.dot(u)/sizes[0],point.dot(v)/sizes[1])


def append_collection(path, asset_id, parent):
    with bpy.data.libraries.load(str(path), link=False) as (src, target):
        if asset_id not in src.collections:
            raise ValueError('missing asset collection: '+asset_id)
        target.collections=[asset_id]
    collection=target.collections[0]
    parent.children.link(collection)
    return collection


def build_asset(spec, materials, parent=None, *, textures=None, authored=None):
    aid=spec['id']
    parent=parent if parent is not None else campus_parent(spec['campus'])
    if spec['authoring']=='authored':
        return append_collection(authored,aid,parent)
    collection=bpy.data.collections.new(aid)
    parent.children.link(collection)
    collection['asset_id']=aid
    groups={name:sub(collection,aid+'/'+name) for name in ('Source','Visual','Collision','Reference')}
    for name,g in groups.items():
        g['category']=name
        if name!='Visual':g.hide_render=g.hide_viewport=True
    material_cache,mesh_cache={},{}
    for c in spec['components']:
        name=aid+'/'+c['id'];role=c['role'];mid=c['material_id']
        category={'visual':'Visual','reference':'Reference'}.get(role,'Collision')
        key=(c['shape'],mid,json.dumps(c['geometry'],separators=(',',':'),sort_keys=True))
        me=mesh_cache.get(key)
        if me is None:
            vertices, faces=geometry(c['shape'],c['geometry'])
            if not faces:raise ValueError(name+' has no faces')
            me=bpy.data.meshes.new(name)
            me.from_pydata(vertices,[],faces);me.update()
            if me.validate():raise ValueError(name+' invalid topology')
            if role=='visual':
                if mid not in material_cache:
                    material_cache[mid]=create_material(materials[mid],textures or {})
                if materials[mid].get('normal') and any(len(f)>4 for f in faces):
                    # Preserve Blender's actual cap tessellation for MikkTSpace.
                    tessellation=[tuple(t.vertices) for t in me.loop_triangles]
                    me.clear_geometry()
                    me.from_pydata(vertices,[],tessellation)
                    me.update()
                if c['geometry'].get('smooth'):
                    # Preserve the casting's planar creases; do not soften the architecture.
                    me.polygons.foreach_set('use_smooth', bytearray([1])*len(me.polygons))
                    me.set_sharp_from_angle(angle=.8)
                me.materials.append(material_cache[mid])
                if c['geometry'].get('uv_quads'):
                    # A spray of leaves uses a full cutout per card, independent of yaw and size.
                    uv = me.uv_layers.new(name='UVMap')
                    corners = ((0.,0.), (1.,0.), (1.,1.), (0.,1.))
                    for poly in me.polygons:
                        for loop, coords in zip(poly.loop_indices, corners, strict=True):
                            uv.data[loop].uv = coords
                else:
                    uv_project(me,materials[mid]['uv_m'])
            mesh_cache[key]=me
        obj=bpy.data.objects.new(name,me)
        groups[category].objects.link(obj)
        obj.location=c['position'];obj.rotation_euler=c['rotation']
        for k,v in {'asset_id':aid,'component_id':c['id'],'role':role,'claim_ids':list(c['claim_ids'])}.items():
            obj[k]=v
        if category!='Visual':obj.hide_render=True
    bpy.context.view_layer.update()
    return collection


def visuals(collection):
    return [obj for obj in collection.all_objects if obj.type=='MESH' and obj.get('role')=='visual']


def bounds(objects):
    points=[o.matrix_world @ Vector(p) for o in objects for p in o.bound_box]
    return [[float(op(p[i] for p in points)) for i in range(3)] for op in (min,max)]


def surfaces(collection):
    # Hidden subcollections are excluded from evaluation. Reveal only while sampling.
    proxies=[child for child in collection.children if child.get('category')=='Collision']
    hidden=[(g,g.hide_viewport) for g in proxies]
    result=[]
    try:
        for g in proxies:g.hide_viewport=False
        bpy.context.view_layer.update()
        graph=bpy.context.evaluated_depsgraph_get()
        for obj in collection.all_objects:
            if obj.get('role') not in ('walkable','collision'):continue
            ev=obj.evaluated_get(graph);me=ev.to_mesh()
            try:
                coords=[]
                for v in me.vertices:
                    pt=ev.matrix_world @ v.co
                    coords.extend((round(pt.x,6),round(pt.z,6),round(-pt.y,6)))
                result.append({'asset_id':obj['asset_id'],'component_id':obj['component_id'],'role':obj['role'],
                               'positions':coords,'indices':[i for tri in me.loop_triangles for i in tri.vertices]})
            finally:ev.to_mesh_clear()
    finally:
        for g,value in hidden:g.hide_viewport=value
        bpy.context.view_layer.update()
    return result


def write_collection(collection,path):
    bpy.data.libraries.write(str(path),{collection},fake_user=False,compress=True)


def asset_fingerprint(collection):
    h=hashlib.sha256()
    for o in sorted(collection.all_objects,key=lambda x:x.name):
        h.update(str((o.name,tuple(o.matrix_basis.to_scale()),tuple(o.location),tuple(o.rotation_euler))).encode())
        if o.type=='MESH':
            for v in o.data.vertices:h.update(str(tuple(v.co)).encode())
            for p in o.data.polygons:h.update(str((tuple(p.vertices),p.material_index)).encode())
            for mat in o.data.materials:h.update(mat.name.encode())
    return h.hexdigest()
