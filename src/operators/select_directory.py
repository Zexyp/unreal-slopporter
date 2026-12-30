import bpy
from bpy.types import Operator
from bpy.props import StringProperty, BoolProperty, IntProperty, FloatProperty

class USLOP_OT_select_directory(Operator):
    """Select a directory containing UAsset files"""
    bl_idname = "uslop.select_uasset_directory"
    bl_label = "Select UAsset Directory"
    bl_options = {'REGISTER'}

    directory: StringProperty(
        name="Directory",
        subtype='DIR_PATH',
    )

    filter_folder: BoolProperty(
        default=True,
        options={'HIDDEN'},
    )

    verify_log: BoolProperty(
        name="Verification Log",
        description=(
            "Create a text datablock with data of all found assets "
            "(for easy debugging in the Text Editor area).\n"
            "Warning: Logs can be large and will take a while to generate after loading assets"
        ),
        default=False,
    )

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "verify_log")

    def execute(self, context):
        # Launch the actual import dialog operator with the chosen path
        bpy.ops.import_scene.uasset('INVOKE_DEFAULT', directory=self.directory, verify_log=self.verify_log)
        return {'FINISHED'}
