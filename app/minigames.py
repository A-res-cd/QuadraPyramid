from bisect import bisect_right
from math import sin
from random import shuffle

from animation import Animation
from item import render_formula_line
from player import get_frame
from settings import WINDOW_HEIGHT, WINDOW_WIDTH, pygame
from support import load_image

def draw_puzzle_label(screen, label, center):
    text_rect = label.get_rect(center=center)
    panel_rect = text_rect.inflate(16, 8)
    pygame.draw.rect(screen, "#29170F", panel_rect)
    pygame.draw.rect(screen, "#B27638", panel_rect, 2)
    screen.blit(label, text_rect)


def create_minigame_order(minigame_ids, level_count=8):
    available = list(dict.fromkeys(minigame_ids))
    if not available:
        raise ValueError("Add at least one minigame.")

    order = []

    while len(order) < level_count:
        batch = available.copy()
        shuffle(batch)

        # Avoid playing the same game twice across two batches.
        if order and len(batch) > 1 and batch[0] == order[-1]:
            batch[0], batch[1] = batch[1], batch[0]

        order.extend(batch)

    return order[:level_count]

class SceneMinigame:
    def __init__(self, minigame, on_complete, *, on_back=None, dialogue=None, exit_sfx=None):
        self.minigame = minigame
        self.on_complete = on_complete
        self.on_back = on_back
        self.dialogue = dialogue
        self.exit_sfx = exit_sfx
        self.finished = False

    @property
    def dialogue_active(self):
        return self.dialogue is not None and self.dialogue.active

    @property
    def player(self):
        return self.minigame.player

    @property
    def debug_collision(self):
        return getattr(self.minigame, "debug_collision", False)

    @property
    def blocks_hud(self):
        return getattr(self.minigame, "puzzle_open", False)

    @property
    def checkpoint_position(self):
        return self.minigame.checkpoint_position

    def spawn_at(self, position):
        self.minigame.spawn_at(position)

    def handle_events(self, events):
        if self.dialogue_active:
            self.dialogue.handle_events(events)
        elif not self.finished:
            self.minigame.handle_events(events)

    def update(self, dt):
        if self.finished:
            return

        if self.dialogue_active:
            self.dialogue.update(dt)
            return

        self.minigame.update(dt)

        if self.minigame.completed:
            self.finished = True
            if self.exit_sfx is not None:
                self.exit_sfx.play()
            self.on_complete()  # Start the fade to the burial room.
        elif (
            self.on_back is not None
            and getattr(self.minigame, "hitbox", self.player.hitbox).left <= 0
            and self.player.direction.x < 0
        ):
            self.finished = True
            self.on_back()

    def draw(self, screen):
        self.minigame.draw(screen)
        if self.dialogue_active:
            self.dialogue.draw(screen)

class ExitDoor:
    def __init__(self, image, midbottom):
        self.image = image
        self.rect = image.get_rect(midbottom=midbottom)
        self.interaction_rect = self.rect.inflate(28, 36)
        self.prompt = pygame.font.Font(None, 26).render("Press E to enter", True, "white")

    def is_near(self, hitbox):
        return hitbox.colliderect(self.interaction_rect)

    def draw(self, screen, offset_x, *, show_prompt):
        rect = self.rect.move(-offset_x, 0)
        screen.blit(self.image, rect)
        if show_prompt:
            prompt_rect = self.prompt.get_rect(midbottom=(rect.centerx, rect.top - 8))
            screen.blit(self.prompt, prompt_rect)

class LavaCross:
    debug_collision = True
    BURN_FRAME_ENDS = (0.11, 0.24, 0.41, 0.57, 0.80, 1.43)

    def __init__(self, room_data, player, *, on_burn_finished):
        self.player = player
        self.on_burn_finished = on_burn_finished
        self.background = load_image(room_data["background"])
        self.lava_image = load_image("props", "lava-crossing", "lava-surface.png")
        self.lava_y = room_data["lava_y"]
        self.checkpoint_position = tuple(room_data["spawn"])
        self.completed = False
        self.platforms = []
        self.moving_platforms = []
        self.elapsed = 0.0
        self.camera_x = 0
        self.player_scale = room_data.get("player_scale", 1.0)
        self.player_images = {}
        self.burn_time = None
        burn_sheet = load_image("character", "player", "player-lava-death.png")
        burn_count = len(self.BURN_FRAME_ENDS)
        self.burn_frames = [
            get_frame(burn_sheet, column, 0, columns=burn_count, rows=1)
            for column in range(burn_count)
        ]
        first_burn_frame = self.burn_frames[0]
        self.burn_padding = first_burn_frame.get_height() - first_burn_frame.get_bounding_rect().bottom
        self.hitbox = pygame.FRect(
            0, 0,
            round(player.hitbox.width * self.player_scale),
            round(player.hitbox.height * self.player_scale),
        )

        # Match the height and duration of the player's regular jump.
        self.gravity = 8 * player.jump_height / player.jump_duration ** 2
        self.jump_velocity = -4 * player.jump_height / player.jump_duration

        for kind, positions in room_data["platform_positions"].items():
            moving = kind in ("moving_platform", "horizontal_platform")
            filename = "lava-moving-platform.png" if moving else f"lava-{kind.replace('_', '-')}.png"
            image = load_image("props", "lava-crossing", filename)
            if moving:
                image = pygame.transform.smoothscale_by(image, room_data.get("platform_scale", 1.0))
            elif kind == "exit_bank":
                width = room_data.get("exit_bank_width", image.get_width())
                image = pygame.transform.smoothscale(image, (width, image.get_height()))

            for position in positions:
                rect = image.get_frect(topleft=position)
                self.platforms.append((image, rect))
                if moving:
                    self.moving_platforms.append((rect, rect.topleft, kind == "horizontal_platform"))
                elif kind == "exit_bank":
                    self.exit_bank = rect

        self.exit_door = ExitDoor(
            load_image("props", "lava-crossing", "lava-exit-door.png"),
            (round(self.exit_bank.right) - 82, round(self.exit_bank.top)),
        )

    def spawn_at(self, position):
        self.player.spawn_at(position)
        self.hitbox.midbottom = position
        self.burn_time = None
        self.velocity_y = 0.0
        self.air_time = 0.0
        self.jump_requested = False
        feet = self.hitbox
        self.ground = next(
            (
                rect for _, rect in self.platforms
                if abs(feet.bottom - rect.top) < 0.01
                and feet.right > rect.left and feet.left < rect.right
            ),
            None,
        )
        self.update_camera()

    def respawn(self):
        if self.player.health == 0:
            self.player.health = self.player.max_health
        self.spawn_at(self.checkpoint_position)

    def handle_events(self, events):
        if self.burn_time is not None:
            return
        for event in events:
            if event.type != pygame.KEYDOWN:
                continue
            if event.key == pygame.K_e and self.can_enter_burial():
                self.completed = True
                return
            if event.key == pygame.K_SPACE:
                self.jump_requested = True

    def can_enter_burial(self):
        return self.ground is self.exit_bank and self.exit_door.is_near(self.hitbox)

    def update(self, dt):
        if self.completed:
            return
        if self.burn_time is not None:
            duration = self.BURN_FRAME_ENDS[-1]
            if self.burn_time < duration:
                self.burn_time = min(self.burn_time + dt, duration)
                if self.burn_time >= duration:
                    self.on_burn_finished()
            return

        dt = min(dt, 1 / 30)
        self.elapsed += dt
        player = self.player
        feet = self.hitbox

        for index, (platform, origin, horizontal) in enumerate(self.moving_platforms):
            previous_x, previous_y = platform.topleft
            wave = sin(self.elapsed * 1.8) * (-1 if index % 2 else 1)
            if horizontal:
                platform.x = origin[0] + 20 * wave
            else:
                platform.y = origin[1] + 12 * wave
            if self.ground is platform:
                feet.move_ip(platform.x - previous_x, platform.y - previous_y)

        keys = pygame.key.get_pressed()
        player.direction.x = int(keys[pygame.K_d]) - int(keys[pygame.K_a])
        player.direction.y = 0
        feet.x += player.direction.x * player.speed * dt
        feet.left = max(0, min(feet.left, self.background.get_width() - feet.width))

        if self.ground is not None:
            if self.jump_requested:
                self.ground = None
                self.velocity_y = self.jump_velocity
                player.play_jump_sound()
            elif feet.right <= self.ground.left or feet.left >= self.ground.right:
                self.ground = None
        self.jump_requested = False

        if self.ground is None:
            self.fall(dt)
        else:
            self.air_time = 0.0
            self.velocity_y = 0.0

        if self.ground is not None:
            player.animate(dt)
        elif feet.bottom >= self.lava_y:
            player.take_damage()
            feet.bottom = self.lava_y
            self.burn_time = 0.0
        else:
            if player.direction.x:
                player.facing = 1 if player.direction.x > 0 else 3
            frames = player.jump_left if player.facing == 3 else player.jump_animation
            progress = self.air_time / player.jump_duration
            frame = min(int(progress * len(frames)), len(frames) - 1)
            player.image = frames[frame]

        player.hitbox.midbottom = feet.midbottom
        player.rect.midbottom = (feet.centerx, feet.bottom + 7)
        self.update_camera()

    def fall(self, dt):
        feet = self.hitbox
        previous_bottom = feet.bottom
        feet.y += self.velocity_y * dt + 0.5 * self.gravity * dt ** 2
        self.velocity_y += self.gravity * dt
        self.air_time += dt

        if self.velocity_y < 0:
            return

        landing = min(
            (
                rect for _, rect in self.platforms
                if previous_bottom <= rect.top <= feet.bottom
                and feet.right > rect.left and feet.left < rect.right
            ),
            key=lambda rect: rect.top,
            default=None,
        )
        if landing is not None:
            feet.bottom = landing.top
            self.ground = landing
            self.velocity_y = 0.0
            self.air_time = 0.0

    def update_camera(self):
        max_x = max(0, self.background.get_width() - WINDOW_WIDTH)
        target_x = self.hitbox.centerx - WINDOW_WIDTH * 0.42
        self.camera_x = max(0, min(target_x, max_x))

    def draw(self, screen):
        offset_x = round(self.camera_x)

        screen.blit(self.background, (-offset_x, 0))
        screen.blit(self.lava_image, (-offset_x, self.lava_y))

        for image, rect in self.platforms:
            screen.blit(image, rect.move(-offset_x, 0))

        self.exit_door.draw(screen, offset_x, show_prompt=self.can_enter_burial())

        if self.burn_time is None:
            frame = self.player.image
            sprite_padding = 7
        else:
            index = bisect_right(self.BURN_FRAME_ENDS, self.burn_time)
            frame = self.burn_frames[min(index, len(self.burn_frames) - 1)]
            sprite_padding = self.burn_padding
        if frame not in self.player_images:
            self.player_images[frame] = pygame.transform.smoothscale_by(frame, self.player_scale)
        image = self.player_images[frame]
        sprite_x = round(self.hitbox.centerx) - offset_x
        sprite_y = round(self.hitbox.bottom + sprite_padding * self.player_scale)
        sprite_rect = image.get_rect(midbottom=(sprite_x, sprite_y))
        screen.blit(image, sprite_rect)

        if self.debug_collision:
            self.draw_collision_debug(screen, offset_x)

    def draw_collision_debug(self, screen, offset_x):
        lava_rect = pygame.Rect(
            -offset_x, self.lava_y,
            self.background.get_width(), self.background.get_height() - self.lava_y,
        )
        pygame.draw.rect(screen, "red", lava_rect, 2)

        for _, platform in self.platforms:
            rect = pygame.Rect(platform.move(-offset_x, 0))
            pygame.draw.rect(screen, "cyan", rect, 2)
            pygame.draw.line(screen, "lime", rect.topleft, (rect.right - 1, rect.top), 2)

        door_rect = self.exit_door.interaction_rect.move(-offset_x, 0)
        pygame.draw.rect(screen, "magenta", door_rect, 2)
        pygame.draw.rect(
            screen, "yellow", self.hitbox.move(-offset_x, 0), 2
        )

