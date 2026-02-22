import math
import random
import sys

import pygame
import pymunk
from pymunk import Vec2d


WIDTH = 1280
HEIGHT = 720
GROUND_Y = HEIGHT - 80
FPS = 60


def clamp(value, low, high):
    return max(low, min(high, value))


class Fighter:
    def __init__(self, space, x, color, group_id):
        self.space = space
        self.color = color
        self.group_id = group_id
        self.max_health = 100
        self.health = self.max_health
        self.attack_cooldown = 0.0
        self.move_force = 28000
        self.jump_impulse = 26000
        self.parts = {}
        self.part_bodies = {}
        self.shapes = []
        self.joints = []
        self.links = []
        self._build(x)

    def _new_part(self, name, pos, radius, mass, friction=0.9):
        moment = pymunk.moment_for_circle(mass, 0, radius)
        body = pymunk.Body(mass, moment)
        body.position = pos
        shape = pymunk.Circle(body, radius)
        shape.friction = friction
        shape.elasticity = 0.15
        shape.filter = pymunk.ShapeFilter(group=self.group_id)
        shape.collision_type = 1
        shape.part_name = name
        self.space.add(body, shape)
        self.parts[name] = shape
        self.part_bodies[name] = body
        self.shapes.append(shape)

    def _add_spring(self, a_name, b_name, rest_len, stiffness=1600, damping=130):
        a = self.part_bodies[a_name]
        b = self.part_bodies[b_name]
        spring = pymunk.DampedSpring(a, b, (0, 0), (0, 0), rest_len, stiffness, damping)
        self.space.add(spring)
        self.joints.append(spring)
        self.links.append((a_name, b_name))

    def _build(self, x):
        base = Vec2d(x, GROUND_Y - 170)
        self._new_part("torso", base, 22, 2.8, friction=1.2)
        self._new_part("head", base + (0, -45), 18, 1.8)
        self._new_part("left_hand", base + (-42, -14), 14, 1.0)
        self._new_part("right_hand", base + (42, -14), 14, 1.0)
        self._new_part("left_foot", base + (-24, 60), 16, 1.7, friction=1.6)
        self._new_part("right_foot", base + (24, 60), 16, 1.7, friction=1.6)

        self._add_spring("torso", "head", 46)
        self._add_spring("torso", "left_hand", 46)
        self._add_spring("torso", "right_hand", 46)
        self._add_spring("torso", "left_foot", 62)
        self._add_spring("torso", "right_foot", 62)
        self._add_spring("left_hand", "right_hand", 84, stiffness=1200)
        self._add_spring("left_foot", "right_foot", 50, stiffness=1000)
        self._add_spring("head", "left_hand", 54, stiffness=900, damping=100)
        self._add_spring("head", "right_hand", 54, stiffness=900, damping=100)

    @property
    def torso(self):
        return self.parts["torso"]

    @property
    def head(self):
        return self.parts["head"]

    def on_ground(self):
        left_foot = self.part_bodies["left_foot"]
        right_foot = self.part_bodies["right_foot"]
        return left_foot.position.y >= GROUND_Y - 20 or right_foot.position.y >= GROUND_Y - 20

    def move(self, direction):
        if direction == 0:
            return
        force = Vec2d(direction * self.move_force, 0)
        self.part_bodies["torso"].apply_force_at_local_point(force, (0, 0))
        self.part_bodies["left_foot"].apply_force_at_local_point(force * 0.8, (0, 0))
        self.part_bodies["right_foot"].apply_force_at_local_point(force * 0.8, (0, 0))

    def jump(self):
        if not self.on_ground():
            return
        impulse = Vec2d(0, -self.jump_impulse)
        self.part_bodies["torso"].apply_impulse_at_local_point(impulse, (0, 0))
        self.part_bodies["left_foot"].apply_impulse_at_local_point(impulse * 0.5, (0, 0))
        self.part_bodies["right_foot"].apply_impulse_at_local_point(impulse * 0.5, (0, 0))

    def attack(self, facing):
        if self.attack_cooldown > 0:
            return
        self.attack_cooldown = 0.35
        hand_key = "right_hand" if facing >= 0 else "left_hand"
        hand = self.part_bodies[hand_key]
        torso = self.part_bodies["torso"]
        hand.apply_impulse_at_local_point((facing * 13000, -1400), (0, 0))
        torso.apply_impulse_at_local_point((-facing * 4500, 0), (0, 0))

    def update(self, dt):
        self.attack_cooldown = max(0.0, self.attack_cooldown - dt)

    def constrain_arena(self):
        for body in self.part_bodies.values():
            px = clamp(body.position.x, 30, WIDTH - 30)
            py = min(body.position.y, HEIGHT + 180)
            body.position = Vec2d(px, py)

    def destroy(self):
        for joint in self.joints:
            if joint in self.space.constraints:
                self.space.remove(joint)
        for shape in self.shapes:
            body = shape.body
            if shape in self.space.shapes and body in self.space.bodies:
                self.space.remove(shape, body)


