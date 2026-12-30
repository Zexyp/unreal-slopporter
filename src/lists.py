import bpy

class USLOP_UL_models(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname):
        layout.prop(item, "checked", text="")
        layout.prop(item, "name", text="", emboss=False)

classes = (
    USLOP_UL_models,
)