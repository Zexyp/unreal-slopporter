import bpy.utils.previews
import os
import logging

log = logging.getLogger(__name__)


icons = {}


def register():
    global icons

    icons = bpy.utils.previews.new()

    icons_dir = os.path.dirname(__file__)

    for filename in sorted(os.listdir(icons_dir)):
        filepath = os.path.join(icons_dir, filename)

        if not os.path.isfile(filepath):
            continue
        if filename.startswith('.') or filename == '__init__.py':
            continue

        name = os.path.splitext(filename)[0]
        log.debug(f"loading icon '{name}' ({filename})")

        try:
            icons.load(name, filepath, 'IMAGE')
        except Exception as e:
            log.warning(f"could not load icon '{filename}': {e}")

    log.debug("icons loaded")


def unregister():
    global icons

    bpy.utils.previews.remove(icons)
    icons = {}

    log.debug("icons unloaded")
