import json
import os

import pygame

# actions

# action labels
ACTIONS = [
    ("up", "Move Forward"),
    ("down", "Move Backward"),
    ("left", "Strafe Left"),
    ("right", "Strafe Right"),
    ("turn_left", "Turn Left"),
    ("turn_right", "Turn Right"),
    ("sprint", "Sprint"),
    ("map", "Toggle Map"),
    ("confirm", "Confirm"),
    ("back", "Back / Cancel"),
]

# key and pad bindings
DEFAULT_BINDINGS = {
    "up":         {"keys": ["w"],                       "pad": ["hat:up", "axis:1:-"]},
    "down":       {"keys": ["s"],                       "pad": ["hat:down", "axis:1:+"]},
    "left":       {"keys": ["a"],                       "pad": ["hat:left", "axis:0:-"]},
    "right":      {"keys": ["d"],                       "pad": ["hat:right", "axis:0:+"]},
    "turn_left":  {"keys": ["left"],                    "pad": ["axis:2:-"]},
    "turn_right": {"keys": ["right"],                   "pad": ["axis:2:+"]},
    "sprint":     {"keys": ["left shift", "right shift"], "pad": ["button:4"]},
    "map":        {"keys": ["m"],                       "pad": ["button:6"]},
    "confirm":    {"keys": ["return", "space"],         "pad": ["button:0"]},
    "back":       {"keys": ["escape"],                  "pad": ["button:1"]},
}

# menu keys
MENU_KEYS = {
    pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left",
    pygame.K_RIGHT: "right", pygame.K_RETURN: "confirm", pygame.K_ESCAPE: "back",
}

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "controls.json")
BINDINGS_VERSION = 2   # version

AXIS_PRESS = 0.5      # press threshold
AXIS_RELEASE = 0.3    # release threshold
DEADZONE = 0.25       # deadzone

_AXIS_NAMES = {
    (0, "-"): "L-Stick Left", (0, "+"): "L-Stick Right",
    (1, "-"): "L-Stick Up",   (1, "+"): "L-Stick Down",
    (2, "-"): "R-Stick Left", (2, "+"): "R-Stick Right",
    (3, "-"): "R-Stick Up",   (3, "+"): "R-Stick Down",
    (4, "+"): "Left Trigger", (5, "+"): "Right Trigger",
}


def describe_pad(binding):
    """Turn 'button:0' / 'hat:up' / 'axis:1:-' into text a player can read."""
    parts = binding.split(":")
    if parts[0] == "button":
        return f"Button {parts[1]}"
    if parts[0] == "hat":
        return f"D-Pad {parts[1].capitalize()}"
    if parts[0] == "axis":
        return _AXIS_NAMES.get((int(parts[1]), parts[2]), f"Axis {parts[1]}{parts[2]}")
    return binding


def describe_key(name):
    # key names
    return name.upper().replace("LEFT ", "L-").replace("RIGHT ", "R-")


# input manager

