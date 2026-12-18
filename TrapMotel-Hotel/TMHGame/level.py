import math
import random
import pygame

#rooflevel architecture setup pieces
EMPTY, SOLID, BRICK, AC_UNIT, VENT, TANK, PARAPET, EXIT_DOOR = range(8)

#wall colors
WALL_COLORS = {
    BRICK: (140, 70, 55),
    AC_UNIT: (120, 125, 130),
    VENT: (85, 90, 95),
    TANK: (110, 75, 45),
    PARAPET: (130, 130, 125),
    EXIT_DOOR: (40, 150, 110),
}

WHITE, RED, YELLOW, GRAY =  (240, 240, 240), (180, 35, 45), (255, 210, 80), (160, 160, 160)

class RoofLevel:
    #camera's plane length
    FOV_PLANE = 0.66 #66 degrees

    #tile movement
    MOVE_SPEED = 3.0 #tiles per second
    SPRINT_MULT = 1.6

    # camera turning
    TURN_SPEED = 2.4 # keys / stick
    MOUSE_SENS = 0.0025 #mouse, radians per pixel

    #player collison radius
    RADIUS = 0.25
    MAX_DIST = 16.0 #fog distance

    #maze size
    MAZE_CELLS = (10, 10)
    MAZE_SEED = 7
    MAZE_LOOPS = 14


    #initialize
    def __init__(self, screen, controls, options=None):
        self.screen = screen
        self.controls = controls # controls
        self.options = options if options is not None else {} # settings
        self.w, self.h = screen.get_size()
        self.col_w = 4
        self.num_rays = self.w // self.col_w

        #2-minute timer
        self.level_time = 120
        self.start_time = pygame.time.get_ticks()
        self.time_remaining = self.level_time 

        self.font = pygame.font.Font(None, 36)
        self.big_font = pygame.font.Font(None, 72)

        self.initialize_level()

    def initialize_level(self):
        self.create_rooftop()
        self.create_walls()
        self.create_objects()
        self.initialize_player()

        self.done = False
        self.won = False
        self.show_map = True
        self.time = 0.0
        self.intro = 5.0

    #level structure architecture
    def create_rooftop(self):
        rng = random.Random(self.MAZE_SEED)
        cells_w, cells_h = self.MAZE_CELLS
        gw, gh = cells_w * 2 + 1, cells_h * 2 + 1
        self.map_w, self.map_h = gw, gh 
        self.grid = [[SOLID] * gw for _ in range(gh)]

        #recursive backtracker bitch (for the maze)
        stack = [(0,0)]
        seen = {(0, 0)}
        self.grid[1][1] = EMPTY

        while stack:
            cx, cy = stack[-1]
            nbrs = [(cx + dx, cy +dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                    if 0 <= cx + dx < cells_w and 0 <= cy +dy < cells_h
                    and (cx + dx, cy + dy) not in seen]
            if not nbrs: 
                stack.pop()
                continue
            nx, ny = rng.choice(nbrs)
            seen.add((nx, ny))
            self.grid[2 * ny + 1][2 * nx + 1] = EMPTY
            self.grid[cy + ny +1][cx + nx +1] = EMPTY
            stack.append((nx, ny))

        for _ in range(self.MAZE_LOOPS):
            x, y = rng.randrange(2, gw -2), rng.randrange(2, gh - 2)
            if (x +y) % 2 == 1:
                self.grid[y][x] = EMPTY

        self.rng = rng
        self.sky = self._make_sky()
        self.floor = self._make_floor()
# wall structure
    def create_walls(self):
        for y in range(self.map_h):
            for x in range(self.map_w):

                if self.grid[y][x] != SOLID:
                    continue

                border = x in (0, self.map_w -1) or y in (0, self.map_h -1)
                if border:
                    self.grid[y][x] = PARAPET

                else: 
                    self.grid[y][x] = self.rng.choices(
                        [BRICK, AC_UNIT, VENT, TANK], [55, 20, 15, 10], k = 1) [0]
                    

    def create_objects(self):
        #exit door for the next level
        self.door = (self.map_w -2, self.map_h -1)
        self.grid[self.door[1]][self.door[0]] = EXIT_DOOR

    #player control system
    def initialize_player(self):
        self.px, self.py = 1.5, 1.5
        self.angle = 0.0

    def _blocked(self, x, y):
        radius = self.RADIUS

        #checks player's surrounding collision points
        points = [
            (x - radius, y - radius),
            (x + radius, y - radius),
            (x - radius, y + radius),
            (x + radius, y + radius)
        ]

        for px, py in points:
            map_x = int(px)
            map_y = int(py)

            #prevents leaving the map
            if not (0 <= map_x < self.map_w and 0 <= map_y < self.map_h):
                return True
            
            #prevents walking through walls
            if self.grid[map_y][map_x] != EMPTY:
                return True

        return False

    def handle_movement(self, dt):
        c = self.controls
        move_x, move_y = c.move_vector() # direction
        fwd, side = -move_y, move_x
        amount = min(1.0, math.hypot(fwd, side)) # strength
        if amount == 0:
            return

        speed = self.MOVE_SPEED * dt * amount
        if c.is_down("sprint"):
            speed *= self.SPRINT_MULT

        dx = math.cos(self.angle) * fwd - math.sin(self.angle) * side
        dy = math.sin(self.angle) * fwd + math.cos(self.angle) * side
        length = math.hypot(dx, dy)
        dx, dy = dx / length * speed, dy / length * speed

        if not self._blocked(self.px + dx, self.py):
            self.px += dx
        if not self._blocked(self.px, self.py + dy):
            self.py +=dy


    def _sens_scale(self):
        # sensitivity
        return self.options.get("sensitivity", 5) / 5.0

    def handle_camera(self, dt):
        scale = self._sens_scale()

        #mouse
        mouse_dx, _ = pygame.mouse.get_rel()
        self.angle += mouse_dx * self.MOUSE_SENS * scale

        # keys / stick
        c = self.controls
        turn = c.strength("turn_right") - c.strength("turn_left")
        self.angle += turn * self.TURN_SPEED * scale * dt

    #gameplay functions
    def handle_interactions(self):
        dx = self.px - (self.door[0] + 0.5)
        dy = self.py - (self.door[1] + 0.5)
        if math.hypot(dx, dy) < 1.1:
            self.won = True
            pygame.mouse.set_visible(True)
            pygame.event.set_grab(False)

    #events
    def handle_events(self, event, actions):
        # actions
        for action in actions:
            if action == "back":
                self.done = True
            elif action == "map":
                self.show_map = not self.show_map
            elif action == "confirm" and self.won:
                self.done = True
                
    def update(self, delta_time):

        self._update_timer()

        dt = min(delta_time, 0.05)
        if self.won:
            return
        
        self.time += dt
        self.intro = max(0.0, self.intro - dt)

        self.handle_camera(dt)
        self.handle_movement(dt)
        self.handle_interactions()

    def start(self):
        self.initialize_player()
        self.done = False
        self.won = False
        self.time = 0.0
        self.intro = 5.0
        self.start_time = pygame.time.get_ticks() # restart timer
        self.time_remaining = self.level_time
        pygame.mouse.set_visible(False)
        pygame.event.set_grab(True)
        pygame.mouse.get_rel()

    def stop(self):
        pygame.mouse.set_visible(True)
        pygame.event.set_grab(False)
        self.done = False

    #rendering
    def render_enviornment(self):
        scr = self.screen

        # for the sky
        sky_w = self.sky.get_width()
        x0 = int((self.angle % (2 * math.pi)) / (2 * math.pi) * sky_w)
        scr.blit(self.sky, (x0, 0))
        scr.blit(self.sky, (x0 + sky_w, 0))
        scr.blit(self.floor, (0, self.h // 2))

        #for the walls
        dir_x, dir_y = math.cos(self.angle), math.sin(self.angle)
        plane_x, plane_y = -dir_y * self.FOV_PLANE, dir_x * self .FOV_PLANE
        for i in range(self.num_rays):
            cam = 2 * i / self.num_rays - 1
            hit = self._cast(dir_x + plane_x * cam, dir_y + plane_y * cam)
            if hit is None:
                continue
            dist, tile, wall_x, side = hit
            line_h = int(self.h / max(dist, 0.05))
            shade = max(0.12, 1 - dist / self.MAX_DIST) * (0.72 if side else 1.0)
            self._draw_column(i * self.col_w, line_h, tile, wall_x, shade)

    #raycast operation that calculates the area and sets the grid atmosphere
    def _cast(self, ray_x, ray_y):
        map_x = int(self.px)
        map_y = int(self.py)

        delta_dist_x = abs(1 / ray_x) if ray_x != 0 else float("inf")
        delta_dist_y = abs(1 / ray_y) if ray_y != 0 else float("inf")

        if ray_x < 0:
            step_x = -1
            side_dist_x = (self.px - map_x) * delta_dist_x
        else:
            step_x = 1
            side_dist_x = (map_x + 1.0 - self.px) * delta_dist_x

        if ray_y < 0:
            step_y = -1
            side_dist_y = (self.py - map_y) * delta_dist_y
        else:
            step_y = 1 
            side_dist_y = (map_y + 1.0 - self.py) * delta_dist_y

        hit = False
        side = 0

        while not hit: 
            if side_dist_x < side_dist_y:
                side_dist_x += delta_dist_x
                map_x += step_x
                side = 0
            else:
                side_dist_y += delta_dist_y
                map_y += step_y
                side = 1

            if (
                map_x < 0 or map_x >= self.map_w
                or map_y < 0 or map_y >= self.map_h
            ):
                break

            if self.grid[map_y][map_x] != EMPTY:
                hit = True

        if side == 0:
            distance = side_dist_x - delta_dist_x
        else:
            distance = side_dist_y - delta_dist_y

        tile = SOLID

        if 0 <= map_x < self.map_w and 0 <= map_y < self.map_h:
            tile = self.grid[map_y][map_x]

        return distance, tile, 0, side

    def render(self):
        self.render_enviornment()
        self._draw_timer()

    #makes the sky
    def _make_sky(self):
        fov = 2 * math.atan(self.FOV_PLANE)
        sky_w = int(self.w * 2 * math.pi / fov)
        sky_h = self.h // 2
        sky = pygame.Surface((sky_w, sky_h))

        for y in range(sky_h):
            t = y / sky_h
            pygame.draw.line(sky, (int(5 + 70 * t ** 2), int(8 + 25 * t ** 2),
                                   int(25 + 35 * t)), (0, y), (sky_w, y))

        rng = random.Random(3)
        for _ in range(500):
            s = rng.randint(120, 255)
            sky.set_at((rng.randrange(sky_w), rng.randrange(int(sky_h * 0.7))), (s, s, s))

        pygame.draw.circle(sky, (230, 230, 210), (int(sky_w * 0.2), int(sky_h * 0.28)), 38)
        x = 0

        while x < sky_w:
            bw, bh = rng.randint(60, 160), rng.randint(40, int(sky_h * 0.55))
            pygame.draw.rect(sky, (12, 12, 20), (x, sky_h - bh, bw, bh))
            for wy in range(sky_h - bh + 8, sky_h - 6, 14):
                for wx in range(x + 6, x + bw - 6, 14):
                    if rng.random() < 0.18:
                        pygame.draw.rect(sky, (255, 210, 120), (wx, wy, 5, 7))
            x += bw + rng.randint(0, 10)
        return sky

    #makes the floor
    def _make_floor(self):
        fh = self.h - self.h // 2
        floor = pygame.Surface((self.w, fh))

        for y in range(fh):
            v = int(14 + 40 * y / fh)
            pygame.draw.line(floor, (v, v, v +4), (0, y), (self.w, y))
        return floor

    #draw columns (this sets the architecure of the rooftop)
    def _draw_column(self, x, line_h, tile, wall_x, shade):
        scr, cw = self.screen, self.col_w
        line_h = min(line_h, self.h * 4)
        top = self.h // 2 - line_h // 2

        def shaded(color, k = 1.0):
            s = shade * k
            return (int(color[0] * s), int(color[1] * s), int(color[2] * s))

        base = WALL_COLORS[tile]
        pygame.draw.rect(scr, shaded(base), (x, top, cw, line_h))
        thick = max(1, line_h // 70)

        if tile == BRICK:
            rows = 8
            mortar = shaded((200, 195, 185), 0.6)
            for r in range(rows):
                y = top + line_h * r // rows
                if r: 
                    pygame.draw.rect(scr, mortar, (x, y, cw, thick))

                if ((wall_x * 3 + (0.5 if r % 2 else 0 ))% 1) < 0.05:
                    pygame.draw.rect(scr, mortar, (x, y, cw, line_h // rows))
                elif tile == AC_UNIT:
                    if (wall_x * 10) % 1 < 0.35:
                        pygame.draw.rect(scr, shaded(base, 0.55), (x, top + line_h // 6, cw, line_h * 2 //3))
                    pygame.draw.rect(scr, shaded(base, 1.25), (x, top, cw, max(2, line_h // 12)))
                    pygame.draw.rect(scr, shaded(base, 0.5), (x, top + line_h - line_h // 10, cw, line_h // 10))

                elif tile == VENT:
                    for r in range(6):
                        y = top + line_h * (r + 1) // 8
                        pygame.draw.rect(scr, shaded(base, 0.4), (x, y, cw, max(2, line_h // 20)))

                    if wall_x < 0.06 or wall_x > 0.94:
                        pygame.draw.rect(scr, shaded(base, 1.3), (x, top, cw, line_h))

                    elif tile == TANK:
                        dark = (60, 40, 25)
                        for r in range(1, 5):
                            pygame.drraw.rrect(scr, shaded(dark), (x, top + line_h * r // 5, cw, max(2, line_h // 25)))

                    if (wall_x * 6) % 1 < 0.06:
                        pygame.draw.rect(scr, shaded(dark, 0.9), (x, top, cw, line_h))

                    elif tile == PARAPET:
                        pygame.draw.rect(scr, shaded(base, 1.3), (x, top, cw, max(2, line_h // 10)))
                        if wall_x < 0.08 or wall_x > 0.92:
                            pygame.drraw.rect(scr, shaded(base, 0.6), (x, top, cw, line_h))

                        elif tile == EXIT_DOOR:
                            pulse = 0.75 + 0.25 * math.sin(self.time * 4)
                            glow = (int(60 * pulse), int(255 * pulse), int(170 * pulse))
                            pygame.draw.rect(scr, shaded((70, 70, 70)), (x, top, cw, line_h))
                        pygame.draw.rect(scr, (255, 255, 255), (x, top + line_h // 8, cw, max(2, line_h // 14)))

    #level timer
    def _update_timer(self):
        current_time = pygame.time.get_ticks()
        elasped_time = (current_time - self.start_time) / 1000

        self.time_remaining = max(0, self.level_time - elasped_time)

        if self.time_remaining <= 0:
            self._time_up()                     

    #drawing the timer
    def _draw_timer(self):

        minutes = int(self.time_remaining // 60)
        seconds = int(self.time_remaining % 60)

        timer_text = f"{minutes:02}:{seconds:02}"
        timer_surf = self.font.render(timer_text, True, (255, 255, 255))
        timer_rect = timer_surf.get_rect()
        timer_rect = topright = (1260, 20)

        self.screen.blit(timer_surf, timer_rect)

    def _time_up(self):
        print("Time has expired")

        #stops the demolevel
        self.time_remaining = 0
        self.done = True

        #restore control operrations
        pygame.mouse.set_visible(True)
        pygame.event.set_grab(False)
        