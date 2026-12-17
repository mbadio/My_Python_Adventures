#!/usr/bin/env python3
"""
HOT TIDE - "The water's rising. So is the price of everything."

A top-down open-world crime game set on the sinking island of Costa Dorada.
Two protagonists, driving + shooting, a 5-tier heat system, a rising tide that
floods the streets, and The Feed (satirical social media reacting to you).

Requires:  pip install pygame
Run:       python hot_tide.py

CONTROLS
  WASD ........ move / drive          Mouse + LMB or SPACE ... aim / shoot
  E ........... enter / exit car      TAB .................... switch Mari <-> Dex
  ESC ......... quit

THE JOB LOOP (5 heists exposes the ledger and wins the game)
  1. Mari cracks the vault at the yellow marker (stand inside it).
     Dex nearby acts as the distraction and DOUBLES her speed.
  2. Alarm trips. Mari hauls the loot back to the safehouse (green ring).
  3. Survive the heat while the tide floods the south of the island.
"""
import math
import random
import sys

import pygame

W, H = 1100, 700
TILE, GRID = 80, 40
WORLD = TILE * GRID
INTERS = [(k * 8 + 1) * TILE for k in range(5)]  # road intersection centres
HOME = (INTERS[1], INTERS[1])
TIDE_MIN, TIDE_MAX = 30.0, 36.0                   # tile-row where water starts


def clamp(v, a, b):
    return max(a, min(b, v))


def dist(a, b, c, d):
    return math.hypot(a - c, b - d)


def ang_diff(a, b):
    return (b - a + math.pi) % (2 * math.pi) - math.pi


def is_road(tx, ty):
    return tx % 8 < 2 or ty % 8 < 2


# ----------------------------------------------------------------- city layout
_rng = random.Random(7)
BUILD = []   # (rect, colour, is_park)
SOLID = []   # collidable rects
for bx in range(5):
    for by in range(4):
        r = pygame.Rect((bx * 8 + 3) * TILE, (by * 8 + 3) * TILE, 4 * TILE, 4 * TILE)
        park = _rng.random() < 0.2 and (bx, by) != (1, 1)
        shade = _rng.randint(95, 150)
        col = (50, 140, 70) if park else (shade, shade - 10, shade + 15)
        BUILD.append((r, col, park))
        if not park:
            SOLID.append(r)


def blocked(x, y, r):
    if x < r or y < r or x > WORLD - r or y > WORLD - r:
        return True
    for rect in SOLID:
        if rect.inflate(2 * r, 2 * r).collidepoint(x, y):
            return True
    return False


def rand_free(max_row=33):
    while True:
        x, y = random.uniform(60, WORLD - 60), random.uniform(60, max_row * TILE)
        if not blocked(x, y, 20):
            return x, y


# -------------------------------------------------------------------- entities
class Char:
    def __init__(self, name, color, hp, x, y):
        self.name, self.color, self.maxhp, self.hp = name, color, hp, hp
        self.x, self.y, self.car, self.cool, self.ang = x, y, None, 0.0, 0.0

    def pos(self):
        return (self.car.x, self.car.y) if self.car else (self.x, self.y)


class Car:
    def __init__(self, x, y, color, ai=False, cop=False):
        self.x, self.y, self.color, self.ai, self.cop = x, y, color, ai, cop
        self.ang = random.choice([0, math.pi / 2, math.pi, -math.pi / 2])
        self.spd, self.hp, self.driven, self.dead = 0.0, 100.0, False, False
        self.cool, self.turn_t, self.turn_dir = 0.0, 0.0, 1


class Cop:
    STATS = {  # hp, speed, dmg, fire-rate
        "cop": (60, 140, 6, 0.9), "swat": (120, 165, 9, 0.55),
        "heli": (140, 230, 5, 0.8), "drone": (45, 300, 4, 0.5),
    }

    def __init__(self, kind, x, y):
        self.kind, self.x, self.y = kind, x, y
        self.hp, self.speed, self.dmg, self.rate = Cop.STATS[kind]
        self.cool, self.dead = random.random(), False


class Ped:
    def __init__(self, x, y):
        self.x, self.y, self.hp, self.dead = x, y, 20, False
        self.dir, self.timer, self.flee = random.uniform(0, 6.28), 0.0, 0.0
        self.color = tuple(random.randint(80, 255) for _ in range(3))


class Bullet:
    def __init__(self, x, y, ang, speed, dmg, mine):
        self.x, self.y, self.dmg, self.mine, self.life = x, y, dmg, mine, 1.1
        self.vx, self.vy = math.cos(ang) * speed, math.sin(ang) * speed


