"""
input/keyboard_controller.py
===============================
Sends real keystrokes to the OS via pynput. Used both for direct
gesture->key mappings (e.g. BACK -> Alt+Left, HOME shortcuts) and as
the backend for the on-screen virtual keyboard (ui/virtual_keyboard.py),
so gaze/gesture-driven text entry and normal shortcut playback share
one code path.
"""

from pynput.keyboard import Controller, Key

_SPECIAL_KEYS = {
    "enter": Key.enter,
    "backspace": Key.backspace,
    "space": Key.space,
    "tab": Key.tab,
    "esc": Key.esc,
    "shift": Key.shift,
    "ctrl": Key.ctrl,
    "alt": Key.alt,
    "up": Key.up,
    "down": Key.down,
    "left": Key.left,
    "right": Key.right,
}


class KeyboardController:
    def __init__(self):
        self._kb = Controller()

    def type_text(self, text: str):
        self._kb.type(text)

    def press_key(self, key_name: str):
        key = _SPECIAL_KEYS.get(key_name.lower())
        if key is None:
            # single printable character
            self._kb.press(key_name)
            self._kb.release(key_name)
        else:
            self._kb.press(key)
            self._kb.release(key)

    def hotkey(self, *key_names: str):
        """e.g. hotkey('alt', 'left') for browser back."""
        keys = [_SPECIAL_KEYS.get(k.lower(), k) for k in key_names]
        for k in keys:
            self._kb.press(k)
        for k in reversed(keys):
            self._kb.release(k)

    # --- Convenience shortcuts used by gesture_router.py -----------------

    def back(self):
        self.hotkey("alt", "left")

    def go_home_desktop(self):
        # "Show desktop" — closest safe universal analog to a mobile HOME
        # gesture when AirControl is driving the laptop itself.
        self._kb.press(Key.cmd)
        self._kb.release(Key.cmd)

    def volume_up(self):
        try:
            from pynput.keyboard import Key as K
            self._kb.press(K.media_volume_up)
            self._kb.release(K.media_volume_up)
        except AttributeError:
            pass  # media keys unsupported on this platform/backend

    def volume_down(self):
        try:
            from pynput.keyboard import Key as K
            self._kb.press(K.media_volume_down)
            self._kb.release(K.media_volume_down)
        except AttributeError:
            pass

    def play_pause(self):
        try:
            from pynput.keyboard import Key as K
            self._kb.press(K.media_play_pause)
            self._kb.release(K.media_play_pause)
        except AttributeError:
            pass
