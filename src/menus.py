import bpy

from .operators import USLOP_OT_select_directory

def menu_func_import(self, context):
    from .icons import icons
    self.layout.operator(USLOP_OT_select_directory.bl_idname, text="Unreal Asset (.uasset)", icon_value=icons["unreal"].icon_id)

def register():
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)

def unregister():
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)