import bpy

class UseModelItem(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty(name="Name")
    checked: bpy.props.BoolProperty(name="Use")

classes = (
    UseModelItem,
)