class Controls:
    """Maps raw keyboard / controller events onto game actions."""

    def __init__(self, path=DEFAULT_PATH):
        self.path = path
        self.bindings = self._copy_defaults()
        self.joysticks = {}                       # joysticks
        self._held = {a: set() for a, _ in ACTIONS}   # held inputs
        self._hats = {}                           # hats
        self._axis_on = set()                     # axes on
        self._axis_vals = {}                      # axis values
        self._key_map = {}
        self._pad_map = {}

        pygame.joystick.init()
        self.load()
        self._rebuild()
        for i in range(pygame.joystick.get_count()):
            self._add_joystick(i)

    # events

    def handle_event(self, event, menu=False):
        """Feed every pygame event in here.
        Returns a list of actions that were JUST pressed by this event.
        menu=True also adds arrow keys / Enter / Esc as navigation (use it in menus)."""
        pressed = []
        t = event.type

        if t == pygame.KEYDOWN:
            self._down(f"key:{event.key}", self._key_map.get(event.key, ()), pressed)
            if menu:
                nav = MENU_KEYS.get(event.key)
                if nav and nav not in pressed:
                    pressed.append(nav)
        elif t == pygame.KEYUP:
            self._up(f"key:{event.key}", self._key_map.get(event.key, ()))

        elif t == pygame.JOYBUTTONDOWN:
            name = f"button:{event.button}"
            self._down(name, self._pad_map.get(name, ()), pressed)
        elif t == pygame.JOYBUTTONUP:
            name = f"button:{event.button}"
            self._up(name, self._pad_map.get(name, ()))

        elif t == pygame.JOYHATMOTION:
            x, y = event.value
            now = set()
            if x < 0: now.add("left")
            if x > 0: now.add("right")
            if y > 0: now.add("up")
            if y < 0: now.add("down")
            key = (self._joy_id(event), event.hat)
            old = self._hats.get(key, set())
            for d in now - old:
                self._down(f"hat:{d}", self._pad_map.get(f"hat:{d}", ()), pressed)
            for d in old - now:
                self._up(f"hat:{d}", self._pad_map.get(f"hat:{d}", ()))
            self._hats[key] = now

        elif t == pygame.JOYAXISMOTION:
            self._axis_vals[event.axis] = event.value
            for sign, ch in ((-1, "-"), (1, "+")):
                name = f"axis:{event.axis}:{ch}"
                v = event.value * sign
                if name not in self._axis_on and v > AXIS_PRESS:
                    self._axis_on.add(name)
                    self._down(name, self._pad_map.get(name, ()), pressed)
                elif name in self._axis_on and v < AXIS_RELEASE:
                    self._axis_on.discard(name)
                    self._up(name, self._pad_map.get(name, ()))

        elif t == getattr(pygame, "JOYDEVICEADDED", -1):
            self._add_joystick(event.device_index)
        elif t == getattr(pygame, "JOYDEVICEREMOVED", -1):
            self.joysticks.pop(event.instance_id, None)
            self.release_all()
        elif t == getattr(pygame, "WINDOWFOCUSLOST", -1):
            self.release_all()   # focus lost

        return pressed

    # polling

    def is_down(self, action):
        """True while the action's key/button is being held."""
        return bool(self._held[action])

    def strength(self, action):
        """How hard the action is pressed, 0.0 - 1.0.
        Keys, buttons and the D-pad give 1.0; an analog stick gives in-between values
        (with the drift deadzone removed)."""
        if any(not src.startswith("axis:") for src in self._held[action]):
            return 1.0
        best = 0.0
        for binding in self.bindings[action]["pad"]:
            if binding.startswith("axis:"):
                _, axis, sign = binding.split(":")
                v = self._axis_vals.get(int(axis), 0.0) * (1 if sign == "+" else -1)
                if v > DEADZONE:
                    best = max(best, min(1.0, (v - DEADZONE) / (1 - DEADZONE)))
        return best

    def move_vector(self):
        """(x, y) movement, each -1..1. x is + to the right, y is + going DOWN/backward
        (screen coords), so forward is negative y."""
        x = self.strength("right") - self.strength("left")
        y = self.strength("down") - self.strength("up")
        length = (x * x + y * y) ** 0.5
        if length > 1:                  # diagonal
            x, y = x / length, y / length
        return x, y

    def release_all(self):
        for s in self._held.values():
            s.clear()
        self._hats.clear()
        self._axis_on.clear()
        self._axis_vals.clear()

    # bindings

    def set_binding(self, action, device, value):
        """Replace an action's bindings. device is "keys" or "pad"."""
        self.bindings[action][device] = [value]
        self._rebuild()
        self.save()

    def describe(self, action, device):
        """Readable text for an action's keyboard ('keys') or controller ('pad') binding."""
        items = self.bindings[action][device]
        if not items:
            return "Unbound"
        fn = describe_key if device == "keys" else describe_pad
        return " / ".join(fn(i) for i in items)

    def has_conflict(self, action, device):
        """True if another action shares one of this action's bindings."""
        mine = set(self.bindings[action][device])
        return any(mine & set(self.bindings[a][device]) for a, _ in ACTIONS if a != action)

    def reset_defaults(self):
        self.bindings = self._copy_defaults()
        self._rebuild()
        self.save()

    def save(self):
        try:
            with open(self.path, "w") as f:
                json.dump({"version": BINDINGS_VERSION, "bindings": self.bindings}, f, indent=2)
        except OSError:
            pass   # read-only

    def load(self):
        try:
            with open(self.path) as f:
                data = json.load(f)
            if data.get("version") != BINDINGS_VERSION:
                return                      # old version
            data = data["bindings"]
        except (OSError, ValueError, AttributeError, KeyError):
            return
        for action, _ in ACTIONS:
            for device in ("keys", "pad"):
                try:
                    items = [str(i) for i in data[action][device]]
                except (KeyError, TypeError):
                    continue
                if device == "keys":   # invalid keys
                    items = [k for k in items if self._key_code(k) is not None]
                if not items:
                    continue   # keep default
                self.bindings[action][device] = items

    def controller_name(self):
        """Name of the first connected controller, or None."""
        for joy in self.joysticks.values():
            return joy.get_name()
        return None

    # internals

    @staticmethod
    def _copy_defaults():
        return {a: {"keys": list(b["keys"]), "pad": list(b["pad"])}
                for a, b in DEFAULT_BINDINGS.items()}

    @staticmethod
    def _key_code(name):
        try:
            return pygame.key.key_code(name)
        except ValueError:
            return None

    def _rebuild(self):
        """Build fast lookup tables: raw input -> list of actions."""
        self._key_map, self._pad_map = {}, {}
        for action, _ in ACTIONS:
            for k in self.bindings[action]["keys"]:
                code = self._key_code(k)
                if code is not None:
                    self._key_map.setdefault(code, []).append(action)
            for p in self.bindings[action]["pad"]:
                self._pad_map.setdefault(p, []).append(action)
        self.release_all()

    def _down(self, source, actions, pressed):
        for a in actions:
            self._held[a].add(source)
            pressed.append(a)   # count every press

    def _up(self, source, actions):
        for a in actions:
            self._held[a].discard(source)

    def _add_joystick(self, device_index):
        try:
            joy = pygame.joystick.Joystick(device_index)
        except pygame.error:
            return
        self.joysticks[joy.get_instance_id()] = joy

    @staticmethod
    def _joy_id(event):
        return getattr(event, "instance_id", getattr(event, "joy", 0))