class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Ragdoll Hit - Pygame")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("consolas", 26)
        self.big_font = pygame.font.SysFont("consolas", 54, bold=True)
        self.space = pymunk.Space()
        self.space.gravity = (0, 1500)
        self.round_over = False
        self.winner_text = ""
        self.last_hit = {}
        self._create_arena()
        self.reset_fighters()

    def _create_arena(self):
        static = self.space.static_body
        ground = pymunk.Segment(static, (0, GROUND_Y), (WIDTH, GROUND_Y), 8)
        left_wall = pymunk.Segment(static, (0, 0), (0, HEIGHT), 8)
        right_wall = pymunk.Segment(static, (WIDTH, 0), (WIDTH, HEIGHT), 8)
        for shape in (ground, left_wall, right_wall):
            shape.friction = 1.3
            shape.elasticity = 0.0
        self.space.add(ground, left_wall, right_wall)

    def reset_fighters(self):
        if hasattr(self, "p1"):
            self.p1.destroy()
            self.p2.destroy()
        self.p1 = Fighter(self.space, 350, (66, 196, 255), group_id=1)
        self.p2 = Fighter(self.space, 930, (255, 92, 92), group_id=2)
        self.round_over = False
        self.winner_text = ""
        self.last_hit = {}

    def ai_step(self):
        dx = self.p1.torso.body.position.x - self.p2.torso.body.position.x
        direction = 0
        if abs(dx) > 95:
            direction = 1 if dx > 0 else -1
        self.p2.move(direction * 0.8)

        facing = 1 if dx > 0 else -1
        if abs(dx) < 230 and random.random() < 0.07:
            self.p2.attack(facing)
        if abs(dx) > 180 and random.random() < 0.012:
            self.p2.jump()

    def check_hits(self, attacker, defender, now_s):
        for hand_name in ("left_hand", "right_hand"):
            hand = attacker.parts[hand_name]
            head = defender.head
            dist = hand.body.position.get_distance(head.body.position)
            reach = hand.radius + head.radius + 10
            if dist > reach:
                continue

            relative_speed = (hand.body.velocity - head.body.velocity).length
            key = (id(attacker), id(defender), hand_name)
            if relative_speed < 160:
                continue
            if now_s - self.last_hit.get(key, 0.0) < 0.24:
                continue

            self.last_hit[key] = now_s
            damage = int(clamp(relative_speed / 60, 4, 16))
            defender.health = clamp(defender.health - damage, 0, defender.max_health)
            knock = defender.torso.body.position - attacker.torso.body.position
            if knock.length < 1:
                knock = Vec2d(1, -0.2)
            knock = knock.normalized() * (damage * 220) + Vec2d(0, -900)
            defender.torso.body.apply_impulse_at_world_point(knock, defender.torso.body.position)

    def check_round_end(self):
        if self.p1.health <= 0 or self.p1.head.body.position.y > HEIGHT + 120:
            self.round_over = True
            self.winner_text = "Red Wins"
        if self.p2.health <= 0 or self.p2.head.body.position.y > HEIGHT + 120:
            self.round_over = True
            self.winner_text = "Blue Wins"

    def draw_fighter(self, fighter):
        for a_name, b_name in fighter.links:
            a = fighter.part_bodies[a_name].position
            b = fighter.part_bodies[b_name].position
            pygame.draw.line(self.screen, fighter.color, (int(a.x), int(a.y)), (int(b.x), int(b.y)), 5)

        for name in ("left_foot", "right_foot", "torso", "left_hand", "right_hand", "head"):
            shape = fighter.parts[name]
            p = shape.body.position
            radius = int(shape.radius)
            pygame.draw.circle(self.screen, fighter.color, (int(p.x), int(p.y)), radius)
            pygame.draw.circle(self.screen, (24, 24, 24), (int(p.x), int(p.y)), radius, 2)

    def draw_ui(self):
        pygame.draw.rect(self.screen, (34, 46, 54), (40, 30, 430, 28), border_radius=6)
        pygame.draw.rect(self.screen, (55, 145, 210), (40, 30, int(430 * self.p1.health / self.p1.max_health), 28), border_radius=6)
        pygame.draw.rect(self.screen, (34, 46, 54), (WIDTH - 470, 30, 430, 28), border_radius=6)
        pygame.draw.rect(
            self.screen,
            (210, 70, 70),
            (WIDTH - 470 + int(430 * (1 - self.p2.health / self.p2.max_health)), 30, int(430 * self.p2.health / self.p2.max_health), 28),
            border_radius=6,
        )

        controls = "Blue: A/D move, W jump, SPACE hit | Red AI | R restart round"
        txt = self.font.render(controls, True, (230, 230, 230))
        self.screen.blit(txt, (40, HEIGHT - 44))

        if self.round_over:
            overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 120))
            self.screen.blit(overlay, (0, 0))
            winner = self.big_font.render(self.winner_text, True, (255, 255, 255))
            prompt = self.font.render("Press R to play again", True, (245, 245, 245))
            self.screen.blit(winner, winner.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 22)))
            self.screen.blit(prompt, prompt.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 28)))

    def draw_background(self):
        self.screen.fill((12, 16, 28))
        pygame.draw.rect(self.screen, (23, 30, 44), (0, GROUND_Y, WIDTH, HEIGHT - GROUND_Y))
        for x in range(0, WIDTH, 80):
            pygame.draw.line(self.screen, (28, 36, 52), (x, GROUND_Y), (x + 40, HEIGHT), 2)

    def run(self):
        while True:
            dt = self.clock.tick(FPS) / 1000.0
            now_s = pygame.time.get_ticks() / 1000.0

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit(0)
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_r:
                        self.reset_fighters()
                    if not self.round_over:
                        if event.key == pygame.K_w:
                            self.p1.jump()
                        if event.key == pygame.K_SPACE:
                            facing = 1 if self.p2.torso.body.position.x > self.p1.torso.body.position.x else -1
                            self.p1.attack(facing)

            keys = pygame.key.get_pressed()
            if not self.round_over:
                move = 0
                if keys[pygame.K_a]:
                    move -= 1
                if keys[pygame.K_d]:
                    move += 1
                self.p1.move(move)
                self.ai_step()
                self.p1.update(dt)
                self.p2.update(dt)

                step_dt = 1.0 / FPS
                for _ in range(2):
                    self.space.step(step_dt / 2.0)

                self.p1.constrain_arena()
                self.p2.constrain_arena()
                self.check_hits(self.p1, self.p2, now_s)
                self.check_hits(self.p2, self.p1, now_s)
                self.check_round_end()

            self.draw_background()
            self.draw_fighter(self.p1)
            self.draw_fighter(self.p2)
            self.draw_ui()
            pygame.display.flip()


if __name__ == "__main__":
    Game().run()
