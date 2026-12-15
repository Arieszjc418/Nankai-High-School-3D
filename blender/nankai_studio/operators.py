import hashlib
import json
from pathlib import Path

import bpy
from bpy.props import BoolProperty, CollectionProperty, IntProperty, StringProperty

from . import addon


class NKSTUDIO_PG_entry(bpy.types.PropertyGroup):
    text: StringProperty(name='构件 JSON')
    note: StringProperty()
    controls: StringProperty()


class NKSTUDIO_PG_asset(bpy.types.PropertyGroup):
    title: StringProperty()
    campus: StringProperty()
    status: StringProperty()
    missing: StringProperty()
    digest: StringProperty()
    baseline: StringProperty()
    authoring: StringProperty()
    pending: BoolProperty()
    applied: StringProperty()
    parts: CollectionProperty(type=NKSTUDIO_PG_entry)
    part_index: IntProperty(min=0)
    images: CollectionProperty(type=NKSTUDIO_PG_entry)
    image_index: IntProperty(min=0)
    artifact: StringProperty()
    review: StringProperty()


class NKSTUDIO_PG_settings(bpy.types.PropertyGroup):
    root: StringProperty()
    assets: CollectionProperty(type=NKSTUDIO_PG_asset)
    asset_index: IntProperty(min=0)
    selected: StringProperty()
    error: StringProperty()


def _summary(item, row):
    item.name, item.title, item.campus = row['id'], row['name'], row['campus']
    item.status = {'blocked': '阻塞', 'partial': '部分', 'complete': '已覆盖'}[row['status']]
    item.missing = '、'.join([*row['missing'], *row['conflicts']])


def _focus(context, group):
    if not group:
        return
    for ob in context.selected_objects:
        ob.select_set(False)
    for ob in addon.builder.visuals(group):
        if ob.visible_get() and not ob.hide_select:
            ob.select_set(True)
            context.view_layer.objects.active = ob


def _draft(item):
    signature = hashlib.sha256()
    components = []
    for part in item.parts:
        signature.update(part.text.encode())
        components.append(json.loads(part.text))
    return {'components': components}, signature.hexdigest()


class _Operation:
    @classmethod
    def poll(cls, context):
        return context.scene is not None and context.mode == 'OBJECT'

    def execute(self, context):
        settings = context.scene.nankai_studio
        try:
            if not isinstance(self, NKSTUDIO_OT_load_project) and (not addon.project or str(addon.project) != settings.root):
                raise ValueError('请先加载可信工程目录')
            item = settings.assets.get(settings.selected)
            self.perform(context, settings, item)
        except (ValueError, OSError, RuntimeError, KeyError, TypeError) as exc:
            settings.error = str(exc) or type(exc).__name__
            # Keep the full diagnostics in the panel. Blender truncates long
            # operator reports mid-line, swallowing the next background record.
            lines = settings.error.splitlines()
            cause = next((line for line in reversed(lines) if line.startswith('ValueError: ')), lines[0])
            self.report({'WARNING'}, cause[:220])
            return {'CANCELLED'}
        settings.error = ''
        return {'FINISHED'}