class FactorBridge:
    FLOOR_Y = 535
    LEFT_LEDGE_RIGHT = 595

    def __init__(self, background, player, font, question, *, lever_sfx, bridge_sfx):
        self.player = player
        self.lever_sfx = lever_sfx
        self.bridge_sfx = bridge_sfx
        self.player_scale = 0.75
        self.scaled_player_frames = {}

        self.completed = False
        self.solved = False
        self.checkpoint_position = (48, self.FLOOR_Y)

        self.background = background
        self.lever_image = load_image("props", "factor-bridge", "lever-idle.png")
        self.pulled_image = load_image("props", "factor-bridge", "lever-pulled.png")
        self.exit_door = ExitDoor(
            load_image("props", "factor-bridge", "bridge-exit-door.png"),
            (1164, self.FLOOR_Y),
        )

        feet_height = player.hitbox.height
        self.left_floor = pygame.FRect(
            0, self.FLOOR_Y - feet_height, self.LEFT_LEDGE_RIGHT, feet_height
        )
        self.full_floor = self.left_floor.copy()
        self.full_floor.width = WINDOW_WIDTH

        self.bridge_image = load_image("props", "factor-bridge", "bridge-segment.png")
        self.bridge_rects = []
        segment_count = 7
        gap_width = 1012 - self.LEFT_LEDGE_RIGHT

        for index in range(segment_count):
            x = self.LEFT_LEDGE_RIGHT + index * gap_width // segment_count
            rect = self.bridge_image.get_rect(topleft=(x, self.FLOOR_Y))
            self.bridge_rects.append(rect)

        self.segment_seconds = 0.18
        self.bridge_duration = segment_count * self.segment_seconds
        self.bridge_time = 0.0

        self.correct_lever = question["correct"]
        prompt = font.render(question["question"], True, "#FFE1A6")
        self.question = pygame.transform.scale_by(prompt, 2)

        self.pull_prompt = font.render("Press E to pull the lever", True, "#FFE1A6")
        self.wrong_feedback = font.render(
            "Wrong factor pair. You lost one heart.", True, "#FFE1A6"
        )

        self.correct_feedback = font.render(question["feedback"], True, "#FFE1A6")

        self.cross_feedback = font.render(
            "Bridge ready. Walk across.", True, "#FFE1A6"
        )

        self.levers = {}
        for letter, answer, x in zip("ABC", question["choices"], (101, 293, 486)):
            rect = self.lever_image.get_rect(midbottom=(x, self.FLOOR_Y))
            label = font.render(f"{letter} {answer}", True, "#FFE1A6")
            self.levers[letter] = (rect, label)

        self.pulled_lever = None
        self.lever_reset_time = 0.0
        self.e_held = False

    def spawn_at(self, position):
        self.player.spawn_at(position)

    def nearby_lever(self):
        for letter, (rect, _) in self.levers.items():
            interaction_rect = rect.inflate(36, 20)
            if self.player.hitbox.colliderect(interaction_rect):
                return letter
        return None

    def handle_events(self, events):
        for event in events:
            if event.type == pygame.KEYUP and event.key == pygame.K_e:
                self.e_held = False

            elif event.type == pygame.KEYDOWN and event.key == pygame.K_e:
                if self.e_held:
                    continue
                self.e_held = True

                if self.can_enter_burial():
                    self.completed = True
                    return

                letter = self.nearby_lever()
                if letter is not None and self.pulled_lever is None:
                    self.pull_lever(letter)


    def pull_lever(self, letter):
        self.pulled_lever = letter
        self.lever_sfx.play()

        if letter == self.correct_lever:
            self.solved = True
        else:
            self.player.take_damage(1)
            self.lever_reset_time = 0.75

    def restore_bridge(self):
        self.solved = True
        self.pulled_lever = self.correct_lever
        self.bridge_time = self.bridge_duration

    def can_enter_burial(self):
        return self.bridge_ready and self.exit_door.is_near(self.player.hitbox)

    @property
    def bridge_ready(self):
        return self.bridge_time >= self.bridge_duration

    def update(self, dt):
        if self.solved and not self.bridge_ready:
            self.bridge_time = min(self.bridge_time + dt, self.bridge_duration)
            if self.bridge_ready:
                self.bridge_sfx.play()

        floor = self.full_floor if self.bridge_ready else self.left_floor
        self.player.update(dt, floor=floor)

        if self.lever_reset_time > 0:
            self.lever_reset_time = max(0, self.lever_reset_time - dt)
            if self.lever_reset_time == 0:
                self.pulled_lever = None

    def draw_bridge(self, screen):
        if not self.solved:
            return

        for index, rect in enumerate(self.bridge_rects):
            elapsed = self.bridge_time - index * self.segment_seconds
            progress = min(1.0, max(0.0, elapsed / self.segment_seconds))
            offset_y = round(72 * (1.0 - progress))
            screen.blit(self.bridge_image, rect.move(0, offset_y))

    def draw(self, screen):
        screen.blit(self.background, (0, 0))
        self.draw_bridge(screen)
        self.exit_door.draw(screen, 0, show_prompt=self.can_enter_burial())

        for letter, (rect, _) in self.levers.items():
            image = self.pulled_image if letter == self.pulled_lever else self.lever_image
            screen.blit(image, rect)

        frame = self.player.image
        if frame not in self.scaled_player_frames:
            self.scaled_player_frames[frame] = pygame.transform.scale_by(
                frame, self.player_scale
            )

        image = self.scaled_player_frames[frame]
        feet_x, feet_y = self.player.hitbox.midbottom
        sprite_rect = image.get_rect(
            midbottom=(round(feet_x), round(feet_y + 7 * self.player_scale))
        )
        screen.blit(image, sprite_rect)

        draw_puzzle_label(screen, self.question, (WINDOW_WIDTH // 2, 59))
        for rect, label in self.levers.values():
            draw_puzzle_label(screen, label, (rect.centerx, rect.top - 18))

        message_center = (WINDOW_WIDTH // 2, 660)
        if self.bridge_ready:
            draw_puzzle_label(screen, self.cross_feedback, message_center)
        elif self.solved:
            draw_puzzle_label(screen, self.correct_feedback, message_center)
        elif self.pulled_lever is not None:
            draw_puzzle_label(screen, self.wrong_feedback, message_center)
        elif self.nearby_lever() is not None:
            draw_puzzle_label(screen, self.pull_prompt, message_center)

class PlatformMinigame:
    def __init__(self, background, player, spawn, platforms, *, jump_height, speed, player_scale):
        self.background = background
        self.player = player
        self.start_position = tuple(spawn)
        self.checkpoint_position = self.start_position
        self.platforms = platforms
        self.speed = speed
        self.player_scale = player_scale
        self.player_frames = {}
        self.completed = False
        self.camera_x = 0

        # Constant gravity gives the jump the chosen height and duration.
        self.jump_duration = 0.9
        self.gravity = 8 * jump_height / self.jump_duration ** 2
        self.jump_velocity = -4 * jump_height / self.jump_duration

    def spawn_at(self, position):
        self.checkpoint_position = tuple(position)
        self.player.spawn_at(position)
        self.velocity_y = 0.0
        self.air_time = 0.0
        self.jump_requested = False
        feet = self.player.hitbox
        self.ground = next(
            (
                platform for platform in self.platforms
                if platform.top == feet.bottom and feet.right > platform.left
                and feet.left < platform.right
            ),
            None,
        )
        self.update_camera()

    def handle_events(self, events):
        self.jump_requested = any(
            event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE for event in events
        )

    def update(self, dt, *, right_edge=None):
        player = self.player
        feet = player.hitbox
        keys = pygame.key.get_pressed()
        player.direction.update(int(keys[pygame.K_d]) - int(keys[pygame.K_a]), 0)
        feet.x += player.direction.x * self.speed * dt
        if right_edge is None:
            right_edge = self.background.get_width()
        feet.left = max(0, min(feet.left, right_edge - feet.width))

        if self.ground is not None:
            if self.jump_requested:
                self.ground = None
                self.velocity_y = self.jump_velocity
                player.play_jump_sound()
            elif feet.right <= self.ground.left or feet.left >= self.ground.right:
                self.ground = None
        self.jump_requested = False

        if self.ground is None:
            previous_bottom = feet.bottom
            feet.y += self.velocity_y * dt + 0.5 * self.gravity * dt ** 2
            self.velocity_y += self.gravity * dt
            self.air_time += dt
            if self.velocity_y >= 0:
                self.ground = min(
                    (
                        platform for platform in self.platforms
                        if previous_bottom <= platform.top <= feet.bottom
                        and feet.right > platform.left and feet.left < platform.right
                    ),
                    key=lambda platform: platform.top,
                    default=None,
                )
                if self.ground is not None:
                    feet.bottom = self.ground.top
                    self.velocity_y = 0.0
                    self.air_time = 0.0

        if self.ground is not None:
            player.animate(dt)
        else:
            if player.direction.x:
                player.facing = 1 if player.direction.x > 0 else 3
            frames = player.jump_left if player.facing == 3 else player.jump_animation
            index = min(int(self.air_time / self.jump_duration * len(frames)), len(frames) - 1)
            player.image = frames[index]

        player.rect.midbottom = (feet.centerx, feet.bottom + 7)
        self.update_camera()

    def update_camera(self):
        target_x = self.player.hitbox.centerx - WINDOW_WIDTH * 0.42
        self.camera_x = round(max(0, min(target_x, self.background.get_width() - WINDOW_WIDTH)))

    def draw_player(self, screen):
        frame = self.player.image
        if frame not in self.player_frames:
            self.player_frames[frame] = pygame.transform.scale_by(frame, self.player_scale)
        image = self.player_frames[frame]
        x, y = self.player.hitbox.midbottom
        rect = image.get_rect(
            midbottom=(round(x) - self.camera_x, round(y + 7 * self.player_scale))
        )
        screen.blit(image, rect)


class AnswerPortals(PlatformMinigame):
    ROUND_LENGTH = 3

    def __init__(self, background, player, room_data, font, questions, *, on_death, correct_sfx):
        props = ("props", "answer-portals")
        self.platform_image = load_image(*props, "raised-platform.png")
        self.ledge = self.platform_image.get_frect(topleft=room_data["ledge"])
        self.floor = pygame.FRect(0, room_data["floor_y"], background.get_width(), 1)
        super().__init__(
            background, player, room_data["spawn"], (self.floor, self.ledge),
            jump_height=220, speed=470, player_scale=0.6,
        )

        self.portals = []
        for color, platform in (("blue", self.ledge), ("red", self.floor)):
            image = load_image(*props, f"portal-{color}.png")
            rect = image.get_rect(midbottom=(room_data["portal_x"], platform.top))
            opening = pygame.Rect(0, 0, 64, 86)
            opening.midbottom = rect.midbottom
            self.portals.append((image, rect, platform, opening))

        self.font = font
        self.on_death = on_death
        self.correct_sfx = correct_sfx
        self.questions = questions
        self.question_index = 0
        self.feedback = None
        self.feedback_time = 0.0
        self.retry_pending = False
        self.solved = False
        self.jump_hint = self.label("Jump onto the ledge for A, or stay on the floor for B.")
        self.return_hint = self.label("Enter either portal to return to the burial room.")
        self.set_question()

    def label(self, text):
        return self.font.render(text, True, "#FFE1A6")

    def set_question(self):
        question = self.questions[self.question_index]
        self.correct_portal = "AB".index(question["correct"])
        lines = (
            self.label(f"Question {self.question_index + 1}/{len(self.questions)}"),
            self.label(question["question"]),
            self.label(question["expression"]),
        )
        width = max(line.get_width() for line in lines) + 32
        self.question_board = pygame.Surface((width, 108))
        self.question_board.fill("#29170F")
        pygame.draw.rect(self.question_board, "#B27638", self.question_board.get_rect(), 2)
        for index, line in enumerate(lines):
            self.question_board.blit(line, (16, 12 + 29 * index))
        self.answers = [
            self.label(f"{letter}. {answer}") for letter, answer in zip("AB", question["choices"])
        ]

    def restore_completion(self):
        self.solved = True

    def respawn(self):
        self.player.health = self.player.max_health
        self.question_index = 0
        self.feedback_time = 0.0
        self.retry_pending = False
        self.set_question()
        self.spawn_at(self.start_position)

    def update(self, dt):
        if self.retry_pending:
            return
        if self.feedback_time > 0:
            self.feedback_time = max(0, self.feedback_time - dt)
            if self.feedback_time == 0:
                if self.solved:
                    self.completed = True
                else:
                    self.set_question()
                    self.spawn_at(self.start_position)
            return

        super().update(min(dt, 1 / 30))
        for index, (_, _, platform, opening) in enumerate(self.portals):
            if self.ground is platform and opening.collidepoint(self.player.hitbox.center):
                self.choose_portal(index)
                return

    def choose_portal(self, index):
        if self.solved:
            self.completed = True
        elif index == self.correct_portal:
            self.correct_sfx.play()
            self.question_index += 1
            self.solved = self.question_index == len(self.questions)
            message = "Correct! Burial room unlocked." if self.solved else "Correct! Next question."
            self.feedback = self.label(message)
            self.feedback_time = 0.8
        else:
            self.player.take_damage()
            self.feedback = self.label("Wrong answer. You lost one heart. Try again.")
            self.feedback_time = 0.8
            if self.player.health == 0:
                self.retry_pending = True
                self.on_death()

    def draw(self, screen):
        screen.blit(self.background, (0, 0))
        screen.blit(self.platform_image, self.ledge)
        for index, (image, rect, _, _) in enumerate(self.portals):
            screen.blit(image, rect)
            if not self.solved:
                label_y = rect.top - 20 if index == 0 else rect.bottom + 43
                draw_puzzle_label(screen, self.answers[index], (rect.centerx, label_y))
        self.draw_player(screen)

        if not self.solved:
            screen.blit(self.question_board, (84, 98))
        hint = self.return_hint if self.solved else self.jump_hint
        if self.feedback_time > 0:
            hint = self.feedback
        draw_puzzle_label(screen, hint, (WINDOW_WIDTH // 2, 674))


class RelicRun(PlatformMinigame):
    def __init__(self, background, player, room_data, font, *, on_death, chest_open_sfx, relic_sfx):
        props = ("props", "relic-run")
        self.lava_y = room_data["lava_y"]
        lava_surface_y = self.lava_y + 16  # Reach the bright lava below the damage line.
        stone_platform = load_image(*props, "stone-platform.png")
        brickwork = stone_platform.subsurface((0, 46, stone_platform.get_width(), 42))
        self.platform_art = []
        self.platform_piers = []
        self.moving_platforms = []
        for kind, positions in room_data["platform_positions"].items():
            image = stone_platform if kind == "stone-platform" else load_image(*props, f"{kind}.png")
            moving = kind == "moving-platform"
            if not moving:
                bricks = pygame.transform.scale(brickwork, (image.get_width(), brickwork.get_height()))
            for position in positions:
                rect = image.get_frect(topleft=position)
                self.platform_art.append((image, rect))
                if moving:
                    self.moving_platforms.append((rect, rect.x))
                    continue
                pier_height = lava_surface_y - round(rect.bottom)
                if pier_height > 0:
                    pier = pygame.Surface((bricks.get_width(), pier_height), pygame.SRCALPHA)
                    for y in range(0, pier_height, bricks.get_height()):
                        pier.blit(bricks, (0, y))
                    pier_rect = pier.get_rect(midbottom=(round(rect.centerx), lava_surface_y))
                    self.platform_piers.append((pier, pier_rect))
        super().__init__(
            background, player, room_data["spawn"],
            [rect for _, rect in self.platform_art],
            jump_height=106, speed=420, player_scale=0.6,
        )

        self.relics = {}
        for name, position in room_data["relic_positions"].items():
            image = load_image(*props, f"relic-{name}.png")
            self.relics[name] = (image, image.get_rect(center=position))
        self.collected_relics = set()
        self.relic_sfx = relic_sfx

        self.spike_image = load_image(*props, "floor-spikes.png")
        self.spikes = [
            self.spike_image.get_rect(midbottom=position)
            for position in room_data["spike_positions"]
        ]
        self.mace_image = load_image(*props, "swinging-mace.png")
        self.mace_pivots = room_data["mace_pivots"]
        self.elapsed = 0.0
        self.update_maces()

        chest_sheet = load_image(*props, "reward-chest-sheet.png")
        frame_width = chest_sheet.get_width() // 6
        chest_frames = [
            chest_sheet.subsurface((column * frame_width, 0, frame_width, chest_sheet.get_height()))
            for column in range(6)
        ]
        self.chest_animation = Animation(chest_frames, frame_duration=0.1)
        self.chest_rect = chest_frames[0].get_rect(midbottom=room_data["chest"])
        self.chest_opening = False
        self.chest_open_sfx = chest_open_sfx
        self.exit_door = ExitDoor(load_image(*props, "burial-exit-door.png"), room_data["door"])
        self.on_death = on_death
        self.retry_pending = False

        self.counters = [
            font.render(f"Relic fragments {count}/{len(self.relics)}", True, "#FFE1A6")
            for count in range(len(self.relics) + 1)
        ]
        self.find_hint = font.render("Collect the fragments and dodge the traps.", True, "#FFE1A6")
        self.chest_hint = font.render("All fragments found. Press E to open the chest.", True, "#FFE1A6")
        self.door_hint = font.render("Chest open. Take the door to the burial room.", True, "#FFE1A6")

    @property
    def chest_open(self):
        return self.chest_animation.current_frame_index == len(self.chest_animation.frames) - 1

    def restore_completion(self):
        self.collected_relics.update(self.relics)
        self.chest_animation.current_frame_index = len(self.chest_animation.frames) - 1

    def respawn(self):
        if self.player.health == 0:
            self.player.health = self.player.max_health
        self.retry_pending = False
        self.spawn_at(self.start_position)

    def handle_events(self, events):
        super().handle_events(events)
        if self.retry_pending or not any(
            event.type == pygame.KEYDOWN and event.key == pygame.K_e for event in events
        ):
            return

        feet = self.player.hitbox
        if self.chest_open and self.exit_door.is_near(feet):
            self.completed = True
        elif (
            not self.chest_open and not self.chest_opening
            and self.relics.keys() <= self.collected_relics
            and self.chest_rect.inflate(28, 12).colliderect(feet)
        ):
            self.chest_opening = True
            self.chest_open_sfx.play()

    def update_maces(self):
        self.maces = []
        for index, pivot in enumerate(self.mace_pivots):
            angle = 34 * sin(self.elapsed * 2.3 + index)
            image = pygame.transform.rotate(self.mace_image, -angle)
            center = pivot + pygame.Vector2(0, self.mace_image.get_height() / 2).rotate(angle)
            ball = pivot + pygame.Vector2(0, 151).rotate(angle)
            hitbox = pygame.Rect(0, 0, 46, 46)
            hitbox.center = ball
            self.maces.append((image, image.get_rect(center=center), hitbox))

    def update(self, dt):
        if self.completed or self.retry_pending:
            return
        dt = min(dt, 1 / 30)
        self.elapsed += dt
        feet = self.player.hitbox
        for index, (platform, x) in enumerate(self.moving_platforms):
            previous_x = platform.x
            platform.x = x + 25 * sin(self.elapsed * 1.8 + index)
            if self.ground is platform:
                feet.x += platform.x - previous_x
        self.update_maces()
        super().update(dt)

        body = pygame.FRect(0, 0, 32, 66)
        body.midbottom = feet.midbottom
        if (
            feet.bottom >= self.lava_y
            or any(feet.colliderect(spike) for spike in self.spikes)
            or any(body.colliderect(ball) for _, _, ball in self.maces)
        ):
            self.player.take_damage()
            self.retry_pending = True
            self.on_death()
            return

        for name, (_, rect) in self.relics.items():
            if name not in self.collected_relics and body.colliderect(rect):
                self.collected_relics.add(name)
                self.relic_sfx.play()
        if self.chest_opening and not self.chest_open:
            self.chest_animation.update(dt)

    def draw(self, screen):
        offset = -self.camera_x
        screen.blit(self.background, (offset, 0))
        for image, rect in self.platform_piers:
            screen.blit(image, rect.move(offset, 0))
        for image, rect in self.platform_art:
            screen.blit(image, rect.move(offset, 0))
        for spike in self.spikes:
            screen.blit(self.spike_image, spike.move(offset, 0))
        for image, rect, _ in self.maces:
            screen.blit(image, rect.move(offset, 0))
        for name, (image, rect) in self.relics.items():
            if name not in self.collected_relics:
                screen.blit(image, rect.move(offset, 0))
        self.exit_door.draw(
            screen, self.camera_x,
            show_prompt=self.chest_open and self.exit_door.is_near(self.player.hitbox),
        )
        screen.blit(self.chest_animation.get_current_frame(), self.chest_rect.move(offset, 0))
        self.draw_player(screen)

        count = len(self.collected_relics)
        draw_puzzle_label(screen, self.counters[count], (WINDOW_WIDTH // 2, 62))
        hint = self.find_hint
        if self.chest_open:
            hint = self.door_hint
        elif count == len(self.relics):
            hint = self.chest_hint
        draw_puzzle_label(screen, hint, (WINDOW_WIDTH // 2, 690))


class FormulaBuilder:
    DOOR_OPEN_SECONDS = 0.85
    INK = "#352013"

    def __init__(self, background, player, room_data, font, title_font, *, inspect_sfx, unlock_sfx):
        self.background = background
        self.player = player
        self.completed = False
        self.puzzle_open = False
        self.solved = False
        self.door_time = 0.0
        self.placements = {}
        self.dragged_tile = None
        self.feedback = None
        self.inspect_sfx = inspect_sfx
        self.unlock_sfx = unlock_sfx

        props = ("props", "formula-builder")
        self.door = ExitDoor(load_image(*props, "door-frame.png"), room_data["door"])
        self.slab = load_image(*props, "door-sliding-slab.png")
        self.slab_rect = self.slab.get_rect(midbottom=(self.door.rect.centerx, self.door.rect.bottom - 24))
        floor_y = room_data["floor_y"]
        height = player.hitbox.height
        self.floor = pygame.FRect(0, floor_y - height, background.get_width(), height)

        self.board_art = load_image(*props, "stone-puzzle-board.png")
        self.board_rect = self.board_art.get_rect(topleft=(145, 208))
        self.tray = load_image(*props, "stone-piece-tray.png")
        self.tray_rect = self.tray.get_rect(topleft=(853, 208))
        self.blank_tile = load_image(*props, "tile-blank.png")
        self.font = font
        self.formula_font = pygame.font.Font(None, 52)
        self.tile_font = pygame.font.Font(None, 42)
        self.puzzles = room_data["puzzles"]
        self.puzzle_index = 0

        self.check_button = pygame.Rect(0, 0, 264, 52)
        self.check_button.midtop = (WINDOW_WIDTH // 2, 565)
        self.cursor = (0, 0)
        self.title = title_font.render("Formula Builder", True, "#FFE1A6")
        self.stone_pieces = font.render("STONE PIECES", True, "#FFE1A6")
        self.check_label = font.render("Check Formula", True, "#FFE1A6")
        self.close_hint = font.render("Esc to close", True, "#FFE1A6")
        self.inspect_hint = font.render("Press E to inspect the lock", True, "#FFE1A6")
        self.locked_hint = font.render("Solve both puzzles to unlock the door.", True, "#FFE1A6")
        self.raising_hint = font.render("Door opening...", True, "#FFE1A6")
        self.prepare_puzzle()

    @staticmethod
    def fit_text(text, max_width):
        if text.get_width() > max_width:
            return pygame.transform.smoothscale_by(text, max_width / text.get_width())
        return text

    def prepare_puzzle(self):
        puzzle = self.puzzles[self.puzzle_index]
        self.placements.clear()
        self.dragged_tile = None
        self.feedback = None
        self.board = self.board_art.copy()
        slot_labels = puzzle.get("slot_labels")
        names = ("a", "b", "c") if slot_labels else ("sign", "radicand", "denominator")
        self.slots = {
            name: pygame.Rect(rect).move(self.board_rect.topleft)
            for name, rect in zip(names, ((236, 80, 76, 62), (377, 80, 242, 62), (377, 180, 74, 66)))
        }
        self.solution = puzzle["solution"].copy()
        if self.solution.keys() != self.slots.keys() or any(
            name not in puzzle["tiles"] for name in self.solution.values()
        ):
            raise ValueError("Formula Builder needs a valid tile for each slot.")

        self.tiles = {}
        for name, label in puzzle["tiles"].items():
            tile = self.blank_tile.copy()
            text = self.fit_text(self.tile_font.render(label, True, self.INK), tile.get_width() - 16)
            tile.blit(text, text.get_rect(center=tile.get_rect().center))
            self.tiles[name] = tile
        self.tray_centers = {
            name: (self.tray_rect.x + x, self.tray_rect.y + y)
            for name, (x, y) in zip(
                self.tiles, ((83, 120), (205, 120), (83, 214), (207, 214)), strict=True
            )
        }
        self.slot_tiles = {}
        for slot, rect in self.slots.items():
            for name, tile in self.tiles.items():
                scale = min((rect.width - 6) / tile.get_width(), (rect.height - 6) / tile.get_height(), 1)
                self.slot_tiles[slot, name] = pygame.transform.smoothscale_by(tile, scale)

        self.progress_label = self.font.render(
            f"Puzzle {self.puzzle_index + 1} of {len(self.puzzles)}", True, "#FFE1A6"
        )
        self.instructions = self.font.render(puzzle["instructions"], True, "#FFE1A6")
        self.missing_feedback = self.font.render(puzzle["missing_feedback"], True, "#FFE1A6")
        self.wrong_feedback = self.font.render(puzzle["wrong_feedback"], True, "#FFE1A6")
        self.equation_label = None
        self.preview = None
        if slot_labels:
            self.equation_label = self.tile_font.render(puzzle["equation"], True, "#FFE1A6")
            for slot, label in slot_labels.items():
                rect = self.slots[slot].move(-self.board_rect.x, -self.board_rect.y)
                text = self.tile_font.render(label, True, self.INK)
                self.board.blit(text, text.get_rect(midbottom=(rect.centerx, rect.top - 5)))
            self.update_preview()
        else:
            self.draw_formula_template(puzzle["board_labels"])

    def draw_formula_template(self, labels):
        for name, pos, width in (
            ("result", (45, 143), 93), ("leading_term", (163, 87), 67),
            ("denominator_prefix", (338, 190), 33),
        ):
            text = self.formula_font.render(labels[name], True, self.INK)
            self.board.blit(self.fit_text(text, width), pos)
        pygame.draw.line(self.board, self.INK, (144, 160), (635, 160), 4)
        pygame.draw.lines(
            self.board, self.INK, False, [(321, 120), (332, 114), (345, 139), (363, 68), (627, 68)], 4
        )

    def update_preview(self):
        puzzle = self.puzzles[self.puzzle_index]
        if "preview" not in puzzle:
            return
        values = {}
        for slot, label in puzzle["slot_labels"].items():
            value = puzzle["tiles"].get(self.placements.get(slot), label)
            values[slot] = f"({value})" if value.startswith(("−", "-")) else value
        formula = puzzle["preview"].format(**values)
        text = render_formula_line(self.tile_font, formula, self.INK)
        self.preview = self.fit_text(text, self.board_rect.width - 60)

    @property
    def door_open(self):
        return self.door_time >= self.DOOR_OPEN_SECONDS

    @property
    def checkpoint_position(self):
        return self.player.ground_position

    def spawn_at(self, position):
        self.player.spawn_at(position)

    def restore_completion(self):
        self.solved = True
        self.door_time = self.DOOR_OPEN_SECONDS

    def handle_events(self, events):
        if self.puzzle_open:
            self.handle_puzzle_events(events)
            return
        for event in events:
            if (
                event.type == pygame.KEYDOWN and event.key == pygame.K_e
                and self.door.is_near(self.player.hitbox)
            ):
                if self.door_open:
                    self.completed = True
                elif not self.solved:
                    self.puzzle_open = True
                    self.inspect_sfx.play()
                return

    def handle_puzzle_events(self, events):
        for event in events:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.puzzle_open = False
                self.dragged_tile = None
                return
            if event.type == pygame.MOUSEMOTION:
                self.cursor = event.pos
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.cursor = event.pos
                if self.check_button.collidepoint(event.pos) and self.dragged_tile is None:
                    self.check_formula()
                    return
                for name in self.tiles:
                    _, rect = self.tile_at_rest(name)
                    if rect.collidepoint(event.pos):
                        self.dragged_tile = name
                        self.feedback = None
                        break
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                if self.dragged_tile is not None:
                    self.drop_tile(event.pos)

    def tile_at_rest(self, name):
        for slot, placed in self.placements.items():
            if placed == name:
                tile = self.slot_tiles[slot, name]
                return tile, tile.get_rect(center=self.slots[slot].center)
        tile = self.tiles[name]
        return tile, tile.get_rect(center=self.tray_centers[name])

    def drop_tile(self, position):
        target = next((slot for slot, rect in self.slots.items() if rect.collidepoint(position)), None)
        if target is not None or self.tray_rect.collidepoint(position):
            source = next((slot for slot, name in self.placements.items() if name == self.dragged_tile), None)
            if source is not None:
                del self.placements[source]
            if target is not None:
                self.placements[target] = self.dragged_tile
            self.update_preview()
        self.dragged_tile = None

    def check_formula(self):
        if len(self.placements) < len(self.slots):
            self.feedback = self.missing_feedback
        elif self.placements != self.solution:
            self.feedback = self.wrong_feedback
        elif self.puzzle_index + 1 < len(self.puzzles):
            self.puzzle_index += 1
            self.prepare_puzzle()
        else:
            self.solved = True
            self.puzzle_open = False
            self.unlock_sfx.play()

    def update(self, dt):
        if self.puzzle_open:
            return
        if self.solved:
            self.door_time = min(self.DOOR_OPEN_SECONDS, self.door_time + dt)
        walls = () if self.door_open else (self.slab_rect,)
        self.player.update(min(dt, 1 / 30), walls=walls, floor=self.floor)

    def draw(self, screen):
        screen.blit(self.background, (0, 0))
        if self.puzzle_open:
            self.draw_puzzle(screen)
            return

        near_door = self.door.is_near(self.player.hitbox)
        self.door.draw(screen, 0, show_prompt=self.door_open and near_door)
        if not self.door_open:
            rise = round(self.slab_rect.height * self.door_time / self.DOOR_OPEN_SECONDS)
            visible_height = self.slab_rect.height - rise
            if visible_height > 0:
                visible = pygame.Rect(0, rise, self.slab_rect.width, visible_height)
                screen.blit(self.slab, self.slab_rect.topleft, visible)
        screen.blit(self.player.image, self.player.rect)
        if not self.solved:
            hint = self.inspect_hint if near_door else self.locked_hint
            draw_puzzle_label(screen, hint, (WINDOW_WIDTH // 2, 665))
        elif not self.door_open:
            draw_puzzle_label(screen, self.raising_hint, (WINDOW_WIDTH // 2, 665))

    def draw_puzzle(self, screen):
        center_x = WINDOW_WIDTH // 2
        draw_puzzle_label(screen, self.title, (center_x, 62))
        draw_puzzle_label(screen, self.progress_label, (center_x, 104))
        draw_puzzle_label(screen, self.instructions, (center_x, 140))
        if self.equation_label is not None:
            draw_puzzle_label(screen, self.equation_label, (self.board_rect.centerx, 178))
        screen.blit(self.board, self.board_rect)
        if self.preview is not None:
            screen.blit(
                self.preview, self.preview.get_rect(center=(self.board_rect.centerx, self.board_rect.bottom - 35))
            )
        screen.blit(self.tray, self.tray_rect)
        screen.blit(self.stone_pieces, self.stone_pieces.get_rect(midtop=(self.tray_rect.centerx, 235)))
        for name in self.tiles:
            if name != self.dragged_tile:
                tile, rect = self.tile_at_rest(name)
                screen.blit(tile, rect)

        button_color = "#8A603B" if self.check_button.collidepoint(self.cursor) else "#60412C"
        pygame.draw.rect(screen, button_color, self.check_button, border_radius=6)
        pygame.draw.rect(screen, "#C49762", self.check_button, width=2, border_radius=6)
        screen.blit(self.check_label, self.check_label.get_rect(center=self.check_button.center))
        draw_puzzle_label(screen, self.feedback or self.close_hint, (WINDOW_WIDTH // 2, 665))
        if self.dragged_tile is not None:
            tile = self.tiles[self.dragged_tile]
            screen.blit(tile, tile.get_rect(center=self.cursor))


class MathQuestion:
    ANSWER_KEYS = {pygame.K_1: 1, pygame.K_2: 2, pygame.K_3: 3}

    def __init__(self, player, open_sfx, on_death):
        self.player = player
        self.open_sfx = open_sfx
        self.on_death = on_death
        self.target = None
        self.respawning = False
        self.prompt_font = pygame.font.Font(None, 26)
        self.question_font = pygame.font.Font(None, 36)
        self.shade = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        self.shade.fill((14, 9, 6, 160))

    @property
    def active(self):
        return self.target is not None

    def open(self, target, data, heading, marker):
        self.target = target
        self.data = data
        self.heading = heading
        self.marker = marker
        self.show_hint = False
        self.player.direction.update(0, 0)
        keys = pygame.key.get_pressed()
        self.held_answer_keys = {key for key in self.ANSWER_KEYS if keys[key]}
        self.open_sfx.play()

    def handle_events(self, events):
        for event in events:
            if event.type == pygame.KEYUP:
                self.held_answer_keys.discard(event.key)
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.target = None
                    return None

                choice = self.ANSWER_KEYS.get(event.key)
                if choice is None or event.key in self.held_answer_keys:
                    continue
                self.held_answer_keys.add(event.key)

                if choice == self.data["correct"]:
                    target = self.target
                    self.target = None
                    return target

                self.player.take_damage(1)
                if self.player.health == 0:
                    self.target = None
                    self.respawning = True
                    self.on_death()
                    return None
                self.show_hint = True
        return None

    def draw(self, screen):
        question = self.data
        screen.blit(self.shade, (0, 0))
        panel = pygame.Rect(0, 0, 748, 384)
        panel.center = screen.get_rect().center
        pygame.draw.rect(screen, "#29170F", panel, border_radius=8)
        pygame.draw.rect(screen, "#B27638", panel, width=2, border_radius=8)

        ink = "#FFE1A6"
        left = panel.left + 38
        top = panel.top
        marker = self.marker
        screen.blit(marker, marker.get_rect(midleft=(left, top + 47)))
        heading = self.question_font.render(self.heading, True, ink)
        screen.blit(heading, (left + marker.get_width() + 14, top + 22))
        book = self.prompt_font.render(f"Book {question['book']} - {question['topic']}", True, ink)
        screen.blit(book, (left + marker.get_width() + 14, top + 53))

        prompt = self.question_font.render(question["question"], True, ink)
        screen.blit(prompt, (left, top + 104))
        for number, choice in enumerate(question["choices"], start=1):
            label = self.question_font.render(f"{number}.  {choice}", True, ink)
            screen.blit(label, (left, top + 155 + (number - 1) * 39))

        if self.show_hint:
            hint = self.prompt_font.render(
                f"Try again. {question['hint']}", True, "#FFD173", wraplength=panel.width - 76,
            )
            screen.blit(hint, (left, top + 283))

        controls = self.prompt_font.render("1 / 2 / 3 to answer   Esc to close", True, ink)
        screen.blit(controls, controls.get_rect(bottomleft=(left, panel.bottom - 23)))
        health = f"Hearts {self.player.health}/{self.player.max_health}"
        label = self.prompt_font.render(health, True, ink)
        screen.blit(label, label.get_rect(bottomright=(panel.right - 38, panel.bottom - 23)))


class AncientMechanism(PlatformMinigame):
    GATE_OPEN_SECONDS = 0.9

    def __init__(
        self, background, player, room_data, font, title_font, questions, *,
        on_death, question_sfx, plate_sfx, gate_sfx,
    ):
        props = ("props", "ancient-mechanism")
        self.platform_art = []
        for kind, positions in room_data["platform_positions"].items():
            image = load_image(*props, f"{kind}.png")
            self.platform_art.extend((image, image.get_frect(topleft=pos)) for pos in positions)
        floor = pygame.FRect(0, room_data["floor_y"], background.get_width(), 1)
        platforms = [floor, *(rect for _, rect in self.platform_art)]
        super().__init__(
            background, player, room_data["spawn"], platforms,
            jump_height=96, speed=380, player_scale=0.6,
        )

        self.plate_idle = load_image(*props, "pressure-plate-idle.png")
        self.plate_pressed = load_image(*props, "pressure-plate-pressed.png")
        self.plates = [
            self.plate_idle.get_rect(midbottom=position) for position in room_data["plate_positions"]
        ]
        self.activated_plates = set()
        self.questions = questions
        self.question_panel = MathQuestion(player, question_sfx, on_death)
        self.plate_sfx = plate_sfx
        self.gate_sfx = gate_sfx
        self.circuits = room_data["circuits"]
        self.gate_circuit = room_data["gate_circuit"]
        self.relay_off = load_image(*props, "circuit-relay-off.png")
        self.relay_on = load_image(*props, "circuit-relay-on.png")
        self.relay_rect = self.relay_off.get_rect(center=room_data["relay"])

        self.gate_art = load_image(*props, "gate-frame.png")
        self.gate_rect = self.gate_art.get_rect(midbottom=room_data["gate"])
        self.slab = load_image(*props, "gate-sliding-slab.png")
        self.slab_rect = self.slab.get_rect(midbottom=(self.gate_rect.centerx, self.gate_rect.bottom - 10))
        self.gate_time = 0.0
        self.exit_x = room_data["exit_x"]

        self.title = title_font.render("Ancient Mechanism", True, "#FFE1A6")
        self.count_labels = [
            font.render(f"Plates {count}/{len(self.plates)}", True, "#FFE1A6")
            for count in range(len(self.plates) + 1)
        ]
        self.plate_hint = font.render("Solve all four pressure plates.", True, "#FFE1A6")
        self.solve_hint = font.render("Press E to solve", True, "#FFE1A6")
        self.gate_hint = font.render("Gate open. Walk right.", True, "#FFE1A6")

    @property
    def gate_open(self):
        return self.gate_time >= self.GATE_OPEN_SECONDS

    @property
    def puzzle_open(self):
        return self.question_panel.active

    def restore_completion(self):
        self.activated_plates.update(range(len(self.plates)))
        self.gate_time = self.GATE_OPEN_SECONDS

    def respawn(self):
        self.player.health = self.player.max_health
        self.spawn_at(self.start_position)
        self.question_panel.respawning = False

    def nearby_plate(self):
        if self.ground is None:
            return None
        feet = self.player.hitbox
        return next(
            (
                index for index, rect in enumerate(self.plates)
                if index not in self.activated_plates and feet.bottom == rect.bottom
                and rect.left <= feet.centerx < rect.right
            ),
            None,
        )

    def handle_events(self, events):
        if self.question_panel.respawning:
            return
        if self.puzzle_open:
            plate = self.question_panel.handle_events(events)
            if plate is not None:
                self.activated_plates.add(plate)
                sound = self.gate_sfx if len(self.activated_plates) == len(self.plates) else self.plate_sfx
                sound.play()
            return

        plate = self.nearby_plate()
        if plate is not None and any(event.type == pygame.KEYDOWN and event.key == pygame.K_e for event in events):
            self.question_panel.open(plate, self.questions[plate], f"Pressure Plate {plate + 1}", self.plate_idle)
        else:
            super().handle_events(events)

    def update(self, dt):
        if self.completed or self.question_panel.respawning or self.puzzle_open:
            return
        right_edge = None if self.gate_open else self.slab_rect.left
        super().update(min(dt, 1 / 30), right_edge=right_edge)

        if len(self.activated_plates) == len(self.plates):
            self.gate_time = min(self.GATE_OPEN_SECONDS, self.gate_time + dt)
        if self.gate_open and self.player.hitbox.centerx >= self.exit_x:
            self.completed = True

    @staticmethod
    def draw_circuit(screen, path, powered):
        pygame.draw.lines(screen, "#2F1D14", False, path, 11)
        pygame.draw.lines(screen, "#CE8C37" if powered else "#635549", False, path, 7)
        if powered:
            pygame.draw.lines(screen, "#FFE0A0", False, path, 3)

    def draw(self, screen):
        screen.blit(self.background, (0, 0))
        all_pressed = len(self.activated_plates) == len(self.plates)
        for index, path in enumerate(self.circuits):
            self.draw_circuit(screen, path, index in self.activated_plates)
        self.draw_circuit(screen, self.gate_circuit, all_pressed)
        screen.blit(self.relay_on if all_pressed else self.relay_off, self.relay_rect)

        for image, rect in self.platform_art:
            screen.blit(image, rect)
        for index, rect in enumerate(self.plates):
            image = self.plate_pressed if index in self.activated_plates else self.plate_idle
            screen.blit(image, rect)
        screen.blit(self.gate_art, self.gate_rect)

        rise = round(self.slab_rect.height * self.gate_time / self.GATE_OPEN_SECONDS)
        if rise < self.slab_rect.height:
            visible = pygame.Rect(0, rise, self.slab_rect.width, self.slab_rect.height - rise)
            screen.blit(self.slab, self.slab_rect.topleft, visible)
        self.draw_player(screen)
        draw_puzzle_label(screen, self.title, (WINDOW_WIDTH // 2, 58))
        draw_puzzle_label(screen, self.count_labels[len(self.activated_plates)], (WINDOW_WIDTH // 2, 98))
        if self.puzzle_open:
            self.question_panel.draw(screen)
            return

        hint = self.plate_hint
        if self.gate_open:
            hint = self.gate_hint
        elif self.nearby_plate() is not None:
            hint = self.solve_hint
        draw_puzzle_label(screen, hint, (WINDOW_WIDTH // 2, 669))


class FireballStrike:
    TRIGGER_DISTANCE = 200
    WARNING_SECONDS = 0.68
    IMPACT_TIME = WARNING_SECONDS + 0.32
    EXPLOSION_SECONDS = 0.30
    END_TIME = IMPACT_TIME + EXPLOSION_SECONDS

    def __init__(self, x, floor_y):
        self.x = x
        self.floor_y = floor_y
        self.elapsed = None
        self.hit_player = False

    def update(self, dt, player_x):
        if self.elapsed is None:
            if abs(player_x - self.x) > self.TRIGGER_DISTANCE:
                return
            self.elapsed = 0.0

        self.elapsed = min(self.END_TIME, self.elapsed + dt)

    @property
    def phase(self):
        if self.elapsed is None:
            return "waiting"
        if self.elapsed < self.WARNING_SECONDS:
            return "warning"
        if self.elapsed < self.IMPACT_TIME:
            return "falling"
        if self.elapsed < self.END_TIME:
            return "explosion"
        return "spent"

    @property
    def fall_progress(self):
        return (self.elapsed - self.WARNING_SECONDS) / (self.IMPACT_TIME - self.WARNING_SECONDS)

    @property
    def fireball_bottom(self):
        return round(self.floor_y * self.fall_progress)

    def damage_rect(self):
        phase = self.phase
        # Use the fireball head and the base of the explosion for damage.
        if phase == "falling":
            return pygame.Rect(self.x - 18, self.fireball_bottom - 42, 36, 42)
        if phase == "explosion":
            return pygame.Rect(self.x - 12, self.floor_y - 16, 24, 16)
        return None

class FallingFireballs:
    FLOOR_Y = 597

    def __init__(self, background, player, spawn, strike_positions, *, on_death, warning_sfx):
        self.background = background
        self.player = player
        self.checkpoint_position = tuple(spawn)
        self.strike_positions = strike_positions
        self.on_death = on_death
        self.warning_sfx = warning_sfx
        self.strikes = [FireballStrike(x, self.FLOOR_Y) for x in strike_positions]
        self.completed = False
        self.respawning = False
        self.camera_x = 0.0

        feet_height = player.hitbox.height
        self.floor = pygame.FRect(
            0, self.FLOOR_Y - feet_height, background.get_width(), feet_height,
        )

        props = ("props", "falling-fireballs")
        self.warning_image = load_image(*props, "warning-marker.png")
        self.fireball_frames = self.load_effect_frames(*props, "falling-fireball-sheet.png")
        self.impact_frames = self.load_effect_frames(*props, "fireball-impact-sheet.png")
        doorway = load_image(*props, "exit-doorway.png")
        door_rect = doorway.get_rect(topleft=(3619, 381))
        self.exit_door = ExitDoor(doorway, door_rect.midbottom)

    @staticmethod
    def load_effect_frames(*path):
        sheet = load_image(*path)
        columns = 6
        width = sheet.get_width() // columns
        height = sheet.get_height()
        return [
            sheet.subsurface((column * width, 0, width, height))
            for column in range(columns)
        ]

    def spawn_at(self, position):
        self.player.spawn_at(position)
        self.update_camera()

    def respawn(self):
        self.player.health = self.player.max_health
        self.strikes = [FireballStrike(x, self.FLOOR_Y) for x in self.strike_positions]
        self.spawn_at(self.checkpoint_position)
        self.respawning = False

    def update_camera(self):
        max_x = max(0, self.background.get_width() - WINDOW_WIDTH)
        target_x = self.player.hitbox.centerx - WINDOW_WIDTH // 2
        self.camera_x = max(0.0, min(target_x, max_x))

    def handle_events(self, events):
        if self.respawning or not self.exit_door.is_near(self.player.hitbox):
            return
        if any(event.type == pygame.KEYDOWN and event.key == pygame.K_e for event in events):
            self.completed = True

    def update(self, dt):
        if self.completed or self.respawning:
            return

        dt = min(dt, 1 / 30)
        self.player.update(dt, floor=self.floor)
        self.update_camera()

        feet = self.player.hitbox
        for strike in self.strikes:
            previous_phase = strike.phase
            strike.update(dt, feet.centerx)
            if previous_phase == "waiting" and strike.phase == "warning":
                self.warning_sfx.play()
            danger = strike.damage_rect()
            if strike.hit_player or danger is None or not feet.colliderect(danger):
                continue

            strike.hit_player = True
            self.player.take_damage(1)
            if self.player.health == 0:
                self.respawning = True
                self.on_death()
                break

    def draw(self, screen):
        offset_x = round(self.camera_x)
        screen.blit(self.background, (-offset_x, 0))
        self.exit_door.draw(
            screen, offset_x, show_prompt=self.exit_door.is_near(self.player.hitbox)
        )

        for strike in self.strikes:
            x = strike.x - offset_x
            phase = strike.phase
            if phase == "warning" and int(strike.elapsed * 8) % 2 == 0:
                rect = self.warning_image.get_rect(midbottom=(x, self.FLOOR_Y))
                screen.blit(self.warning_image, rect)
            elif phase == "falling":
                count = len(self.fireball_frames)
                index = min(int(strike.fall_progress * count), count - 1)
                frame = self.fireball_frames[index]
                rect = frame.get_rect(midbottom=(x, strike.fireball_bottom))
                screen.blit(frame, rect)
            elif phase == "explosion":
                count = len(self.impact_frames)
                progress = (strike.elapsed - strike.IMPACT_TIME) / strike.EXPLOSION_SECONDS
                index = min(int(progress * count), count - 1)
                frame = self.impact_frames[index]
                rect = frame.get_rect(midbottom=(x, self.FLOOR_Y))
                screen.blit(frame, rect)

        screen.blit(self.player.image, self.player.rect.move(-offset_x, 0))


class StoneMaze:
    TILE_SIZE = 64
    TOP = 192
    PLAYER_SCALE = 0.45
    SEALS = {"o": "Eye", "s": "Sun", "a": "Ankh"}

    def __init__(
        self, background, player, room_data, questions, *,
        on_death, question_sfx, seal_sfx, seals=None,
    ):
        self.player = player
        self.completed = False
        self.player_frames = {}
        self.walls = []
        self.seals = seals if seals is not None else set()
        self.seal_tiles = []
        self.prompt_font = pygame.font.Font(None, 26)
        self.questions = questions
        self.start_position = tuple(room_data["spawn"])
        self.seal_sfx = seal_sfx
        self.question_panel = MathQuestion(player, question_sfx, on_death)

        props = ("props", "stone-maze")
        floor_tile = load_image(*props, "stone-floor-tile.png")
        wall_tile = load_image(*props, "stone-wall-tile.png")
        self.markers = {
            "a": load_image(*props, "marker-ankh.png"),
            "o": load_image(*props, "marker-eye.png"),
            "s": load_image(*props, "marker-sun.png"),
        }
        self.dim_markers = {symbol: image.copy() for symbol, image in self.markers.items()}
        for image in self.dim_markers.values():
            image.set_alpha(95)
        self.seal_labels = {
            symbol: self.prompt_font.render(name, True, "#FFE1A6")
            for symbol, name in self.SEALS.items()
        }

        self.background = background.copy()
        layout = room_data["layout"]
        size = self.TILE_SIZE
        self.bounds = pygame.FRect(
            0, self.TOP, len(layout[0]) * size, len(layout) * size
        )

        for row, line in enumerate(layout):
            for column, tile in enumerate(line):
                rect = pygame.Rect(
                    column * size, self.TOP + row * size, size, size
                )

                if tile == "#":
                    self.walls.append(rect)
                    self.background.blit(wall_tile, rect)
                else:
                    self.background.blit(floor_tile, rect)
                    if tile in self.markers:
                        self.seal_tiles.append((tile, rect))

        doorway = load_image(*props, "burial-exit-door.png")
        self.exit_door = ExitDoor(doorway, room_data["door"])

    @property
    def checkpoint_position(self):
        return self.player.ground_position

    @property
    def puzzle_open(self):
        return self.question_panel.active

    def spawn_at(self, position):
        self.player.spawn_at(position)

    def respawn(self):
        self.player.health = self.player.max_health
        self.spawn_at(self.start_position)
        self.question_panel.respawning = False

    def nearby_seal(self):
        center = self.player.hitbox.center
        return next(
            (
                symbol for symbol, rect in self.seal_tiles
                if symbol not in self.seals and rect.inflate(32, 32).collidepoint(center)
            ),
            None,
        )

    def handle_events(self, events):
        if self.question_panel.respawning:
            return
        if self.puzzle_open:
            symbol = self.question_panel.handle_events(events)
            if symbol is not None:
                self.seals.add(symbol)
                self.seal_sfx.play()
            return

        for event in events:
            if event.type != pygame.KEYDOWN or event.key != pygame.K_e:
                continue

            symbol = self.nearby_seal()
            if symbol is not None:
                question = self.questions[symbol]
                self.question_panel.open(symbol, question, question["name"], self.markers[symbol])
            elif self.SEALS.keys() <= self.seals and self.exit_door.is_near(self.player.hitbox):
                self.completed = True
            return

    def update(self, dt):
        if self.completed or self.question_panel.respawning or self.puzzle_open:
            return

        player = self.player
        keys = pygame.key.get_pressed()
        player.direction.update(
            int(keys[pygame.K_d]) - int(keys[pygame.K_a]),
            int(keys[pygame.K_s]) - int(keys[pygame.K_w]),
        )

        if player.direction.length_squared() > 1:
            player.direction.normalize_ip()

        dx, dy = player.direction * player.speed * min(dt, 1 / 30)

        player.hitbox.x += dx
        player.collision(dx, "x", self.walls)
        player.hitbox.y += dy
        player.collision(dy, "y", self.walls)
        player.hitbox.clamp_ip(self.bounds)

        player.rect.midbottom = (
            player.hitbox.centerx, player.hitbox.bottom + 7
        )
        player.animate(dt)

    def draw(self, screen):
        screen.blit(self.background, (0, 0))
        center = self.player.hitbox.center
        for symbol, tile in self.seal_tiles:
            nearby = symbol not in self.seals and tile.inflate(32, 32).collidepoint(center)
            image = self.markers[symbol] if nearby or symbol in self.seals else self.dim_markers[symbol]
            if nearby:
                pygame.draw.rect(screen, "#FFD173", tile, width=3, border_radius=4)
            screen.blit(image, image.get_rect(center=tile.center))

        near_door = self.exit_door.is_near(self.player.hitbox)
        missing = [name for symbol, name in self.SEALS.items() if symbol not in self.seals]
        self.exit_door.draw(
            screen, 0, show_prompt=near_door and not missing
        )

        frame = self.player.image
        if frame not in self.player_frames:
            self.player_frames[frame] = pygame.transform.scale_by(
                frame, self.PLAYER_SCALE
            )

        image = self.player_frames[frame]
        feet_x, feet_y = self.player.hitbox.midbottom
        rect = image.get_rect(
            midbottom=(round(feet_x), round(feet_y + 7 * self.PLAYER_SCALE))
        )
        screen.blit(image, rect)
        self.draw_seal_tracker(screen)

        if self.puzzle_open:
            self.question_panel.draw(screen)
            return

        if self.nearby_seal() is not None:
            message = "Press E to solve"
        elif near_door and missing:
            message = "Missing seals: " + ", ".join(missing)
        else:
            return

        label = self.prompt_font.render(message, True, "#FFE1A6")
        draw_puzzle_label(screen, label, (WINDOW_WIDTH // 2, 640))

    def draw_seal_tracker(self, screen):
        panel = pygame.Rect(0, 0, 264, 82)
        panel.midtop = (WINDOW_WIDTH // 2, 24)
        pygame.draw.rect(screen, "#29170F", panel, border_radius=7)
        pygame.draw.rect(screen, "#B27638", panel, width=2, border_radius=7)
        for index, symbol in enumerate(self.SEALS):
            x = panel.left + 44 + index * 88
            icon = self.markers[symbol] if symbol in self.seals else self.dim_markers[symbol]
            screen.blit(icon, icon.get_rect(midbottom=(x, panel.bottom - 22)))
            label = self.seal_labels[symbol]
            screen.blit(label, label.get_rect(midbottom=(x, panel.bottom - 3)))
