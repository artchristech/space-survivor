#!/usr/bin/env python3
"""SPACE SURVIVOR — Twin-stick shooter with Xbox controller support."""

import pygame
import sys
import math
import random

pygame.init()
pygame.mixer.quit()  # avoid audio lag

# ── Constants ──
WIDTH, HEIGHT = 1200, 800
FPS = 60
CENTER = pygame.Vector2(WIDTH / 2, HEIGHT / 2)

# Colors
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
CYAN = (0, 255, 255)
RED = (255, 50, 50)
ORANGE = (255, 150, 50)
YELLOW = (255, 255, 50)
GREEN = (50, 255, 50)
MAGENTA = (255, 50, 255)
DARK_CYAN = (0, 80, 80)
DARK_RED = (80, 0, 0)
DARK_YELLOW = (80, 80, 0)
DIM_WHITE = (40, 40, 50)

# Xbox controller
BTN_A = 0
BTN_B = 1
BTN_X = 2
BTN_Y = 3
BTN_LB = 4
BTN_RB = 5
BTN_VIEW = 6
BTN_MENU = 7
BTN_L3 = 8
BTN_R3 = 9
AXIS_LX = 0
AXIS_LY = 1
AXIS_RX = 2
AXIS_RY = 3
AXIS_LT = 4
AXIS_RT = 5
DEADZONE = 0.15
TRIGGER_THRESHOLD = 0.3

# ── Display ──
fullscreen = False
display = pygame.display.set_mode((WIDTH, HEIGHT))
screen = pygame.Surface((WIDTH, HEIGHT))
pygame.display.set_caption("SPACE SURVIVOR")
clock = pygame.time.Clock()


def toggle_fullscreen():
    global display, fullscreen
    fullscreen = not fullscreen
    if fullscreen:
        display = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    else:
        display = pygame.display.set_mode((WIDTH, HEIGHT))


# ── Controller ──
joystick = None
if pygame.joystick.get_count() > 0:
    joystick = pygame.joystick.Joystick(0)
    joystick.init()
    print(f"Controller: {joystick.get_name()}")
else:
    print("No controller — keyboard: WASD move, mouse aim/shoot, space dash, 1-4 weapons")


def stick(axis_x, axis_y):
    """Read a stick as Vector2, applying deadzone."""
    if not joystick:
        return pygame.Vector2(0, 0)
    x = joystick.get_axis(axis_x)
    y = joystick.get_axis(axis_y)
    v = pygame.Vector2(x, y)
    if v.length() < DEADZONE:
        return pygame.Vector2(0, 0)
    return v


def trigger(axis):
    if not joystick:
        return 0.0
    val = joystick.get_axis(axis)
    return max(0.0, val)


def btn(b):
    if not joystick:
        return False
    return joystick.get_button(b)


# ── Fonts ──
font_huge = pygame.font.Font(None, 96)
font_big = pygame.font.Font(None, 64)
font_med = pygame.font.Font(None, 36)
font_sm = pygame.font.Font(None, 28)

# ── Screen shake ──
shake_amount = 0
shake_decay = 0.85


def add_shake(amount):
    global shake_amount
    shake_amount = max(shake_amount, amount)


# ── Stars (parallax) ──
stars = []
for _ in range(120):
    stars.append([
        random.uniform(0, WIDTH),
        random.uniform(0, HEIGHT),
        random.uniform(0.2, 1.0),  # depth (speed factor)
        random.randint(1, 3),  # size
    ])


def draw_stars(surf, cam_dx, cam_dy):
    for s in stars:
        s[0] = (s[0] - cam_dx * s[2] * 0.3) % WIDTH
        s[1] = (s[1] - cam_dy * s[2] * 0.3) % HEIGHT
        brightness = int(60 + 60 * s[2])
        color = (brightness, brightness, brightness + 20)
        pygame.draw.circle(surf, color, (int(s[0]), int(s[1])), s[3])