# ------------------------------------------------------------------ the Feed
FEED_KILL = [
    "LIVE: somebody just got Dex'd outside a juice bar #blessed",
    "is it just me or is the crime wave kind of... aesthetic?",
    "Thoughts and prayers. Mostly prayers. Subscribe for the thoughts.",
]
FEED_CAR = [
    "grand theft auto?? in THIS economy",
    "My insurer called. They also now do 'thoughts'.",
    "that car had 14 reviews on Carvana. RIP",
]
FEED_TIDE_UP = [
    "@VanceDevGroup: Water is a mindset. Condos from $4.2M.",
    "@StillWaters: The ocean is just manifesting closer to you.",
    "@CostaWeather: Sea level 'vibes' are up 3%. Stay hydrated.",
]
FEED_TIDE_DOWN = [
    "@VanceDevGroup: Told you. Flooding was fake. Condos from $4.9M.",
    "@CostaWeather: Tide retreating. Please resume spending.",
]
FEED_HEAT = [
    "@CostaPD_Official: We're 'concerned'. Franchise fees apply.",
    "@CostaPD_Official: Now deploying more rented SWAT. Tip your officer.",
    "@NewsNowLive: HELICOPTER! Is it ours? Is it yours? Is it sponsored?",
    "@CostaPD_Official: Full manhunt mode. Please like and subscribe.",
    "@DroneDeals: 3 drones for the price of 2 if you're being chased!",
]


