try:
    from gpiozero import Button
except ImportError:  # pragma: no cover - non-Raspberry Pi environment
    Button = None


class ButtonAdapter:
    def __init__(self, pin, on_press=None, on_release=None):
        self.pin = pin
        self.on_press = on_press
        self.on_release = on_release
        self.button = None

    def start(self):
        if Button is None:
            return False

        self.button = Button(self.pin)
        if self.on_press:
            self.button.when_pressed = self.on_press
        if self.on_release:
            self.button.when_released = self.on_release
        return True