# ── Glow helper ──
def draw_glow(surf, pos, radius, color, alpha=60):
    """Draw a soft glow circle."""
    glow_surf = pygame.Surface((radius * 4, radius * 4), pygame.SRCALPHA)
    for i in range(3):
        r = radius * (1 + i * 0.7)
        a = max(10, alpha // (i + 1))
        pygame.draw.circle(glow_surf, (*color[:3], a), (radius * 2, radius * 2), int(r))
    surf.blit(glow_surf, (int(pos.x - radius * 2), int(pos.y - radius * 2)), special_flags=pygame.BLEND_ADD)


# ── Particle ──
class Particle:
    def __init__(self, pos, vel, color, life=0.5, size=3):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(vel)
        self.color = color
        self.life = life
        self.max_life = life
        self.size = size

    def update(self, dt):
        self.pos += self.vel * dt
        self.vel *= 0.96
        self.life -= dt
        return self.life > 0

    def draw(self, surf):
        t = max(0, self.life / self.max_life)
        r = max(1, int(self.size * t))
        alpha = int(200 * t)
        c = (*self.color[:3], min(255, alpha))
        glow_s = pygame.Surface((r * 4, r * 4), pygame.SRCALPHA)
        pygame.draw.circle(glow_s, c, (r * 2, r * 2), r)
        surf.blit(glow_s, (int(self.pos.x - r * 2), int(self.pos.y - r * 2)), special_flags=pygame.BLEND_ADD)


particles = []


def spawn_explosion(pos, color, count=15, speed=200, life=0.5, size=4):
    for _ in range(count):
        angle = random.uniform(0, math.tau)
        spd = random.uniform(speed * 0.3, speed)
        vel = pygame.Vector2(math.cos(angle) * spd, math.sin(angle) * spd)
        particles.append(Particle(pos, vel, color, life=random.uniform(life * 0.5, life), size=random.uniform(size * 0.5, size)))


# ── Weapons ──
WEAPONS = [
    {"name": "BLASTER", "fire_rate": 0.12, "damage": 1, "speed": 800, "spread": 0, "count": 1, "lifetime": 1.0, "color": YELLOW, "size": 4, "type": "bullet"},
    {"name": "SPREAD", "fire_rate": 0.22, "damage": 1, "speed": 700, "spread": 15, "count": 3, "lifetime": 0.8, "color": GREEN, "size": 3, "type": "bullet"},
    {"name": "LASER", "fire_rate": 0.02, "damage": 0.3, "speed": 1500, "spread": 0, "count": 1, "lifetime": 0.3, "color": MAGENTA, "size": 2, "type": "laser"},
    {"name": "ROCKETS", "fire_rate": 0.5, "damage": 5, "speed": 400, "spread": 0, "count": 1, "lifetime": 2.0, "color": ORANGE, "size": 6, "type": "rocket"},
]


# ── Bullet ──
class Bullet:
    def __init__(self, pos, direction, weapon):
        self.pos = pygame.Vector2(pos)
        self.vel = direction * weapon["speed"]
        self.damage = weapon["damage"]
        self.lifetime = weapon["lifetime"]
        self.color = weapon["color"]
        self.size = weapon["size"]
        self.btype = weapon["type"]
        self.aoe = 80 if self.btype == "rocket" else 0

    def update(self, dt):
        self.pos += self.vel * dt
        self.lifetime -= dt
        # wrap or kill offscreen
        if self.pos.x < -50 or self.pos.x > WIDTH + 50 or self.pos.y < -50 or self.pos.y > HEIGHT + 50:
            self.lifetime = 0
        return self.lifetime > 0

    def draw(self, surf):
        if self.btype == "laser":
            end = self.pos - self.vel.normalize() * 20 if self.vel.length() > 0 else self.pos
            pygame.draw.line(surf, self.color, (int(self.pos.x), int(self.pos.y)), (int(end.x), int(end.y)), 2)
            draw_glow(surf, self.pos, 8, self.color, 40)
        elif self.btype == "rocket":
            pygame.draw.circle(surf, self.color, (int(self.pos.x), int(self.pos.y)), self.size)
            draw_glow(surf, self.pos, 12, self.color, 50)
            # thruster trail
            if self.vel.length() > 0:
                back = self.pos - self.vel.normalize() * 10
                spawn_explosion(back, ORANGE, count=1, speed=30, life=0.15, size=2)
        else:
            pygame.draw.circle(surf, self.color, (int(self.pos.x), int(self.pos.y)), self.size)
            draw_glow(surf, self.pos, self.size + 4, self.color, 40)


# ── Enemy Bullet ──
class EnemyBullet:
    def __init__(self, pos, direction, speed=300, damage=1):
        self.pos = pygame.Vector2(pos)
        self.vel = direction * speed
        self.damage = damage
        self.lifetime = 3.0
        self.size = 4

    def update(self, dt):
        self.pos += self.vel * dt
        self.lifetime -= dt
        if self.pos.x < -50 or self.pos.x > WIDTH + 50 or self.pos.y < -50 or self.pos.y > HEIGHT + 50:
            self.lifetime = 0
        return self.lifetime > 0

    def draw(self, surf):
        pygame.draw.circle(surf, RED, (int(self.pos.x), int(self.pos.y)), self.size)
        draw_glow(surf, self.pos, 8, RED, 40)


# ── Pickup ──
class Pickup:
    def __init__(self, pos, ptype):
        self.pos = pygame.Vector2(pos)
        self.ptype = ptype  # "health", "bomb", "weapon_up"
        self.lifetime = 8.0
        self.radius = 12
        self.bob = random.uniform(0, math.tau)
        if ptype == "health":
            self.color = GREEN
        elif ptype == "bomb":
            self.color = ORANGE
        else:
            self.color = CYAN

    def update(self, dt):
        self.lifetime -= dt
        self.bob += dt * 3
        return self.lifetime > 0

    def draw(self, surf):
        y_off = math.sin(self.bob) * 4
        pos = (int(self.pos.x), int(self.pos.y + y_off))
        # pulsing
        t = (math.sin(self.bob * 2) + 1) / 2
        r = int(self.radius + t * 3)
        pygame.draw.circle(surf, self.color, pos, r, 2)
        draw_glow(surf, pygame.Vector2(pos), r + 6, self.color, 30)
        # icon
        if self.ptype == "health":
            pygame.draw.line(surf, self.color, (pos[0] - 5, pos[1]), (pos[0] + 5, pos[1]), 2)
            pygame.draw.line(surf, self.color, (pos[0], pos[1] - 5), (pos[0], pos[1] + 5), 2)
        elif self.ptype == "bomb":
            txt = font_sm.render("B", True, self.color)
            surf.blit(txt, (pos[0] - txt.get_width() // 2, pos[1] - txt.get_height() // 2))
        else:
            txt = font_sm.render("W", True, self.color)
            surf.blit(txt, (pos[0] - txt.get_width() // 2, pos[1] - txt.get_height() // 2))


# ── Enemy base ──
class Enemy:
    def __init__(self, pos, hp, speed, radius, color, score, etype):
        self.pos = pygame.Vector2(pos)
        self.hp = hp
        self.max_hp = hp
        self.speed = speed
        self.radius = radius
        self.color = color
        self.score = score
        self.etype = etype
        self.hit_flash = 0
        self.angle = random.uniform(0, math.tau)

    def take_damage(self, dmg):
        self.hp -= dmg
        self.hit_flash = 0.1
        spawn_explosion(self.pos, self.color, count=3, speed=80, life=0.2, size=2)
        return self.hp <= 0

    def update(self, dt, player_pos, enemies, enemy_bullets):
        self.hit_flash = max(0, self.hit_flash - dt)
        self.angle += dt * 2

    def draw(self, surf):
        c = WHITE if self.hit_flash > 0 else self.color
        # default: circle
        pygame.draw.circle(surf, c, (int(self.pos.x), int(self.pos.y)), self.radius, 2)
        draw_glow(surf, self.pos, self.radius + 6, self.color, 30)
        # HP bar if damaged
        if self.hp < self.max_hp:
            bar_w = self.radius * 2
            bar_h = 3
            bx = self.pos.x - bar_w / 2
            by = self.pos.y - self.radius - 8
            pygame.draw.rect(surf, DARK_RED, (int(bx), int(by), int(bar_w), bar_h))
            pygame.draw.rect(surf, RED, (int(bx), int(by), int(bar_w * self.hp / self.max_hp), bar_h))

    def on_death(self, enemies, pickups, wave):
        spawn_explosion(self.pos, self.color, count=20, speed=150, life=0.4, size=4)
        add_shake(4)
        # chance to drop pickup
        roll = random.random()
        if roll < 0.08:
            pickups.append(Pickup(self.pos, "health"))
        elif roll < 0.12:
            pickups.append(Pickup(self.pos, "bomb"))
        elif roll < 0.15:
            pickups.append(Pickup(self.pos, "weapon_up"))


class Drifter(Enemy):
    def __init__(self, pos, wave_scale=1.0):
        super().__init__(pos, hp=2 * wave_scale, speed=60 * (1 + (wave_scale - 1) * 0.05), radius=14, color=RED, score=10, etype="drifter")

    def update(self, dt, player_pos, enemies, enemy_bullets):
        super().update(dt, player_pos, enemies, enemy_bullets)
        direction = (player_pos - self.pos)
        if direction.length() > 0:
            direction = direction.normalize()
        self.pos += direction * self.speed * dt
        self.pos.x = max(self.radius, min(WIDTH - self.radius, self.pos.x))
        self.pos.y = max(self.radius, min(HEIGHT - self.radius, self.pos.y))

    def draw(self, surf):
        c = WHITE if self.hit_flash > 0 else self.color
        # triangle shape
        pts = []
        for i in range(3):
            a = self.angle + i * (math.tau / 3)
            pts.append((self.pos.x + math.cos(a) * self.radius, self.pos.y + math.sin(a) * self.radius))
        pygame.draw.polygon(surf, c, pts, 2)
        draw_glow(surf, self.pos, self.radius + 6, self.color, 25)
        if self.hp < self.max_hp:
            bar_w = self.radius * 2
            bx = self.pos.x - bar_w / 2
            by = self.pos.y - self.radius - 8
            pygame.draw.rect(surf, DARK_RED, (int(bx), int(by), int(bar_w), 3))
            pygame.draw.rect(surf, RED, (int(bx), int(by), int(bar_w * self.hp / self.max_hp), 3))


class Chaser(Enemy):
    def __init__(self, pos, wave_scale=1.0):
        super().__init__(pos, hp=3 * wave_scale, speed=130 * (1 + (wave_scale - 1) * 0.05), radius=12, color=ORANGE, score=20, etype="chaser")

    def update(self, dt, player_pos, enemies, enemy_bullets):
        super().update(dt, player_pos, enemies, enemy_bullets)
        direction = (player_pos - self.pos)
        if direction.length() > 0:
            direction = direction.normalize()
        self.pos += direction * self.speed * dt
        self.pos.x = max(self.radius, min(WIDTH - self.radius, self.pos.x))
        self.pos.y = max(self.radius, min(HEIGHT - self.radius, self.pos.y))

    def draw(self, surf):
        c = WHITE if self.hit_flash > 0 else self.color
        # diamond shape
        pts = [
            (self.pos.x, self.pos.y - self.radius),
            (self.pos.x + self.radius, self.pos.y),
            (self.pos.x, self.pos.y + self.radius),
            (self.pos.x - self.radius, self.pos.y),
        ]
        pygame.draw.polygon(surf, c, pts, 2)
        draw_glow(surf, self.pos, self.radius + 6, self.color, 30)
        if self.hp < self.max_hp:
            bar_w = self.radius * 2
            bx = self.pos.x - bar_w / 2
            by = self.pos.y - self.radius - 8
            pygame.draw.rect(surf, DARK_RED, (int(bx), int(by), int(bar_w), 3))
            pygame.draw.rect(surf, RED, (int(bx), int(by), int(bar_w * self.hp / self.max_hp), 3))


class Shooter(Enemy):
    def __init__(self, pos, wave_scale=1.0):
        super().__init__(pos, hp=4 * wave_scale, speed=50 * (1 + (wave_scale - 1) * 0.05), radius=16, color=(255, 100, 100), score=30, etype="shooter")
        self.shoot_timer = random.uniform(1.0, 2.0)
        self.preferred_dist = 250

    def update(self, dt, player_pos, enemies, enemy_bullets):
        super().update(dt, player_pos, enemies, enemy_bullets)
        dist = (player_pos - self.pos).length()
        direction = (player_pos - self.pos)
        if direction.length() > 0:
            direction = direction.normalize()
        # keep distance
        if dist < self.preferred_dist - 30:
            self.pos -= direction * self.speed * dt
        elif dist > self.preferred_dist + 30:
            self.pos += direction * self.speed * dt
        # strafe slightly
        perp = pygame.Vector2(-direction.y, direction.x)
        self.pos += perp * math.sin(pygame.time.get_ticks() * 0.002) * self.speed * 0.5 * dt
        self.pos.x = max(self.radius, min(WIDTH - self.radius, self.pos.x))
        self.pos.y = max(self.radius, min(HEIGHT - self.radius, self.pos.y))
        # shoot
        self.shoot_timer -= dt
        if self.shoot_timer <= 0:
            self.shoot_timer = random.uniform(1.5, 2.5)
            if direction.length() > 0:
                enemy_bullets.append(EnemyBullet(self.pos, direction, speed=250))

    def draw(self, surf):
        c = WHITE if self.hit_flash > 0 else self.color
        # pentagon
        pts = []
        for i in range(5):
            a = self.angle + i * (math.tau / 5)
            pts.append((self.pos.x + math.cos(a) * self.radius, self.pos.y + math.sin(a) * self.radius))
        pygame.draw.polygon(surf, c, pts, 2)
        draw_glow(surf, self.pos, self.radius + 6, self.color, 25)
        if self.hp < self.max_hp:
            bar_w = self.radius * 2
            bx = self.pos.x - bar_w / 2
            by = self.pos.y - self.radius - 8
            pygame.draw.rect(surf, DARK_RED, (int(bx), int(by), int(bar_w), 3))
            pygame.draw.rect(surf, RED, (int(bx), int(by), int(bar_w * self.hp / self.max_hp), 3))


class Tank(Enemy):
    def __init__(self, pos, wave_scale=1.0):
        super().__init__(pos, hp=15 * wave_scale, speed=35 * (1 + (wave_scale - 1) * 0.05), radius=24, color=(200, 50, 50), score=50, etype="tank")

    def update(self, dt, player_pos, enemies, enemy_bullets):
        super().update(dt, player_pos, enemies, enemy_bullets)
        direction = (player_pos - self.pos)
        if direction.length() > 0:
            direction = direction.normalize()
        self.pos += direction * self.speed * dt
        self.pos.x = max(self.radius, min(WIDTH - self.radius, self.pos.x))
        self.pos.y = max(self.radius, min(HEIGHT - self.radius, self.pos.y))

    def draw(self, surf):
        c = WHITE if self.hit_flash > 0 else self.color
        # hexagon
        pts = []
        for i in range(6):
            a = self.angle + i * (math.tau / 6)
            pts.append((self.pos.x + math.cos(a) * self.radius, self.pos.y + math.sin(a) * self.radius))
        pygame.draw.polygon(surf, c, pts, 2)
        # inner ring
        pygame.draw.circle(surf, c, (int(self.pos.x), int(self.pos.y)), self.radius - 6, 1)
        draw_glow(surf, self.pos, self.radius + 8, self.color, 25)
        if self.hp < self.max_hp:
            bar_w = self.radius * 2
            bx = self.pos.x - bar_w / 2
            by = self.pos.y - self.radius - 8
            pygame.draw.rect(surf, DARK_RED, (int(bx), int(by), int(bar_w), 3))
            pygame.draw.rect(surf, RED, (int(bx), int(by), int(bar_w * self.hp / self.max_hp), 3))


class Splitter(Enemy):
    def __init__(self, pos, wave_scale=1.0, generation=0):
        hp = 4 if generation == 0 else 2
        radius = 18 if generation == 0 else 10
        speed = 70 if generation == 0 else 100
        super().__init__(pos, hp=hp * wave_scale, speed=speed * (1 + (wave_scale - 1) * 0.05), radius=radius, color=MAGENTA, score=15 if generation == 0 else 10, etype="splitter")
        self.generation = generation
        self.wave_scale = wave_scale

    def update(self, dt, player_pos, enemies, enemy_bullets):
        super().update(dt, player_pos, enemies, enemy_bullets)
        direction = (player_pos - self.pos)
        if direction.length() > 0:
            direction = direction.normalize()
        self.pos += direction * self.speed * dt
        self.pos.x = max(self.radius, min(WIDTH - self.radius, self.pos.x))
        self.pos.y = max(self.radius, min(HEIGHT - self.radius, self.pos.y))

    def draw(self, surf):
        c = WHITE if self.hit_flash > 0 else self.color
        # octagon
        sides = 8 if self.generation == 0 else 4
        pts = []
        for i in range(sides):
            a = self.angle + i * (math.tau / sides)
            pts.append((self.pos.x + math.cos(a) * self.radius, self.pos.y + math.sin(a) * self.radius))
        pygame.draw.polygon(surf, c, pts, 2)
        draw_glow(surf, self.pos, self.radius + 6, self.color, 25)
        if self.hp < self.max_hp:
            bar_w = self.radius * 2
            bx = self.pos.x - bar_w / 2
            by = self.pos.y - self.radius - 8
            pygame.draw.rect(surf, DARK_RED, (int(bx), int(by), int(bar_w), 3))
            pygame.draw.rect(surf, RED, (int(bx), int(by), int(bar_w * self.hp / self.max_hp), 3))

    def on_death(self, enemies, pickups, wave):
        super().on_death(enemies, pickups, wave)
        if self.generation == 0:
            for _ in range(2):
                offset = pygame.Vector2(random.uniform(-20, 20), random.uniform(-20, 20))
                enemies.append(Splitter(self.pos + offset, self.wave_scale, generation=1))


# ── Player ──
class Player:
    def __init__(self):
        self.pos = pygame.Vector2(CENTER)
        self.vel = pygame.Vector2(0, 0)
        self.speed = 280
        self.radius = 14
        self.hp = 10
        self.max_hp = 10
        self.shield = 3
        self.max_shield = 3
        self.shield_regen_timer = 0
        self.shield_regen_delay = 4.0
        self.aim_dir = pygame.Vector2(1, 0)
        self.weapon_idx = 0
        self.fire_timer = 0
        # dash
        self.dash_cooldown = 0
        self.dash_duration = 0
        self.dash_dir = pygame.Vector2(0, 0)
        self.invincible = 0
        # melee
        self.melee_cooldown = 0
        self.melee_active = 0
        # special (nuke)
        self.special_cooldown = 0
        self.special_max_cd = 20.0
        # bombs
        self.bombs = 3
        # score
        self.score = 0
        # damage flash
        self.hit_flash = 0

    def take_damage(self, dmg):
        if self.invincible > 0:
            return
        if self.shield > 0:
            absorbed = min(self.shield, dmg)
            self.shield -= absorbed
            dmg -= absorbed
        if dmg > 0:
            self.hp -= dmg
        self.hit_flash = 0.15
        self.shield_regen_timer = 0
        add_shake(6)
        spawn_explosion(self.pos, RED, count=8, speed=100, life=0.3, size=3)

    def update(self, dt, move_input, aim_input):
        # aim
        if aim_input.length() > DEADZONE:
            self.aim_dir = aim_input.normalize()

        # dash
        if self.dash_duration > 0:
            self.dash_duration -= dt
            self.pos += self.dash_dir * 600 * dt
            self.invincible = max(self.invincible, 0.05)
        else:
            # movement
            if move_input.length() > DEADZONE:
                self.vel = move_input.normalize() * self.speed
            else:
                self.vel *= 0.85
            self.pos += self.vel * dt

        # clamp
        self.pos.x = max(self.radius, min(WIDTH - self.radius, self.pos.x))
        self.pos.y = max(self.radius, min(HEIGHT - self.radius, self.pos.y))

        # timers
        self.fire_timer = max(0, self.fire_timer - dt)
        self.dash_cooldown = max(0, self.dash_cooldown - dt)
        self.invincible = max(0, self.invincible - dt)
        self.melee_cooldown = max(0, self.melee_cooldown - dt)
        self.melee_active = max(0, self.melee_active - dt)
        self.special_cooldown = max(0, self.special_cooldown - dt)
        self.hit_flash = max(0, self.hit_flash - dt)

        # shield regen
        self.shield_regen_timer += dt
        if self.shield_regen_timer >= self.shield_regen_delay and self.shield < self.max_shield:
            self.shield = min(self.max_shield, self.shield + dt * 1.0)

        # thruster particles
        if move_input.length() > DEADZONE:
            back = self.pos - move_input.normalize() * self.radius
            spawn_explosion(back, CYAN, count=1, speed=40, life=0.15, size=2)

    def dash(self, move_input):
        if self.dash_cooldown > 0:
            return
        direction = move_input if move_input.length() > DEADZONE else self.aim_dir
        self.dash_dir = direction.normalize()
        self.dash_duration = 0.15
        self.dash_cooldown = 1.0
        self.invincible = 0.2

    def fire(self, bullets):
        if self.fire_timer > 0:
            return
        w = WEAPONS[self.weapon_idx]
        self.fire_timer = w["fire_rate"]
        spread_deg = w["spread"]
        count = w["count"]

        base_angle = math.atan2(self.aim_dir.y, self.aim_dir.x)
        if count == 1:
            angles = [base_angle]
        else:
            angles = [base_angle + math.radians(spread_deg * (i / (count - 1) - 0.5) * 2) for i in range(count)]

        for a in angles:
            d = pygame.Vector2(math.cos(a), math.sin(a))
            spawn_pos = self.pos + d * (self.radius + 6)
            bullets.append(Bullet(spawn_pos, d, w))

    def melee(self, enemies):
        if self.melee_cooldown > 0:
            return
        self.melee_cooldown = 0.8
        self.melee_active = 0.15
        add_shake(3)
        # damage nearby enemies
        melee_range = 60
        for e in enemies:
            dist = (e.pos - self.pos).length()
            if dist < melee_range + e.radius:
                e.take_damage(3)
        # particles
        for i in range(12):
            a = i * (math.tau / 12)
            vel = pygame.Vector2(math.cos(a), math.sin(a)) * 150
            particles.append(Particle(self.pos, vel, CYAN, life=0.2, size=3))

    def special_nuke(self, enemies, pickups, wave):
        if self.special_cooldown > 0:
            return
        self.special_cooldown = self.special_max_cd
        add_shake(15)
        # kill/damage all enemies
        killed = []
        for e in enemies:
            e.hp = 0
            killed.append(e)
        for e in killed:
            self.score += e.score
            e.on_death(enemies, pickups, wave)
        enemies[:] = [e for e in enemies if e.hp > 0]
        # big visual
        for i in range(60):
            a = random.uniform(0, math.tau)
            spd = random.uniform(100, 500)
            vel = pygame.Vector2(math.cos(a) * spd, math.sin(a) * spd)
            particles.append(Particle(self.pos, vel, WHITE, life=random.uniform(0.3, 0.8), size=random.uniform(3, 8)))

    def use_bomb(self, enemies, enemy_bullets, pickups, wave):
        if self.bombs <= 0:
            return
        self.bombs -= 1
        add_shake(12)
        bomb_range = 250
        killed = []
        for e in enemies:
            dist = (e.pos - self.pos).length()
            if dist < bomb_range:
                e.hp = 0
                killed.append(e)
        for e in killed:
            self.score += e.score
            e.on_death(enemies, pickups, wave)
        enemies[:] = [e for e in enemies if e.hp > 0]
        enemy_bullets.clear()
        # visual
        for i in range(40):
            a = random.uniform(0, math.tau)
            spd = random.uniform(100, 400)
            vel = pygame.Vector2(math.cos(a) * spd, math.sin(a) * spd)
            particles.append(Particle(self.pos, vel, ORANGE, life=random.uniform(0.3, 0.7), size=random.uniform(3, 7)))

    def draw(self, surf):
        # invincibility blink
        if self.invincible > 0 and int(self.invincible * 20) % 2 == 0:
            return
        c = WHITE if self.hit_flash > 0 else CYAN
        # ship triangle pointing in aim direction
        angle = math.atan2(self.aim_dir.y, self.aim_dir.x)
        pts = []
        # nose
        pts.append((self.pos.x + math.cos(angle) * self.radius * 1.3,
                     self.pos.y + math.sin(angle) * self.radius * 1.3))
        # wings
        pts.append((self.pos.x + math.cos(angle + 2.4) * self.radius,
                     self.pos.y + math.sin(angle + 2.4) * self.radius))
        pts.append((self.pos.x + math.cos(angle - 2.4) * self.radius,
                     self.pos.y + math.sin(angle - 2.4) * self.radius))
        pygame.draw.polygon(surf, c, pts, 2)
        draw_glow(surf, self.pos, self.radius + 8, CYAN, 35)
        # melee ring
        if self.melee_active > 0:
            r = int(60 * (1 - self.melee_active / 0.15))
            alpha = int(150 * (self.melee_active / 0.15))
            ring_surf = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(ring_surf, (*CYAN, alpha), (r + 2, r + 2), r, 2)
            surf.blit(ring_surf, (int(self.pos.x - r - 2), int(self.pos.y - r - 2)))


# ── Spawn enemies ──
def spawn_edge():
    """Random position just outside screen."""
    side = random.randint(0, 3)
    margin = 40
    if side == 0:  # top
        return pygame.Vector2(random.uniform(0, WIDTH), -margin)
    elif side == 1:  # bottom
        return pygame.Vector2(random.uniform(0, WIDTH), HEIGHT + margin)
    elif side == 2:  # left
        return pygame.Vector2(-margin, random.uniform(0, HEIGHT))
    else:  # right
        return pygame.Vector2(WIDTH + margin, random.uniform(0, HEIGHT))


def spawn_wave(wave):
    """Create enemies for a wave."""
    count = wave * 3 + 2
    scale = 1 + (wave - 1) * 0.10  # HP scales 10% per wave
    enemies = []
    for _ in range(count):
        pos = spawn_edge()
        # pick enemy type based on wave
        choices = ["drifter"]
        if wave >= 2:
            choices.append("chaser")
        if wave >= 3:
            choices.append("shooter")
        if wave >= 5:
            choices.append("tank")
        if wave >= 7:
            choices.append("splitter")
        etype = random.choice(choices)
        if etype == "drifter":
            enemies.append(Drifter(pos, scale))
        elif etype == "chaser":
            enemies.append(Chaser(pos, scale))
        elif etype == "shooter":
            enemies.append(Shooter(pos, scale))
        elif etype == "tank":
            enemies.append(Tank(pos, scale))
        elif etype == "splitter":
            enemies.append(Splitter(pos, scale))
    return enemies


# ── HUD ──
def draw_hud(surf, player, wave, enemy_count):
    # Health bar — top left
    bx, by = 20, 20
    bar_w, bar_h = 200, 16
    # background
    pygame.draw.rect(surf, (40, 10, 10), (bx, by, bar_w, bar_h))
    # hp fill
    hp_frac = max(0, player.hp / player.max_hp)
    hp_color = GREEN if hp_frac > 0.5 else YELLOW if hp_frac > 0.25 else RED
    pygame.draw.rect(surf, hp_color, (bx, by, int(bar_w * hp_frac), bar_h))
    pygame.draw.rect(surf, WHITE, (bx, by, bar_w, bar_h), 1)
    txt = font_sm.render(f"HP {int(player.hp)}/{int(player.max_hp)}", True, WHITE)
    surf.blit(txt, (bx + bar_w + 8, by - 2))
    # shield bar
    by2 = by + bar_h + 4
    shield_frac = max(0, player.shield / player.max_shield)
    pygame.draw.rect(surf, (10, 10, 40), (bx, by2, bar_w, 8))
    pygame.draw.rect(surf, CYAN, (bx, by2, int(bar_w * shield_frac), 8))
    pygame.draw.rect(surf, CYAN, (bx, by2, bar_w, 8), 1)

    # Wave + enemy count — top right
    wave_txt = font_med.render(f"WAVE {wave}", True, WHITE)
    surf.blit(wave_txt, (WIDTH - wave_txt.get_width() - 20, 20))
    enemy_txt = font_sm.render(f"Enemies: {enemy_count}", True, WHITE)
    surf.blit(enemy_txt, (WIDTH - enemy_txt.get_width() - 20, 55))

    # Weapon — bottom left
    w = WEAPONS[player.weapon_idx]
    wpn_txt = font_med.render(w["name"], True, w["color"])
    surf.blit(wpn_txt, (20, HEIGHT - 50))
    # cooldown indicators
    if player.dash_cooldown > 0:
        cd_txt = font_sm.render(f"DASH {player.dash_cooldown:.1f}s", True, DIM_WHITE)
    else:
        cd_txt = font_sm.render("DASH READY", True, CYAN)
    surf.blit(cd_txt, (20, HEIGHT - 75))
    if player.special_cooldown > 0:
        sp_txt = font_sm.render(f"NUKE {player.special_cooldown:.0f}s", True, DIM_WHITE)
    else:
        sp_txt = font_sm.render("NUKE READY", True, MAGENTA)
    surf.blit(sp_txt, (160, HEIGHT - 75))

    # Score + bombs — bottom right
    score_txt = font_med.render(f"SCORE: {player.score}", True, WHITE)
    surf.blit(score_txt, (WIDTH - score_txt.get_width() - 20, HEIGHT - 50))
    bomb_txt = font_sm.render(f"BOMBS: {player.bombs}", True, ORANGE)
    surf.blit(bomb_txt, (WIDTH - bomb_txt.get_width() - 20, HEIGHT - 75))


# ── Title Screen ──
def show_title():
    waiting = True
    pulse = 0
    while waiting:
        dt = clock.tick(FPS) / 1000
        pulse += dt * 3
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN or event.key == pygame.K_SPACE:
                    waiting = False
                if event.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit()
                if event.key in (pygame.K_F11, pygame.K_f):
                    toggle_fullscreen()
            if event.type == pygame.JOYBUTTONDOWN:
                if event.button == BTN_A:
                    waiting = False
                if event.button == BTN_Y:
                    toggle_fullscreen()

        screen.fill(BLACK)
        draw_stars(screen, 0, 0)

        # Title
        title_txt = font_huge.render("SPACE SURVIVOR", True, CYAN)
        tx = WIDTH // 2 - title_txt.get_width() // 2
        ty = HEIGHT // 3 - title_txt.get_height() // 2
        # glow
        draw_glow(screen, pygame.Vector2(WIDTH // 2, ty + title_txt.get_height() // 2), 80, CYAN, 20)
        screen.blit(title_txt, (tx, ty))

        # Subtitle
        alpha = int(128 + 127 * math.sin(pulse))
        sub_surf = font_med.render("PRESS A TO START", True, WHITE)
        sub_alpha = pygame.Surface(sub_surf.get_size(), pygame.SRCALPHA)
        sub_alpha.fill((255, 255, 255, alpha))
        sub_surf.blit(sub_alpha, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        screen.blit(sub_surf, (WIDTH // 2 - sub_surf.get_width() // 2, HEIGHT // 2 + 40))

        # Controls
        controls = [
            "Left Stick: Move    Right Stick: Aim",
            "RT: Shoot    LT: Dash    LB/RB: Weapons",
            "X: Nuke    B: Bomb    L3: Melee",
            "Y: Fullscreen    A: Start",
        ]
        for i, line in enumerate(controls):
            t = font_sm.render(line, True, DIM_WHITE)
            screen.blit(t, (WIDTH // 2 - t.get_width() // 2, HEIGHT // 2 + 100 + i * 28))

        # scale to display
        if fullscreen:
            dw, dh = display.get_size()
            scaled = pygame.transform.scale(screen, (dw, dh))
            display.blit(scaled, (0, 0))
        else:
            display.blit(screen, (0, 0))
        pygame.display.flip()


# ── Game Over Screen ──
def show_game_over(score, wave):
    waiting = True
    pulse = 0
    while waiting:
        dt = clock.tick(FPS) / 1000
        pulse += dt * 3
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN or event.key == pygame.K_SPACE:
                    waiting = False
                if event.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit()
                if event.key in (pygame.K_F11, pygame.K_f):
                    toggle_fullscreen()
            if event.type == pygame.JOYBUTTONDOWN:
                if event.button == BTN_A:
                    waiting = False
                if event.button == BTN_Y:
                    toggle_fullscreen()

        screen.fill(BLACK)
        draw_stars(screen, 0, 0)

        go_txt = font_huge.render("GAME OVER", True, RED)
        screen.blit(go_txt, (WIDTH // 2 - go_txt.get_width() // 2, HEIGHT // 3 - 30))

        score_txt = font_big.render(f"SCORE: {score}", True, WHITE)
        screen.blit(score_txt, (WIDTH // 2 - score_txt.get_width() // 2, HEIGHT // 2))

        wave_txt = font_med.render(f"Reached Wave {wave}", True, DIM_WHITE)
        screen.blit(wave_txt, (WIDTH // 2 - wave_txt.get_width() // 2, HEIGHT // 2 + 60))

        alpha = int(128 + 127 * math.sin(pulse))
        retry_surf = font_med.render("PRESS A TO RETRY", True, WHITE)
        retry_alpha = pygame.Surface(retry_surf.get_size(), pygame.SRCALPHA)
        retry_alpha.fill((255, 255, 255, alpha))
        retry_surf.blit(retry_alpha, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        screen.blit(retry_surf, (WIDTH // 2 - retry_surf.get_width() // 2, HEIGHT // 2 + 120))

        if fullscreen:
            dw, dh = display.get_size()
            scaled = pygame.transform.scale(screen, (dw, dh))
            display.blit(scaled, (0, 0))
        else:
            display.blit(screen, (0, 0))
        pygame.display.flip()


# ── Main Game Loop ──
def play_game():
    global particles, shake_amount

    player = Player()
    bullets = []
    enemy_bullets = []
    enemies = []
    pickups = []
    particles = []
    shake_amount = 0

    wave = 0
    wave_timer = 0  # countdown between waves
    wave_announce = 0  # display timer
    wave_text = ""
    spawning_wave = True  # start first wave immediately
    rt_was_pressed = False
    lt_was_pressed = False

    # keyboard state for fallback
    mouse_shooting = False

    running = True
    while running:
        dt = clock.tick(FPS) / 1000
        dt = min(dt, 0.05)  # cap delta

        # ── Input ──
        move_input = pygame.Vector2(0, 0)
        aim_input = pygame.Vector2(0, 0)
        shoot_pressed = False
        dash_pressed = False

        # controller
        if joystick:
            move_input = stick(AXIS_LX, AXIS_LY)
            aim_input = stick(AXIS_RX, AXIS_RY)
            rt_val = trigger(AXIS_RT)
            lt_val = trigger(AXIS_LT)
            shoot_pressed = rt_val > TRIGGER_THRESHOLD
            dash_now = lt_val > TRIGGER_THRESHOLD
            if dash_now and not lt_was_pressed:
                dash_pressed = True
            lt_was_pressed = dash_now

        # keyboard fallback
        keys = pygame.key.get_pressed()
        if keys[pygame.K_w]:
            move_input.y -= 1
        if keys[pygame.K_s]:
            move_input.y += 1
        if keys[pygame.K_a]:
            move_input.x -= 1
        if keys[pygame.K_d]:
            move_input.x += 1
        if move_input.length() > 1:
            move_input = move_input.normalize()
        if keys[pygame.K_SPACE]:
            dash_pressed = True

        # mouse aim fallback (keyboard mode)
        if not joystick:
            mx, my = pygame.mouse.get_pos()
            # account for fullscreen scaling
            if fullscreen:
                dw, dh = display.get_size()
                mx = mx * WIDTH / dw
                my = my * HEIGHT / dh
            aim_vec = pygame.Vector2(mx, my) - player.pos
            if aim_vec.length() > 0:
                aim_input = aim_vec.normalize()
            mouse_btns = pygame.mouse.get_pressed()
            if mouse_btns[0]:
                shoot_pressed = True

        # ── Events ──
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return  # back to title
                if event.key in (pygame.K_F11, pygame.K_f):
                    toggle_fullscreen()
                if event.key == pygame.K_1:
                    player.weapon_idx = 0
                if event.key == pygame.K_2:
                    player.weapon_idx = 1
                if event.key == pygame.K_3:
                    player.weapon_idx = 2
                if event.key == pygame.K_4:
                    player.weapon_idx = 3
                if event.key == pygame.K_e:
                    player.melee(enemies)
                if event.key == pygame.K_q:
                    player.special_nuke(enemies, pickups, wave)
                if event.key == pygame.K_r:
                    player.use_bomb(enemies, enemy_bullets, pickups, wave)
            if event.type == pygame.JOYBUTTONDOWN:
                if event.button == BTN_Y:
                    toggle_fullscreen()
                if event.button == BTN_LB:
                    player.weapon_idx = (player.weapon_idx - 1) % len(WEAPONS)
                if event.button == BTN_RB:
                    player.weapon_idx = (player.weapon_idx + 1) % len(WEAPONS)
                if event.button == BTN_L3:
                    player.melee(enemies)
                if event.button == BTN_X:
                    player.special_nuke(enemies, pickups, wave)
                if event.button == BTN_B:
                    player.use_bomb(enemies, enemy_bullets, pickups, wave)

        # ── Actions ──
        if shoot_pressed:
            player.fire(bullets)
        if dash_pressed:
            player.dash(move_input)

        # ── Wave logic ──
        if spawning_wave:
            wave += 1
            wave_text = f"WAVE {wave}"
            wave_announce = 2.5
            wave_timer = 3.0  # delay before enemies appear
            spawning_wave = False

        if wave_timer > 0:
            wave_timer -= dt
            if wave_timer <= 0:
                new_enemies = spawn_wave(wave)
                enemies.extend(new_enemies)
                # bonus pickup every 5 waves
                if wave % 5 == 0:
                    pickups.append(Pickup(pygame.Vector2(WIDTH / 2, HEIGHT / 2), "weapon_up"))
                    pickups.append(Pickup(pygame.Vector2(WIDTH / 2 + 40, HEIGHT / 2), "health"))

        if wave_announce > 0:
            wave_announce -= dt

        # check if wave cleared
        if len(enemies) == 0 and wave_timer <= 0 and wave > 0:
            spawning_wave = True

        # ── Update ──
        player.update(dt, move_input, aim_input)

        # bullets
        bullets = [b for b in bullets if b.update(dt)]
        enemy_bullets = [b for b in enemy_bullets if b.update(dt)]

        # enemies
        for e in enemies:
            e.update(dt, player.pos, enemies, enemy_bullets)

        # particles
        particles = [p for p in particles if p.update(dt)]

        # pickups
        pickups = [p for p in pickups if p.update(dt)]

        # ── Collision: player bullets vs enemies ──
        new_bullets = []
        for b in bullets:
            hit = False
            for e in enemies:
                dist = (b.pos - e.pos).length()
                if dist < e.radius + b.size:
                    killed = e.take_damage(b.damage)
                    if b.btype == "rocket":
                        # AOE
                        for e2 in enemies:
                            if e2 is not e and (b.pos - e2.pos).length() < b.aoe:
                                e2.take_damage(b.damage * 0.5)
                        spawn_explosion(b.pos, ORANGE, count=25, speed=200, life=0.4, size=5)
                        add_shake(5)
                    hit = True
                    break
            if not hit:
                new_bullets.append(b)
        bullets = new_bullets

        # remove dead enemies, process deaths
        alive = []
        for e in enemies:
            if e.hp <= 0:
                player.score += e.score
                e.on_death(enemies, pickups, wave)
            else:
                alive.append(e)
        enemies = alive

        # ── Collision: enemies vs player ──
        for e in enemies:
            dist = (e.pos - player.pos).length()
            if dist < e.radius + player.radius:
                player.take_damage(1)
                # push enemy back
                if dist > 0:
                    push = (e.pos - player.pos).normalize() * 100
                    e.pos += push * dt * 5

        # ── Collision: enemy bullets vs player ──
        new_ebullets = []
        for b in enemy_bullets:
            dist = (b.pos - player.pos).length()
            if dist < player.radius + b.size:
                player.take_damage(b.damage)
            else:
                new_ebullets.append(b)
        enemy_bullets = new_ebullets

        # ── Collision: pickups vs player ──
        new_pickups = []
        for p in pickups:
            dist = (p.pos - player.pos).length()
            if dist < player.radius + p.radius:
                if p.ptype == "health":
                    player.hp = min(player.max_hp, player.hp + 3)
                    spawn_explosion(p.pos, GREEN, count=10, speed=80, life=0.3, size=3)
                elif p.ptype == "bomb":
                    player.bombs += 1
                    spawn_explosion(p.pos, ORANGE, count=10, speed=80, life=0.3, size=3)
                elif p.ptype == "weapon_up":
                    # cycle to next weapon
                    player.weapon_idx = (player.weapon_idx + 1) % len(WEAPONS)
                    spawn_explosion(p.pos, CYAN, count=10, speed=80, life=0.3, size=3)
            else:
                new_pickups.append(p)
        pickups = new_pickups

        # ── Death check ──
        if player.hp <= 0:
            # death explosion
            spawn_explosion(player.pos, CYAN, count=40, speed=250, life=0.6, size=6)
            spawn_explosion(player.pos, WHITE, count=20, speed=150, life=0.8, size=4)
            # render death particles briefly
            for _ in range(30):
                screen.fill(BLACK)
                draw_stars(screen, 0, 0)
                particles = [p for p in particles if p.update(1 / 60)]
                for p in particles:
                    p.draw(screen)
                if fullscreen:
                    dw, dh = display.get_size()
                    display.blit(pygame.transform.scale(screen, (dw, dh)), (0, 0))
                else:
                    display.blit(screen, (0, 0))
                pygame.display.flip()
                clock.tick(FPS)
            show_game_over(player.score, wave)
            return

        # ── Screen shake ──
        shake_offset = pygame.Vector2(0, 0)
        if shake_amount > 0.5:
            shake_offset.x = random.uniform(-shake_amount, shake_amount)
            shake_offset.y = random.uniform(-shake_amount, shake_amount)
            shake_amount *= shake_decay

        # ── Draw ──
        screen.fill(BLACK)
        draw_stars(screen, player.vel.x * dt, player.vel.y * dt)

        # pickups
        for p in pickups:
            p.draw(screen)

        # enemies
        for e in enemies:
            e.draw(screen)

        # enemy bullets
        for b in enemy_bullets:
            b.draw(screen)

        # player bullets
        for b in bullets:
            b.draw(screen)

        # particles
        for p in particles:
            p.draw(screen)

        # player
        player.draw(screen)

        # HUD
        draw_hud(screen, player, wave, len(enemies))

        # wave announcement
        if wave_announce > 0:
            alpha = min(255, int(wave_announce * 200))
            wtxt = font_huge.render(wave_text, True, WHITE)
            wa_surf = pygame.Surface(wtxt.get_size(), pygame.SRCALPHA)
            wa_surf.blit(wtxt, (0, 0))
            wa_surf.fill((255, 255, 255, alpha), special_flags=pygame.BLEND_RGBA_MULT)
            screen.blit(wa_surf, (WIDTH // 2 - wtxt.get_width() // 2, HEIGHT // 2 - wtxt.get_height() // 2 - 40))

        # blit with shake
        if fullscreen:
            dw, dh = display.get_size()
            scaled = pygame.transform.scale(screen, (dw, dh))
            display.blit(scaled, (int(shake_offset.x), int(shake_offset.y)))
        else:
            display.blit(screen, (int(shake_offset.x), int(shake_offset.y)))
        pygame.display.flip()


# ── Entry Point ──
while True:
    show_title()
    play_game()
