import json
from unicodedata import east_asian_width

import bpy


def _text(layout, context, text):
    width = max(14, int(context.region.width / (7 * context.preferences.system.ui_scale)))
    col = layout.column(align=True)
    for paragraph in text.splitlines():
        line, size = '', 0
        for char in paragraph:
            advance = 2 if east_asian_width(char) in ('W', 'F') else 1
            if size + advance > width:
                col.label(text=line)
                line, size = '', 0
            line += char
            size += advance
        col.label(text=line)


class NKSTUDIO_UL_assets(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        layout.label(text=item.title)
        layout.label(text=item.status, icon='GREASEPENCIL' if item.pending else 'NONE')


class NKSTUDIO_PT_main(bpy.types.Panel):
    bl_idname = 'NKSTUDIO_PT_main'
    bl_label = '南开中学 · 证据工作台'
    bl_category = '南开'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'

    def draw(self, context):
        s = context.scene.nankai_studio
        layout = self.layout
        layout.operator('nankai_studio.load_project')
        if s.error:
            error = layout.box()
            error.alert = True
            _text(error, context, s.error)
        if not s.root:
            layout.label(text='仅打开可信工程，将运行项目 CLI')
            return
        box = layout.box()
        box.label(text='资产与证据')
        _text(box, context, s.root)
        box.template_list('NKSTUDIO_UL_assets', '', s, 'assets', s, 'asset_index', rows=5)
        box.operator('nankai_studio.select_asset')
        item = s.assets.get(s.selected)
        if not item:
            return
        box.label(text='当前：' + item.title + ' · ' + item.status)
        if item.missing:
            _text(box, context, '待补证：' + item.missing)

        box = layout.box()
        box.label(text='参考图与控制点')
        if item.images:
            box.template_list('UI_UL_list', 'nk_refs', item, 'images', item, 'image_index', rows=2)
            image = item.images[item.image_index]
            _text(box, context, image.note)
            box.operator('nankai_studio.show_reference')
            controls = json.loads(image.controls)
            if controls:
                for pt in controls:
                    box.label(text=f"{pt.get('set', pt.get('split'))} · {pt.get('node', pt.get('id'))} · "
                                   f"{pt.get('px', pt.get('pixel'))} px")
            else:
                box.label(text='此图无控制点记录')
        else:
            box.label(text='无已登记的本地图像')

        box = layout.box()
        box.label(text='参数与原生资产')
        if item.digest:
            native = item.authoring == 'authored'
            box.label(text='原生源文件' if native else ('参数草稿待保存' if item.pending else '参数型资产'))
            _text(box, context, '编辑基准 ' + item.digest)
            box.operator('nankai_studio.rebuild_asset')
            if item.parts:
                box.template_list('UI_UL_list', 'nk_parts', item, 'parts', item, 'part_index', rows=3)
                part = item.parts[item.part_index]
                _text(box, context, part.note)
                if not native:
                    box.prop(part, 'text', text='JSON')
                    box.operator('nankai_studio.apply_parameters')
            if not native:
                box.operator('nankai_studio.promote_authored')
            box.operator('nankai_studio.save_asset')
            _text(box, context, '保存和转原生会写入磁盘，场景撤销不能恢复源文件。')
        else:
            box.label(text='没有通过准入的可见构件')

        box = layout.box()
        box.label(text='验收与发布')
        box.operator('nankai_studio.run_review')
        if item.artifact:
            _text(box, context, item.artifact)
        if item.review:
            _text(box, context, item.review)
        _text(box, context, '全校发布须在工程根目录执行：uv run --locked campus release')


classes = (NKSTUDIO_UL_assets, NKSTUDIO_PT_main)