class NKSTUDIO_OT_load_project(_Operation, bpy.types.Operator):
    """仅选择可信的项目根目录；将执行该项目的 .venv 和 campus CLI"""
    bl_idname = 'nankai_studio.load_project'
    bl_label = '加载可信工程'
    directory: StringProperty(subtype='DIR_PATH', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def perform(self, context, s, _):
        if not self.directory:
            raise ValueError('请选择工程根目录')
        root = Path(bpy.path.abspath(self.directory)).resolve()
        pending = any(a.pending for a in s.assets)
        if pending and str(root) != s.root:
            raise ValueError('请先保存或撤销已应用的参数草稿')
        rows = addon.host(root, 'editor', 'list')['artifacts']['assets']
        addon.project = root
        if pending:
            # Re-authorize the same directory after opening a saved scene with
            # a draft. Do not rebase its optimistic lock over newer disk edits.
            return
        s.root = str(root)
        s.assets.clear()
        s.selected = ''
        s.asset_index = 0
        for row in rows:
            _summary(s.assets.add(), row)


class NKSTUDIO_OT_select_asset(_Operation, bpy.types.Operator):
    bl_idname = 'nankai_studio.select_asset'
    bl_label = '选择资产'
    asset_id: StringProperty(options={'SKIP_SAVE'})

    def perform(self, context, s, _):
        item = s.assets.get(self.asset_id) if self.asset_id else s.assets[s.asset_index]
        if not item:
            raise ValueError('未登记的资产')
        group = addon.collection(context.scene, item.name)
        if not item.authoring:
            result = addon.host(addon.project, 'editor', 'open', '--asset', item.name)
            data = result['artifacts']
            _summary(item, data['coverage'])
            item.digest = result['input_digest']
            item.authoring = data['spec']['authoring']
            claims = {c['id']: c for c in data['claims']}
            for part in data['spec']['components']:
                row = item.parts.add()
                row.name = part['id']
                row.text = addon.encode(part)
                row.note = '\n'.join(f"{cid}：{claims[cid]['locator']} · {', '.join(claims[cid]['sources'])}"
                                     for cid in part['claim_ids'])
            for image in data['references']:
                row = item.images.add()
                row.name = image['id']
                row.note = image['title'] + ' · ' + image['rights']
                row.controls = addon.encode(image.pop('controls'))
                row.text = addon.encode(image)
        s.selected = item.name
        s.asset_index = s.assets.find(item.name)
        _focus(context, group)


class _AssetOperation(_Operation):
    @classmethod
    def poll(cls, context):
        return super().poll(context) and bool(context.scene.nankai_studio.selected)


class NKSTUDIO_OT_show_reference(_AssetOperation, bpy.types.Operator):
    """在图像编辑器中阅读本地证据；不打包或写入模型"""
    bl_idname = 'nankai_studio.show_reference'
    bl_label = '查看参考原图'

    def perform(self, context, s, item):
        if not item.images:
            raise ValueError('当前资产没有已登记图像')
        source = json.loads(item.images[item.image_index].text)
        root = addon.inside(addon.project, 'studio/references/raw')
        path = addon.inside(root, addon.project / source['path'])
        if addon.file_digest(path) != source['sha256']:
            raise ValueError('STALE_INPUT: ' + source['id'])
        image = bpy.data.images.load(str(path), check_existing=True)
        area = next((a for a in context.screen.areas if a.type == 'IMAGE_EDITOR'), context.area) if context.screen else None
        if area:
            area.type = 'IMAGE_EDITOR'
            area.spaces.active.image = image
        item.artifact = source['path']


class NKSTUDIO_OT_apply_parameters(_AssetOperation, bpy.types.Operator):
    """应用有对应声明的 JSON 组件，仅改变本场景预览，可撤销"""
    bl_idname = 'nankai_studio.apply_parameters'
    bl_label = '应用参数草稿'
    bl_options = {'REGISTER', 'UNDO'}

    def perform(self, context, s, item):
        old = addon.clean_target(context.scene, item)
        body, signature = _draft(item)
        result = addon.host(addon.project, 'editor', 'validate', '--asset', item.name,
                            '--expected-digest', item.digest, body=body)
        group = addon.replace(context, item, old, payload=result['artifacts'])
        item.pending = True
        item.applied = signature
        item.artifact = '场景草稿，未写入磁盘'
        item.review = ''
        _focus(context, group)


class NKSTUDIO_OT_rebuild_asset(_AssetOperation, bpy.types.Operator):
    """从磁盘快照隔离构建，成功后只替换当前资产"""
    bl_idname = 'nankai_studio.rebuild_asset'
    bl_label = '重建已保存资产'
    bl_options = {'REGISTER', 'UNDO'}

    def perform(self, context, s, item):
        if item.pending:
            raise ValueError('请先保存或撤销已应用的参数草稿')
        old = addon.clean_target(context.scene, item)
        result = addon.host(addon.project, 'build', '--asset', item.name, '--expected-digest', item.digest)
        path = result['artifacts']['blend']
        group = addon.replace(context, item, old, blend=addon.inside(addon.project, path))
        item.artifact = path
        _focus(context, group)


class _Write(_AssetOperation):
    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event, message='写入源文件，无法通过场景撤销恢复')

    def perform(self, context, s, item):
        promote = isinstance(self, NKSTUDIO_OT_promote_authored)
        if promote and item.pending:
            raise ValueError('请先保存参数草稿')
        if promote or item.authoring == 'authored':
            group = addon.collection(context.scene, item.name)
            if not group or group.name != item.name or group.library:
                raise ValueError('请先重建可编辑的资产集合')
            baseline = addon.fingerprint(group)
            result = addon.write_native(group, item, 'promote' if promote else 'save')
            item.baseline = baseline
        else:
            if not addon.clean_target(context.scene, item) or not item.pending:
                raise ValueError('请先应用参数草稿')
            body, signature = _draft(item)
            if signature != item.applied:
                raise ValueError('参数输入已变化，请重新应用草稿')
            result = addon.host(addon.project, 'editor', 'save', '--asset', item.name,
                                '--expected-digest', item.digest, body=body)
        item.authoring = result['artifacts']['authoring']
        item.artifact = result['artifacts']['file']
        item.digest = result['input_digest']
        item.pending = False
        item.applied = ''
        item.review = ''


class NKSTUDIO_OT_promote_authored(_Write, bpy.types.Operator):
    bl_idname = 'nankai_studio.promote_authored'
    bl_label = '转为原生资产'


class NKSTUDIO_OT_save_asset(_Write, bpy.types.Operator):
    bl_idname = 'nankai_studio.save_asset'
    bl_label = '保存资产源文件'


class NKSTUDIO_OT_run_review(_AssetOperation, bpy.types.Operator):
    """仅检查磁盘快照，未保存的修改不参与检查"""
    bl_idname = 'nankai_studio.run_review'
    bl_label = '验收磁盘快照'

    def perform(self, context, s, item):
        item.review = ''
        result = addon.host(addon.project, 'review', '--asset', item.name)
        item.artifact = result['artifacts']['folder']
        item.review = '已通过 · 仅磁盘快照（不含未保存改动）\n' + result['input_digest']
        if result['warnings']:
            item.review += '\n' + '\n'.join(map(str, result['warnings']))


classes = (NKSTUDIO_PG_entry, NKSTUDIO_PG_asset, NKSTUDIO_PG_settings,
           NKSTUDIO_OT_load_project, NKSTUDIO_OT_select_asset, NKSTUDIO_OT_show_reference,
           NKSTUDIO_OT_apply_parameters, NKSTUDIO_OT_rebuild_asset, NKSTUDIO_OT_promote_authored,
           NKSTUDIO_OT_save_asset, NKSTUDIO_OT_run_review)
