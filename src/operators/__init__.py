import os
import logging
import glob
import time
import threading
from contextlib import redirect_stdout, nullcontext
import traceback

import bpy
from bpy.types import Operator
from bpy.props import StringProperty, BoolProperty

from ..groups import UseModelItem
from .. import loader

log = logging.getLogger(__name__)

class USLOP_OT_import(Operator):
    bl_idname = "import_scene.uasset"
    bl_label = "Load UAssets"
    bl_options = {'REGISTER', 'UNDO'}

    directory: StringProperty(subtype='DIR_PATH', options={'HIDDEN'})
    verify_log: BoolProperty(default=False)

    selection: bpy.props.CollectionProperty(type=UseModelItem)
    selection_index: bpy.props.IntProperty()

    _state: dict = None
    _data: dict = None
    _cancel: threading.Event = None

    def invoke(self, context, event):
        files = glob.glob(os.path.join(bpy.path.abspath(self.directory), "**", "*.uasset"), recursive=True)

        state = {
            "current": 0,
            "total": len(files),
            "name": "Starting...",
            "done": False,
            "fail": None,
        }
        cancel = threading.Event()
        self._state = state
        self._cancel = cancel

        threading.Thread(target=self._worker, args=(self.directory, state, cancel, self.verify_log), daemon=True).start()
        bpy.app.timers.register(lambda: USLOP_OT_import._on_complete_check(self, state, cancel), first_interval=0.5)

        return context.window_manager.invoke_props_dialog(self, width=480)

    @staticmethod
    def _worker(directory, state, cancel, verify_log):
        from ..uassconv.spaghetti import directory_assets, assemble_assets
        from ..console import TextEditorStream
        def name_callback(n):
            if cancel.is_set():
                raise InterruptedError("Cancelled by user")
    
            state["name"] = n
            state["current"] += 1
        stream_ctx = TextEditorStream("UAssets Log", clear=True) if verify_log else nullcontext()
        try:
            with stream_ctx as tes:
                assets = directory_assets(directory, current_file_callback=name_callback)

                state["name"] = "Finishing..."

                out_ctx = redirect_stdout(tes) if verify_log else nullcontext()
                with out_ctx:
                    assets = assemble_assets(assets, verify=verify_log)
                
                if tes:
                    tes.flush()
                
                state["data"] = assets
            log.debug("load succeeded")
        except Exception as e:
            msg = f"{type(e).__name__}: {str(e)}"
            state["fail"] = msg
            log.error(f"load failed:", exc_info=e)
            
        state["done"] = True

    @staticmethod
    def _on_complete_check(op, state, cancel):
        if cancel.is_set():
            return None
        if not state["done"]:
            return 0.5

        failed = bool(state.get("fail"))

        def draw_done(self, context):
            if not failed:
                self.layout.label(text=f"Done loading {state['current']} UAssets.")
            else:
                self.layout.label_multiline(
                    text=f"Loading failed:\n{state["fail"]}",
                    icon='ERROR'
                )

        bpy.context.window_manager.popup_menu(draw_done, title=f"Finished - {USLOP_OT_import.bl_label}", icon='INFO')

        if failed:
            return None

        op.selection.clear()
        for mod in state["data"]["models"]:
            item = op.selection.add()
            item.name = str(mod.name)
            item.checked = mod.name.startswith("SM")
        
        op._data = state["data"]
        return None

    def draw(self, context):
        cur, tot = self._state["current"], self._state["total"]
        name = self._state["name"]

        self.layout.label(text=f"Directory: {self.directory}")

        if not self._state["done"]:
            upper = name.upper()
            if upper.startswith("T_"):
                icon = 'TEXTURE'
            elif upper.startswith(("SM_", "SK_")):
                icon = 'MESH_DATA'
            elif upper.startswith(("MA_", "M_", "MI_")):
                icon = 'MATERIAL'
            else:
                icon = 'FILE_3D'
            self.layout.label(text=f"Loading: {name}", icon=icon)
            self.layout.progress(factor=(cur / tot) if tot != 0 else 0, type='BAR', text=f"Loading... {cur} / {tot}")
            return
        
        self.layout.label(text=f"Loaded {cur} UAssets")

        if self._state["fail"]:
            self.layout.label_multiline(
                text=f"Loading failed:\n{self._state["fail"]}",
                icon='ERROR'
            )
        
        if self._data:
            self.layout.template_list("USLOP_UL_models", "", self, "selection", self, "selection_index")

    def execute(self, context):
        if self._state and not self._state["done"]:
            return context.window_manager.invoke_props_dialog(self, width=480)
        if not self._state or self._state["fail"] or not self._data:
            return {'CANCELLED'}
        
        for item in self.selection:
            if not item.checked:
                continue
            model = next(m for m in self._data["models"] if m.name == item.name)
            for l in model.lods:
                l.unpack()
            loader.load_model(context, model)

        return {'FINISHED'}

    def cancel(self, context):
        if self._cancel:
            self._cancel.set()


from .select_directory import USLOP_OT_select_directory

classes = (
    USLOP_OT_select_directory,
    USLOP_OT_import,
)