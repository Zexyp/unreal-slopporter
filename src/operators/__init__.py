import os
import logging
import glob
import time
import threading
import bpy
from bpy.types import Operator
from bpy.props import StringProperty, BoolProperty

log = logging.getLogger(__name__)

class USLOP_OT_import(Operator):
    bl_idname = "import_scene.uasset"
    bl_label = "Load UAssets"
    bl_options = {'REGISTER', 'UNDO'}

    directory: StringProperty(subtype='DIR_PATH', options={'HIDDEN'})
    verify_log: BoolProperty(default=False)

    _state: dict = None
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

        threading.Thread(target=self._worker, args=(self.directory, state, cancel), daemon=True).start()
        bpy.app.timers.register(lambda: self._on_complete_check(state, cancel), first_interval=0.5)

        return context.window_manager.invoke_props_dialog(self, width=350)

    @staticmethod
    def _worker(directory, state, cancel):
        from contextlib import redirect_stdout
        from ..uassconv.spaghetti import directory_assets, assemble_assets
        from ..console import TextEditorStream
        def name_callback(n):
            if cancel.is_set():
                raise InterruptedError("Cancelled by user")
    
            state["name"] = n
            state["current"] += 1
        try:
            with TextEditorStream("UAssets Log", clear=True) as tes:
                assets = directory_assets(directory, current_file_callback=name_callback)

                state["name"] = "Finishing..."

                with redirect_stdout(tes):
                    assets = assemble_assets(assets, verify=True)

                tes.flush()
            log.debug("load succeeded")
        except Exception as e:
            msg = f"{type(e).__name__}: {str(e)}"
            state["fail"] = msg
            log.debug(f"load failed:\n{msg}")
            
        state["done"] = True

    @staticmethod
    def _on_complete_check(state, cancel):
        if cancel.is_set():
            return None
        if not state["done"]:
            return 0.5

        failed = bool(state.get("fail"))
        title = "UAssets Load Failed" if failed else "UAssets Loaded"
        icon = 'ERROR' if failed else 'CHECKMARK'

        def draw_done(self, context):
            if not failed:
                self.layout.label(text=f"Done loading {state['current']} UAssets.")
            else:
                self.layout.label(text=f"Loading failed:")
                for line in str(state["fail"]).splitlines():
                    self.layout.label(text=line)

        bpy.context.window_manager.popup_menu(draw_done, title=title, icon=icon)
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

    def execute(self, context):
        if self._state and not self._state["done"]:
            return context.window_manager.invoke_props_dialog(self, width=350)
        return {'FINISHED'}

    def cancel(self, context):
        if self._cancel:
            self._cancel.set()


from .select_directory import USLOP_OT_select_directory

classes = (
    USLOP_OT_select_directory,
    USLOP_OT_import,
)