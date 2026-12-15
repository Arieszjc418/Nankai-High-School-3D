"""Nankai Studio extension. Background builders also import this package."""


def register():
    import bpy
    from . import operators, ui

    if hasattr(bpy.types.Scene, 'nankai_studio'):
        raise RuntimeError('Scene.nankai_studio is already registered')
    registered = []
    try:
        for cls in (*operators.classes, *ui.classes):
            bpy.utils.register_class(cls)
            registered.append(cls)
        bpy.types.Scene.nankai_studio = bpy.props.PointerProperty(type=operators.NKSTUDIO_PG_settings)
    except Exception:
        for cls in reversed(registered):
            bpy.utils.unregister_class(cls)
        raise


def unregister():
    import bpy
    from . import addon, operators, ui

    del bpy.types.Scene.nankai_studio
    for cls in reversed((*operators.classes, *ui.classes)):
        bpy.utils.unregister_class(cls)
    addon.project = None