# controls screen

W, H = 1280, 720
WHITE, RED, YELLOW, GRAY = (240, 240, 240), (180, 35, 45), (255, 210, 80), (160, 160, 160)
ORANGE = (255, 140, 60)

ROW_COUNT = len(ACTIONS) + 2          # row count
RESET_ROW, BACK_ROW = len(ACTIONS), len(ACTIONS) + 1
KB_X, PAD_X = 470, 790      # columns
KB_W, PAD_W = 300, 420      # widths
FIRST_ROW_Y, ROW_STEP = 175, 36


def _draw_text(screen, text, font, color, center=None, left=None, y=None):
    surf = font.render(text, True, color)
    rect = surf.get_rect(center=center) if center else surf.get_rect(midleft=(left, y))
    screen.blit(surf, rect)
    return rect


def _fit(text, font, max_w):
    """Shorten text with '...' until it fits in max_w pixels."""
    while font.size(text)[0] > max_w and len(text) > 4:
        text = text[:-4] + "..."
    return text


def _row_y(row):
    if row < len(ACTIONS):
        return FIRST_ROW_Y + row * ROW_STEP
    reset_y = FIRST_ROW_Y + len(ACTIONS) * ROW_STEP + 10
    return reset_y if row == RESET_ROW else reset_y + 40


def _capture(event):
    """If this event is a valid controller input for rebinding, return its string."""
    if event.type == pygame.JOYBUTTONDOWN:
        return f"button:{event.button}"
    if event.type == pygame.JOYHATMOTION:
        x, y = event.value
        if x or y:
            return "hat:" + (("left" if x < 0 else "right") if x else ("up" if y > 0 else "down"))
    if event.type == pygame.JOYAXISMOTION and abs(event.value) > 0.7:
        sign = "+" if event.value > 0 else "-"
        if event.axis >= 4 and sign == "-":   # triggers
            return None
        return f"axis:{event.axis}:{sign}"
    return None


