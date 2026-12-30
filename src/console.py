import bpy
import io
import threading


class TextEditorStream(io.TextIOBase):
    def __init__(self, text_name: str = "TextEditorConsole", clear: bool = False):
        self.text_name = text_name
        self._buffer: list[str] = []
        self._lock = threading.Lock()
        self._flush_scheduled = False

        if clear:
            self._schedule_main_thread(self._clear_text)

    def writable(self) -> bool:
        return True

    def write(self, s: str) -> int:
        if self.closed:
            raise ValueError("I/O operation on closed file.")
        if not s:
            return 0
        with self._lock:
            self._buffer.append(s)
        return len(s)

    def flush(self) -> None:
        if self.closed:
            return
        with self._lock:
            if not self._buffer or self._flush_scheduled:
                return
            self._flush_scheduled = True

        self._schedule_main_thread(self._commit_to_blender)

    def _schedule_main_thread(self, fn) -> None:
        if threading.current_thread() is threading.main_thread():
            fn()
        else:
            bpy.app.timers.register(fn, first_interval=0.0)

    def _clear_text(self) -> None:
        text = bpy.data.texts.get(self.text_name) or bpy.data.texts.new(self.text_name)
        text.clear()

    def _commit_to_blender(self) -> None:
        with self._lock:
            self._flush_scheduled = False
            if not self._buffer:
                return
            payload = "".join(self._buffer)
            self._buffer.clear()

        text = bpy.data.texts.get(self.text_name) or bpy.data.texts.new(self.text_name)
        last_line = len(text.lines) - 1
        last_char = len(text.lines[last_line].body)
        text.cursor_set(last_line, character=last_char)
        text.write(payload)

    def close(self) -> None:
        if not self.closed:
            self.flush()
            super().close()