class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((W, H))
        pygame.display.set_caption("HOT TIDE - Costa Dorada")
        self.clock = pygame.time.Clock()
        self.f = pygame.font.Font(None, 24)
        self.fb = pygame.font.Font(None, 56)
        self.fm = pygame.font.Font(None, 32)
        self.water = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        self.water.fill((20, 110, 190, 150))
        self.car_cache = {}
        self.state = "title"
        self.new_game()
        self.mini = self.build_minimap()

    # ----------------------------------------------------------------- setup
    def new_game(self):
        self.chars = [
            Char("Mari", (70, 210, 210), 130, HOME[0] - 30, HOME[1]),
            Char("Dex", (250, 150, 50), 100, HOME[0] + 30, HOME[1]),
        ]
        self.active = 0
        self.cars, self.cops, self.bullets, self.booms = [], [], [], []
        palette = [(200, 40, 60), (40, 120, 220), (240, 200, 40), (90, 200, 120),
                   (230, 90, 200), (60, 60, 70), (250, 140, 40)]
        for _ in range(26):
            x, y = rand_free()
            if dist(x, y, *HOME) > 150:
                self.cars.append(Car(x, y, random.choice(palette)))
        self.cars.append(Car(HOME[0], HOME[1] + 70, (40, 120, 220)))  # starter car
        self.peds = [Ped(*rand_free()) for _ in range(70)]
        self.feed = []
        self.t, self.money, self.heat, self.unseen, self.zero_t = 0.0, 500, 0.0, 0.0, 0.0
        self.spawn_t, self.dead_t, self.last_lvl, self.pages = 0.0, 0.0, 0, 0
        self.stage, self.crack, self.target = 0, 0.0, self.new_target()
        self.tide, self.tide_dir = TIDE_MIN, 1
        self.post("@HotTideNews: Costa Dorada: paradise on a deadline.")

    def new_target(self):
        while True:
            t = (random.choice(INTERS), random.choice(INTERS))
            if t != HOME:
                return t

    def build_minimap(self):
        s = pygame.Surface((160, 160))
        s.fill((60, 60, 66))
        k = 160 / WORLD
        for r, col, park in BUILD:
            pygame.draw.rect(s, col, (r.x * k, r.y * k, r.w * k, r.h * k))
        return s

    # ------------------------------------------------------------------ utils
    @property
    def p(self):
        return self.chars[self.active]

    @property
    def level(self):
        return min(5, math.ceil(self.heat - 1e-6)) if self.heat > 0 else 0

    def post(self, text):
        self.feed.append([text, 7.0])
        self.feed = self.feed[-6:]

    def add_heat(self, amount):
        self.heat = clamp(self.heat + amount, 0, 5)
        self.unseen = 0

    def in_water(self, y):
        return y / TILE >= self.tide

    # ---------------------------------------------------------------- damage
    def hurt(self, d):
        p = self.p
        if self.dead_t > 0:
            return
        if p.car:
            self.damage_car(p.car, d * 0.8)
        else:
            p.hp -= d
        if p.hp <= 0:
            self.dead_t = 2.5
            self.post("@CostaPD_Official: Suspect neutralised. Merch drops Friday.")

    def damage_car(self, car, d):
        car.hp -= d
        if car.hp <= 0 and not car.dead:
            self.explode(car)

    def explode(self, car):
        car.dead = True
        self.booms.append([car.x, car.y, 0.5])
        if self.p.car is car:
            self.p.car = None
            self.p.x, self.p.y = car.x, car.y
            self.hurt(35)
        for q in self.peds:
            if dist(q.x, q.y, car.x, car.y) < 90:
                q.hp = 0
        for c in self.cops:
            if dist(c.x, c.y, car.x, car.y) < 90 and c.kind in ("cop", "swat"):
                c.hp -= 80
        px, py = self.p.pos()
        if self.p.car is not car and dist(px, py, car.x, car.y) < 80:
            self.hurt(40)
        self.add_heat(0.5)

    # ---------------------------------------------------------------- spawning
    def spawn_cops(self, dt):
        lvl = self.level
        if lvl == 0:
            return
        table = {1: {"cop": 3}, 2: {"cop": 3, "car": 2},
                 3: {"cop": 2, "car": 3, "swat": 2},
                 4: {"cop": 1, "car": 3, "swat": 4, "heli": 1},
                 5: {"swat": 5, "car": 4, "heli": 2, "drone": 3}}[lvl]
        self.spawn_t -= dt
        if self.spawn_t > 0:
            return
        self.spawn_t = 1.2
        have = {"cop": 0, "swat": 0, "heli": 0, "drone": 0, "car": 0}
        for c in self.cops:
            have[c.kind] += 1
        have["car"] = sum(1 for c in self.cars if c.cop)
        px, py = self.p.pos()
        for kind, want in table.items():
            if have[kind] >= want:
                continue
            for _ in range(25):
                a, r = random.uniform(0, 6.28), random.uniform(650, 850)
                x, y = px + math.cos(a) * r, py + math.sin(a) * r
                air = kind in ("heli", "drone")
                if 0 < x < WORLD and 0 < y < WORLD and (air or (is_road(int(x // TILE), int(y // TILE)) and not blocked(x, y, 20))):
                    if kind == "car":
                        self.cars.append(Car(x, y, (240, 240, 245), ai=True, cop=True))
                    else:
                        self.cops.append(Cop(kind, x, y))
                    return

    # ------------------------------------------------------------- movement
    def move_car(self, car, dt):
        f = 0.4 if self.in_water(car.y) else 1.0
        for axis in (0, 1):
            nx = car.x + (math.cos(car.ang) * car.spd * f * dt if axis == 0 else 0)
            ny = car.y + (math.sin(car.ang) * car.spd * f * dt if axis == 1 else 0)
            if blocked(nx, ny, 18):
                if abs(car.spd) > 120 and not car.cop:
                    self.damage_car(car, abs(car.spd) * 0.04)
                car.spd *= -0.3
                if car.ai:
                    car.turn_t, car.turn_dir = 0.7, random.choice([-1, 1])
            else:
                car.x, car.y = nx, ny

    def step_foot(self, obj, dx, dy, r=11):
        if not blocked(obj.x + dx, obj.y, r):
            obj.x += dx
        if not blocked(obj.x, obj.y + dy, r):
            obj.y += dy

    def ai_car(self, car, dt):
        px, py = self.p.pos()
        top = 330 + 25 * self.level
        if car.turn_t > 0:
            car.turn_t -= dt
            car.spd = -140
            car.ang += car.turn_dir * 2.5 * dt
            return
        want = math.atan2(py - car.y, px - car.x)
        car.ang += clamp(ang_diff(car.ang, want), -2.8 * dt, 2.8 * dt)
        car.spd = min(top, car.spd + 400 * dt)
        car.cool -= dt
        if dist(car.x, car.y, px, py) < 38 and car.cool <= 0:
            car.cool = 0.9
            self.hurt(14)
            car.spd *= -0.4

    # ------------------------------------------------------------------ input
    def toggle_car(self):
        p = self.p
        if p.car:
            c = p.car
            p.x, p.y = c.x + math.cos(c.ang + 1.57) * 34, c.y + math.sin(c.ang + 1.57) * 34
            if blocked(p.x, p.y, 11):
                p.x, p.y = c.x, c.y
            c.driven, c.spd, p.car = False, 0, None
            return
        best, bd = None, 60
        for c in self.cars:
            d = dist(c.x, c.y, p.x, p.y)
            if not c.ai and not c.driven and d < bd:
                best, bd = c, d
        if best:
            best.driven, p.car = True, best
            self.add_heat(0.3)
            self.post("@" + random.choice(["CarbonKyle", "ChadOfCosta", "xX_Lana_Xx"]) + ": " + random.choice(FEED_CAR))

    def switch(self):
        if self.dead_t > 0:
            return
        if self.p.car:
            self.toggle_car()
        self.active = 1 - self.active
        self.post(f"@{self.p.name}: ok it's my turn now. #teamwork")

    def handle_input(self, dt, keys):
        p = self.p
        mx, my = pygame.mouse.get_pos()
        cx, cy = self.camera()
        if p.car:
            c = p.car
            top = 430 * (1.15 if p.name == "Dex" else 1.0)
            if keys[pygame.K_w]:
                c.spd += 520 * dt
            elif keys[pygame.K_s]:
                c.spd -= (640 if c.spd > 0 else 300) * dt
            else:
                c.spd -= math.copysign(min(abs(c.spd), 260 * dt), c.spd)
            c.spd = clamp(c.spd, -150, top)
            steer = int(keys[pygame.K_d]) - int(keys[pygame.K_a])
            c.ang += steer * 2.6 * dt * clamp(c.spd / 200, -1, 1)
            p.x, p.y = c.x, c.y
            for q in self.peds:  # run people over
                if abs(c.spd) > 120 and dist(q.x, q.y, c.x, c.y) < 28 and not q.dead:
                    q.hp = 0
            return
        dx = int(keys[pygame.K_d]) - int(keys[pygame.K_a])
        dy = int(keys[pygame.K_s]) - int(keys[pygame.K_w])
        if dx or dy:
            n = math.hypot(dx, dy)
            sp = (225 if p.name == "Dex" else 205) * (0.5 if self.in_water(p.y) else 1) * dt
            self.step_foot(p, dx / n * sp, dy / n * sp)
        p.ang = math.atan2(my + cy - p.y, mx + cx - p.x)
        p.cool -= dt
        if (pygame.mouse.get_pressed()[0] or keys[pygame.K_SPACE]) and p.cool <= 0:
            p.cool = 0.17
            fast = p.name == "Mari"
            self.bullets.append(Bullet(p.x, p.y, p.ang, 950 if fast else 800, 28 if fast else 25, True))
            for q in self.peds:  # gunfire scares people
                if dist(q.x, q.y, p.x, p.y) < 350:
                    q.flee = 4.0

    # ------------------------------------------------------------ simulation
    def update(self, dt, keys):
        self.t += dt
        # tide
        self.tide += self.tide_dir * 0.21 * dt  # ~29s per full sweep
        if self.tide >= TIDE_MAX or self.tide <= TIDE_MIN:
            self.tide = clamp(self.tide, TIDE_MIN, TIDE_MAX)
            self.tide_dir *= -1
            self.post(random.choice(FEED_TIDE_DOWN if self.tide_dir > 0 else FEED_TIDE_UP))

        for item in self.feed:
            item[1] -= dt

        if self.dead_t > 0:
            self.dead_t -= dt
            if self.dead_t <= 0:
                self.respawn()
        else:
            self.handle_input(dt, keys)

        # cars
        for c in self.cars:
            if c.dead:
                continue
            if c.ai:
                self.ai_car(c, dt)
            elif not c.driven:
                c.spd -= math.copysign(min(abs(c.spd), 200 * dt), c.spd)
            if c.spd:
                self.move_car(c, dt)
        live = [c for c in self.cars if not c.dead]
        for i, a in enumerate(live):  # car vs car bumps
            for b in live[i + 1:]:
                if dist(a.x, a.y, b.x, b.y) < 34:
                    imp = abs(a.spd) + abs(b.spd)
                    if imp > 160:
                        if a.driven or b.driven:
                            pass
                        self.damage_car(a, imp * 0.03)
                        self.damage_car(b, imp * 0.03)
                    ang = math.atan2(b.y - a.y, b.x - a.x)
                    for car, s in ((a, -1), (b, 1)):
                        nx, ny = car.x + math.cos(ang) * 4 * s, car.y + math.sin(ang) * 4 * s
                        if not blocked(nx, ny, 18):
                            car.x, car.y = nx, ny
                    a.spd *= 0.6
                    b.spd *= 0.6

        self.update_cops(dt)
        self.update_peds(dt)
        self.update_bullets(dt)
        self.spawn_cops(dt)
        self.update_heat(dt)
        self.update_mission(dt)

        for b in self.booms:
            b[2] -= dt
        self.booms = [b for b in self.booms if b[2] > 0]
        self.cars = [c for c in self.cars if not c.dead]
        self.cops = [c for c in self.cops if not c.dead]
        self.peds = [q for q in self.peds if not q.dead]
        while len(self.peds) < 70:
            x, y = rand_free()
            if dist(x, y, *self.p.pos()) > 700:
                self.peds.append(Ped(x, y))
            else:
                break

    def update_cops(self, dt):
        px, py = self.p.pos()
        lvl = self.level
        for c in self.cops:
            d = dist(c.x, c.y, px, py)
            a = math.atan2(py - c.y, px - c.x)
            air = c.kind in ("heli", "drone")
            keep = 220 if air else 240
            if d > keep:
                step = c.speed * dt
                if air:
                    c.x += math.cos(a) * step
                    c.y += math.sin(a) * step
                else:
                    dx, dy = math.cos(a) * step, math.sin(a) * step
                    ox, oy = c.x, c.y
                    self.step_foot(c, dx, dy, 11)
                    if abs(c.x - ox) + abs(c.y - oy) < step * 0.3:  # stuck: slide around
                        self.step_foot(c, -dy * 1.5, dx * 1.5, 11)
            c.cool -= dt
            if lvl > 0 and d < 480 and c.cool <= 0:
                c.cool = c.rate
                spread = random.uniform(-0.22, 0.22)
                self.bullets.append(Bullet(c.x, c.y, a + spread, 520, c.dmg, False))

    def update_peds(self, dt):
        px, py = self.p.pos()
        for q in self.peds:
            if q.hp <= 0 and not q.dead:
                q.dead = True
                self.money += 40
                self.add_heat(0.7)
                if random.random() < 0.5:
                    self.post("@" + random.choice(["VibeCheckVic", "LiveFromCosta", "jenny.loves.chaos"]) + ": " + random.choice(FEED_KILL))
                continue
            q.timer -= dt
            if q.flee > 0:
                q.flee -= dt
                q.dir = math.atan2(q.y - py, q.x - px)
                sp = 130
            else:
                if q.timer <= 0:
                    q.dir, q.timer = random.uniform(0, 6.28), random.uniform(1, 4)
                sp = 40
            if q.flee > 0 or q.timer > 0:
                self.step_foot(q, math.cos(q.dir) * sp * dt, math.sin(q.dir) * sp * dt, 8)

    def update_bullets(self, dt):
        for b in self.bullets:
            b.x += b.vx * dt
            b.y += b.vy * dt
            b.life -= dt
            if blocked(b.x, b.y, 1):
                b.life = 0
                continue
            if b.mine:
                hit = False
                for c in self.cops:
                    r = 24 if c.kind == "heli" else 14
                    if dist(b.x, b.y, c.x, c.y) < r:
                        c.hp -= b.dmg
                        hit = True
                        if c.hp <= 0 and not c.dead:
                            c.dead = True
                            self.add_heat(0.4)
                            self.money += 100
                            self.post("@CostaPD_Official: An officer is down. Donate to the franchise fund.")
                        break
                if not hit:
                    for q in self.peds:
                        if dist(b.x, b.y, q.x, q.y) < 12:
                            q.hp -= b.dmg
                            q.flee = 5
                            hit = True
                            break
                if not hit:
                    for c in self.cars:
                        if not c.driven and dist(b.x, b.y, c.x, c.y) < 24:
                            self.damage_car(c, b.dmg * 0.6)
                            if c.cop:
                                self.add_heat(0.05)
                            hit = True
                            break
                if hit:
                    b.life = 0
            else:
                px, py = self.p.pos()
                if dist(b.x, b.y, px, py) < 18:
                    self.hurt(b.dmg)
                    b.life = 0
        self.bullets = [b for b in self.bullets if b.life > 0]

    def update_heat(self, dt):
        px, py = self.p.pos()
        near = any(dist(c.x, c.y, px, py) < 550 for c in self.cops) or \
            any(c.cop and dist(c.x, c.y, px, py) < 550 for c in self.cars)
        self.unseen = 0 if near else self.unseen + dt
        if self.unseen > 6 and self.heat > 0:
            self.heat = max(0, self.heat - 0.25 * dt)
        lvl = self.level
        if lvl > self.last_lvl and lvl > 0:
            self.post(FEED_HEAT[lvl - 1])
        self.last_lvl = lvl
        if lvl == 0:
            self.zero_t += dt
            if self.zero_t > 3 and (self.cops or any(c.cop for c in self.cars)):
                self.cops = []
                for c in self.cars:
                    if c.cop:
                        c.dead = True
        else:
            self.zero_t = 0

    def update_mission(self, dt):
        mari, dex = self.chars[0], self.chars[1]
        mx, my = mari.pos()
        if self.stage == 0:
            if dist(mx, my, *self.target) < 55 and self.dead_t <= 0:
                dx, dy = dex.pos()
                rate = 2.0 if dist(dx, dy, *self.target) < 350 else 1.0
                self.crack += dt * rate / 4
                if self.crack >= 1:
                    self.stage, self.crack = 1, 0
                    self.add_heat(max(0, 2.5 - self.heat))
                    self.post("@VaultCorp: ALARM! Our 'unbreakable' vault was unbroken for 11 minutes.")
        else:
            if dist(mx, my, *HOME) < 70:
                self.money += 4000 + 1000 * self.pages
                self.pages += 1
                self.stage, self.target = 0, self.new_target()
                self.post(f"@LedgerLeaks: Page {self.pages}/5 of the Vance ledger is OUT. Stocks: down. Vibes: up.")
        for ch in self.chars:  # heal at safehouse
            x, y = ch.pos()
            if dist(x, y, *HOME) < 80 and ch.hp < ch.maxhp:
                ch.hp = min(ch.maxhp, ch.hp + 25 * dt)
        if self.pages >= 5:
            self.state = "win"

    def respawn(self):
        self.money = int(self.money * 0.9)
        self.heat, self.cops = 0, []
        self.cars = [c for c in self.cars if not c.cop]
        p = self.p
        if p.car:
            p.car.driven = False
            p.car.spd = 0
        p.car, p.hp, p.x, p.y = None, p.maxhp, HOME[0], HOME[1]
        self.stage, self.crack = 0, 0
        self.post("@Costa911: Ambulance is on the way. Please upgrade to Premium Ambulance.")

    # ----------------------------------------------------------------- render
    def camera(self):
        x, y = self.p.pos()
        return clamp(x - W / 2, 0, WORLD - W), clamp(y - H / 2, 0, WORLD - H)

    def car_surf(self, car):
        key = (car.color, car.cop)
        if key not in self.car_cache:
            s = pygame.Surface((46, 24), pygame.SRCALPHA)
            pygame.draw.rect(s, car.color, (0, 0, 46, 24), border_radius=6)
            pygame.draw.rect(s, (25, 30, 40), (26, 3, 10, 18), border_radius=3)
            pygame.draw.rect(s, (25, 30, 40), (6, 3, 6, 18), border_radius=2)
            self.car_cache[key] = s
        return self.car_cache[key]

    def draw(self):
        scr = self.screen
        cx, cy = self.camera()
        scr.fill((30, 30, 35))
        x0, x1 = int(cx // TILE), int((cx + W) // TILE) + 1
        y0, y1 = int(cy // TILE), int((cy + H) // TILE) + 1
        for ty in range(max(0, y0), min(GRID, y1)):
            for tx in range(max(0, x0), min(GRID, x1)):
                r = (tx * TILE - cx, ty * TILE - cy, TILE, TILE)
                if is_road(tx, ty):
                    col = (52, 52, 58)
                elif ty >= 34:
                    col = (224, 205, 150)
                else:
                    col = (150, 148, 140)
                pygame.draw.rect(scr, col, r)
                if is_road(tx, ty):
                    if tx % 8 == 0 and ty % 8 >= 2 and ty % 2 == 0:
                        pygame.draw.line(scr, (210, 190, 70), (r[0] + TILE, r[1] + 20), (r[0] + TILE, r[1] + 60), 3)
                    if ty % 8 == 0 and tx % 8 >= 2 and tx % 2 == 0:
                        pygame.draw.line(scr, (210, 190, 70), (r[0] + 20, r[1] + TILE), (r[0] + 60, r[1] + TILE), 3)
                if ty + 1 > self.tide:
                    scr.blit(self.water, (r[0], r[1]))
        view = pygame.Rect(cx, cy, W, H)
        for rect, col, park in BUILD:
            if rect.colliderect(view):
                rr = rect.move(-cx, -cy)
                pygame.draw.rect(scr, col, rr)
                if not park:
                    pygame.draw.rect(scr, tuple(min(255, c + 30) for c in col), rr.inflate(-24, -24))
                    pygame.draw.rect(scr, (20, 20, 25), rr, 3)

        # markers
        tgt = self.target if self.stage == 0 else HOME
        color = (255, 210, 40) if self.stage == 0 else (60, 240, 120)
        pulse = 4 * math.sin(self.t * 5)
        pygame.draw.circle(scr, color, (int(tgt[0] - cx), int(tgt[1] - cy)), int(52 + pulse), 4)
        pygame.draw.circle(scr, (60, 240, 120), (int(HOME[0] - cx), int(HOME[1] - cy)), 70, 2)

        for c in self.cars:
            surf = pygame.transform.rotate(self.car_surf(c), -math.degrees(c.ang))
            scr.blit(surf, surf.get_rect(center=(c.x - cx, c.y - cy)))
            if c.cop:
                lc = (255, 40, 40) if int(self.t * 6) % 2 else (40, 80, 255)
                pygame.draw.circle(scr, lc, (int(c.x - cx), int(c.y - cy)), 6)
        for q in self.peds:
            pygame.draw.circle(scr, q.color, (int(q.x - cx), int(q.y - cy)), 8)
        for i, ch in enumerate(self.chars):
            if ch.car:
                continue
            pos = (int(ch.x - cx), int(ch.y - cy))
            pygame.draw.circle(scr, ch.color, pos, 12)
            pygame.draw.circle(scr, (20, 20, 20), pos, 12, 2)
            pygame.draw.line(scr, (20, 20, 20), pos, (pos[0] + math.cos(ch.ang) * 20, pos[1] + math.sin(ch.ang) * 20), 4)
        px, py = self.p.pos()
        pygame.draw.circle(scr, (255, 255, 255), (int(px - cx), int(py - cy)), 24 if self.p.car else 18, 2)
        for c in self.cops:
            pos = (int(c.x - cx), int(c.y - cy))
            if c.kind == "heli":
                pygame.draw.circle(scr, (30, 30, 40), pos, 18)
                a = self.t * 20
                pygame.draw.line(scr, (200, 200, 200), (pos[0] - math.cos(a) * 30, pos[1] - math.sin(a) * 30), (pos[0] + math.cos(a) * 30, pos[1] + math.sin(a) * 30), 3)
            elif c.kind == "drone":
                pygame.draw.polygon(scr, (255, 60, 60), [(pos[0], pos[1] - 9), (pos[0] + 9, pos[1]), (pos[0], pos[1] + 9), (pos[0] - 9, pos[1])])
            else:
                pygame.draw.circle(scr, (40, 70, 200) if c.kind == "cop" else (20, 20, 30), pos, 11)
                pygame.draw.circle(scr, (255, 255, 255), pos, 11, 2)
        for b in self.bullets:
            pygame.draw.circle(scr, (255, 240, 120) if b.mine else (255, 90, 90), (int(b.x - cx), int(b.y - cy)), 3)
        for bx, by, t in self.booms:
            pygame.draw.circle(scr, (255, 160, 40), (int(bx - cx), int(by - cy)), int(90 * (1 - t / 0.5) + 10))

        self.draw_hud()

    def text(self, s, x, y, color=(255, 255, 255), font=None, shadow=True):
        font = font or self.f
        if shadow:
            self.screen.blit(font.render(s, True, (0, 0, 0)), (x + 1, y + 1))
        self.screen.blit(font.render(s, True, color), (x, y))

    def bar(self, x, y, w, h, frac, color):
        pygame.draw.rect(self.screen, (20, 20, 25), (x, y, w, h))
        pygame.draw.rect(self.screen, color, (x, y, w * clamp(frac, 0, 1), h))
        pygame.draw.rect(self.screen, (255, 255, 255), (x, y, w, h), 1)

    def draw_hud(self):
        p, scr = self.p, self.screen
        pygame.draw.rect(scr, (0, 0, 0, 120), (10, 10, 270, 118), border_radius=8)
        self.text(f"{p.name}  (TAB to switch)", 20, 16, p.color)
        self.bar(20, 40, 240, 14, (p.hp if not p.car else p.car.hp) / (p.maxhp if not p.car else 100), (220, 60, 60))
        self.text(f"${self.money:,}", 20, 62, (120, 255, 140), self.fm)
        for i in range(5):
            pygame.draw.polygon(scr, (255, 220, 60) if i < self.level else (70, 70, 75),
                                [(30 + i * 28, 100), (36 + i * 28, 112), (46 + i * 28, 112), (38 + i * 28, 120), (42 + i * 28, 132), (30 + i * 28, 124), (18 + i * 28, 132), (22 + i * 28, 120), (14 + i * 28, 112), (24 + i * 28, 112)])
        flood = (TIDE_MAX - self.tide) / (TIDE_MAX - TIDE_MIN)
        self.text(f"TIDE {'rising' if self.tide_dir < 0 else 'falling'}", 160, 100, (120, 190, 255))
        self.bar(160, 118, 100, 8, 1 - flood, (40, 130, 220))

        if self.stage == 0:
            msg = "Mari: crack the vault (yellow). Dex nearby = 2x speed"
            tgt = self.target
        else:
            msg = "Mari: get the loot to the safehouse (green)!"
            tgt = HOME
        mx, my = self.chars[0].pos()
        self.text(f"[{self.pages}/5 ledger pages]  {msg}  ({int(dist(mx, my, *tgt) / 10)} m)", W // 2 - 290, 12, (255, 235, 130), self.f)
        if self.crack > 0:
            self.bar(W // 2 - 100, 36, 200, 14, self.crack, (255, 210, 40))

        y = 12
        for text, ttl in reversed(self.feed):
            fade = clamp(ttl / 2, 0, 1)
            surf = self.f.render(text[:58], True, (255, 255, 255))
            surf.set_alpha(int(255 * fade))
            bg = pygame.Surface((surf.get_width() + 12, 24), pygame.SRCALPHA)
            bg.fill((20, 20, 40, int(170 * fade)))
            scr.blit(bg, (W - bg.get_width() - 10, y))
            scr.blit(surf, (W - bg.get_width() - 4, y + 4))
            y += 28

        scr.blit(self.mini, (10, H - 170))
        k = 160 / WORLD
        wy = int(self.tide * TILE * k)
        wat = pygame.Surface((160, max(1, 160 - wy)), pygame.SRCALPHA)
        wat.fill((20, 110, 190, 170))
        scr.blit(wat, (10, H - 170 + wy))
        dots = [(HOME, (60, 240, 120), 4), (self.target if self.stage == 0 else HOME, (255, 210, 40), 4)]
        dots += [((c.x, c.y), (255, 60, 60), 3) for c in self.cops]
        dots += [((c.x, c.y), (255, 60, 60), 3) for c in self.cars if c.cop]
        dots.append((self.p.pos(), (255, 255, 255), 4))
        for (x, y), col, r in dots:
            pygame.draw.circle(scr, col, (int(10 + x * k), int(H - 170 + y * k)), r)
        pygame.draw.rect(scr, (255, 255, 255), (10, H - 170, 160, 160), 2)

        if self.dead_t > 0:
            self.text("WASTED", W // 2 - 110, H // 2 - 30, (230, 40, 40), self.fb)

    def draw_overlay(self, title, lines):
        self.screen.fill((14, 22, 40))
        self.text(title, W // 2 - 140, 120, (255, 190, 80), self.fb)
        for i, ln in enumerate(lines):
            self.text(ln, 160, 220 + i * 30, (230, 235, 245))

    # -------------------------------------------------------------------- run
    def run(self):
        while True:
            dt = min(self.clock.tick(60) / 1000, 0.05)
            for e in pygame.event.get():
                if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                    pygame.quit()
                    sys.exit()
                if e.type == pygame.KEYDOWN:
                    if self.state == "title":
                        self.state = "play"
                    elif self.state == "win":
                        self.new_game()
                        self.state = "play"
                    elif self.dead_t <= 0:
                        if e.key == pygame.K_e:
                            self.toggle_car()
                        elif e.key == pygame.K_TAB:
                            self.switch()
            if self.state == "title":
                self.draw_overlay("HOT TIDE", [
                    '"The water\'s rising. So is the price of everything."', "",
                    "Mari and Dex inherited a dead man's debt and a ledger that can sink Costa Dorada.", "",
                    "WASD move/drive    Mouse + LMB/SPACE aim/shoot    E enter/exit car    TAB switch hero", "",
                    "Mari cracks vaults (yellow). Dex nearby doubles her speed.",
                    "Carry the loot to the safehouse (green). Collect 5 ledger pages to win.",
                    "Crimes raise HEAT (5 stars). The tide floods the south and slows you down.", "",
                    "Press any key to start."])
            else:
                if self.state == "play":
                    self.update(dt, pygame.key.get_pressed())
                self.draw()
                if self.state == "win":
                    self.draw_overlay("THE LEDGER IS OUT", [
                        "Vance Development Group is finished. The tide keeps rising anyway.",
                        f"Final cash: ${self.money:,}", "", "Press any key to play again, ESC to quit."])
            pygame.display.flip()


if __name__ == "__main__":
    Game().run()