def run(screen, controls):
    """Show the Controls screen until the player goes back.
    Returns "back" or "quit" - same as settings_screen.run()."""
    clock = pygame.time.Clock()
    title_font = pygame.font.Font(None, 72)
    small_font = pygame.font.Font(None, 30)
    row_font = pygame.font.Font(None, 36)
    cell_font = pygame.font.Font(None, 32)

    row, col = 0, 0          # column
    waiting = None           # waiting
    cells = {}               # mouse cells

    def activate(r, c):
        nonlocal waiting
        if r == RESET_ROW:
            controls.reset_defaults()
        elif r == BACK_ROW:
            return "back"
        else:
            waiting = (ACTIONS[r][0], "keys" if c == 0 else "pad")
        return None

    while True:
        clock.tick(60)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return "quit"

            # handle events
            actions = controls.handle_event(event, menu=True)

            # rebinding
            if waiting:
                action, device = waiting
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    waiting = None
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    waiting = None
                elif device == "keys" and event.type == pygame.KEYDOWN:
                    name = pygame.key.name(event.key)
                    if name:
                        controls.set_binding(action, "keys", name)
                        waiting = None
                elif device == "pad":
                    binding = _capture(event)
                    if binding:
                        controls.set_binding(action, "pad", binding)
                        waiting = None
                continue

            # navigation
            for a in actions:
                if a == "up":
                    row = (row - 1) % ROW_COUNT
                elif a == "down":
                    row = (row + 1) % ROW_COUNT
                elif a in ("left", "right") and row < len(ACTIONS):
                    col = 1 - col
                elif a == "back":
                    return "back"
                elif a == "confirm":
                    if activate(row, col) == "back":
                        return "back"

            if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
                for (r, c), rect in cells.items():
                    if rect.collidepoint(event.pos):
                        row, col = r, c
                        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                            if activate(r, c) == "back":
                                return "back"

        # drawing
        screen.fill((0, 0, 0))
        _draw_text(screen, "Controls", title_font, RED, center=(W // 2, 55))
        if any(controls.has_conflict(a, d) for a, _ in ACTIONS for d in ("keys", "pad")):
            _draw_text(screen, "Orange = used by more than one action", small_font, ORANGE,
                       center=(W // 2, 98))
        _draw_text(screen, "KEYBOARD", small_font, GRAY, center=(KB_X + KB_W // 2, 138))
        _draw_text(screen, "CONTROLLER", small_font, GRAY, center=(PAD_X + PAD_W // 2, 138))

        cells = {}
        for i, (action, label) in enumerate(ACTIONS):
            y = _row_y(i)
            row_sel = i == row
            _draw_text(screen, label, row_font, YELLOW if row_sel else WHITE, left=110, y=y)

            for c, (x, w, device) in enumerate(((KB_X, KB_W, "keys"), (PAD_X, PAD_W, "pad"))):
                rect = pygame.Rect(x, y - 16, w, 32)
                cells[(i, c)] = rect
                is_waiting = waiting == (action, device)
                if is_waiting:
                    text = "Press a key..." if device == "keys" else "Press a button..."
                    color = YELLOW
                else:
                    text = controls.describe(action, device)
                    color = ORANGE if controls.has_conflict(action, device) else WHITE
                if row_sel and col == c:
                    pygame.draw.rect(screen, YELLOW, rect, 2, border_radius=6)
                _draw_text(screen, _fit(text, cell_font, w - 20), cell_font, color,
                           center=rect.center)

        for r, text in ((RESET_ROW, "Reset to Defaults"), (BACK_ROW, "Go Back")):
            sel = row == r
            rect = _draw_text(screen, f"> {text} <" if sel else text, row_font,
                              YELLOW if sel else WHITE, center=(W // 2, _row_y(r)))
            cells[(r, 0)] = rect.inflate(60, 12)

        pad = controls.controller_name()
        if waiting:
            hint = "Press the new input    ESC to cancel"
        else:
            hint = "UP / DOWN move    LEFT / RIGHT keyboard or controller    ENTER / A to rebind"
        _draw_text(screen, f"Controller: {pad}" if pad else "No controller detected - plug one in",
                   small_font, GRAY if pad else ORANGE, center=(W // 2, H - 60))
        _draw_text(screen, hint, small_font, GRAY, center=(W // 2, H - 32))

        pygame.display.flip()


# demo

def _demo():
    import math
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Controls demo")
    clock = pygame.time.Clock()
    font = pygame.font.Font(None, 36)
    ctrl = Controls()

    pos, angle = [W / 2, H / 2], -math.pi / 2     # facing up
    log = []
    running = True
    while running:
        dt = clock.tick(60) / 1000
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            for action in ctrl.handle_event(event):
                log = (log + [f"pressed: {action}"])[-6:]
                if action == "confirm":
                    if run(screen, ctrl) == "quit":
                        running = False
                elif action == "back":
                    running = False

        # movement
        mx, my = ctrl.move_vector()
        fwd, side = -my, mx
        speed = 300 * dt * (1.8 if ctrl.is_down("sprint") else 1.0)
        pos[0] += (math.cos(angle) * fwd - math.sin(angle) * side) * speed
        pos[1] += (math.sin(angle) * fwd + math.cos(angle) * side) * speed
        angle += (ctrl.strength("turn_right") - ctrl.strength("turn_left")) * 2.4 * dt

        screen.fill((0, 0, 0))
        pygame.draw.circle(screen, YELLOW, (int(pos[0]), int(pos[1])), 20)
        pygame.draw.line(screen, RED, pos, (pos[0] + math.cos(angle) * 40,
                                            pos[1] + math.sin(angle) * 40), 4)
        _draw_text(screen, "Move: WASD / left stick.  Turn: arrows / right stick.  "
                   "ENTER / A = Controls screen.  ESC / B = quit", font, GRAY, left=20, y=30)
        for i, line in enumerate(log):
            _draw_text(screen, line, font, WHITE, left=20, y=80 + i * 34)
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    _demo()
