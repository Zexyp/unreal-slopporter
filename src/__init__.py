bl_info = {
    "name": "Unreal Slopporter",
    "author": "Zexyp",
    "description": "UAsset importer",
    "blender": (5, 2, 0),
    "version": (0, 1, 0),
    "location": "File > Import",
    "warning": "",
    "category": "Import-Export",
    "tracker_url": "https://github.com/Zexyp/unreal-slopporter/issues",
}

import logging

class Handler(logging.StreamHandler):
    MARKER = "unreal_slopporter"

    def format(self, record: logging.LogRecord) -> str:
        rec = logging.makeLogRecord(record.__dict__)

        if self.MARKER in rec.name:
            short_name = rec.name.split(self.MARKER, 1)[1].lstrip(".")
            rec.name = short_name

        rec.msg = f"\033[36m{rec.getMessage()}\033[0m"
        rec.args = None  # we already used getMessage
        return super().format(rec)


log = logging.getLogger(__name__)
log_handler = Handler()
log_handler.setFormatter(logging.Formatter(
                fmt=f"\033[2m{Handler.MARKER}:%(levelname)s(%(name)s):\033[0m %(message)s",
                datefmt="%Y.%m.%d-%H:%M:%S"
            ))
log.handlers.clear()
log.addHandler(log_handler)
log.setLevel(logging.DEBUG)

from . import icons
from . import groups
from . import lists
from . import menus
from . import operators

if "bpy" in locals():
    log.debug(f"reloading")

    import importlib
    importlib.reload(icons)
    importlib.reload(groups)
    importlib.reload(lists)
    importlib.reload(menus)
    importlib.reload(operators)

import bpy

classes = (
    *groups.classes,
    *lists.classes,
    *operators.classes,
)

register_classes, unregister_classes = bpy.utils.register_classes_factory(classes)

def register():
    log.debug("registering...")
    register_classes()
    icons.register()
    menus.register()
    log.debug("registered")


def unregister():
    log.debug("unregistering...")
    menus.unregister()
    icons.unregister()
    unregister_classes()
    log.debug("unregistered")
