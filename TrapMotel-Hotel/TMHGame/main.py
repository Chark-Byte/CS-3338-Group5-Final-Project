import pygame
import settings_screen
import controls
from level import RoofLevel

pygame.init()
W, H = 1280, 720
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Trap Motel-Hotel")
clock = pygame.time.Clock()

# settings
options = {"volume": 5, "sound": True, "sensitivity": 5}

# controls
ctrl = controls.Controls()

roof_level = RoofLevel(screen, ctrl, options)

# colors
WHITE, RED, YELLOW, GRAY = (240, 240, 240), (180, 35, 45), (255, 210, 80), (160, 160, 160)

# fonts
title_font = pygame.font.Font(None, 72)
small_font = pygame.font.Font(None, 36)
button_font = pygame.font.Font(None, 48)

# menu options
OPTIONS = ["START GAME", "SETTINGS", "CONTROLS", "LEAVE GAME"]
SCREENS = {
    "START GAME": "Welcome to the Trap Motel-Hotel.......",
}


def draw_text(text, font, color, y):
    """Draw centered text at height y and return its rect."""
    surf = font.render(text, True, color)
    rect = surf.get_rect(center=(W // 2, y))
    screen.blit(surf, rect)
    return rect


state = "MENU"      # selected option
selected = 0
rects = []          # click areas
running = True

while running:
    clock.tick(60)
    choice = None

    for event in pygame.event.get():
        # events
        # menu navigation
        actions = ctrl.handle_event(event, menu=(state != "ROOF LEVEL"))

        if event.type == pygame.QUIT:
            running = False

            #
            #might need to change for a better game flow
            #like returning back to the menu after gameplay
        elif state == "ROOF LEVEL":
            roof_level.handle_events(event, actions)
            if roof_level.done:
                roof_level.stop()
                state = "MENU"

        else:
            for action in actions:
                if state != "MENU":
                    if action == "back":
                        state = "MENU"
                elif action == "up":
                    selected = (selected - 1) % len(OPTIONS)
                elif action == "down":
                    selected = (selected + 1) % len(OPTIONS)
                elif action == "confirm":
                    choice = OPTIONS[selected]

            if state == "MENU" and event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
                for i, rect in enumerate(rects):
                    if rect.collidepoint(event.pos):
                        selected = i
                        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                            choice = OPTIONS[i]

    # choice
    if choice == "LEAVE GAME":
        running = False
    elif choice == "CONTROLS":
        # controls screen
        if controls.run(screen, ctrl) == "quit":
            running = False
    elif choice == "SETTINGS":
        # settings screen
        if settings_screen.run(screen, options, ctrl) == "quit":
            running = False
    elif choice == "START GAME":
        print("I like tacos")
        roof_level.start()
        state = "ROOF LEVEL"
        print("and sashimi")

    # drawing
    screen.fill((0, 0, 0))

    if state == "MENU":
        draw_text("Trap Motel-Hotel", title_font, RED, 180)
        rects = []
        for i, text in enumerate(OPTIONS):
            is_sel = i == selected
            label = f"> {text} <" if is_sel else text
            rect = draw_text(label, button_font, YELLOW if is_sel else WHITE, 330 + i * 70)
            rects.append(rect.inflate(60, 20))
        draw_text("UP / DOWN to move    ENTER to select", small_font, GRAY, H - 50)
    elif state == "ROOF LEVEL":
        roof_level.update(clock.get_time() / 1000)
        roof_level.render()
    else:
        draw_text(SCREENS.get(state, "Coming soon..."), button_font, WHITE, H // 2)
        draw_text("Press ESC to go back to the menu", small_font, GRAY, H - 50)

    if not running:
        print("FOOD HOE FO LIFE")
    pygame.display.flip()

pygame.quit()