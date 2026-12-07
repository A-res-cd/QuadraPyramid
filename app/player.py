from settings import *
from animation import Animation

def get_frame(sheet, column, row, *, columns, rows):
    width, height = sheet.get_size()
    frame_width = width // columns
    frame_height = height // rows

    frame = sheet.subsurface((
        column * frame_width,
        row * frame_height,
        frame_width,
        frame_height
    ))

    return pygame.transform.smoothscale_by(frame, 0.5)


class Player(pygame.sprite.Sprite):
    def __init__(self, pos, idle_sheet, walk_sheet, jump_sheet):
        super().__init__()
        self.facing = 0
        self.max_health = 3
        self.health = self.max_health
        self.speed = 200
        self.direction = pygame.math.Vector2()

        idle_columns = 4
        walk_columns, walk_rows = 4, 4
        jump_column = 6

        self.idle_frames = [get_frame(idle_sheet, column, 0, columns=idle_columns, rows=1)
                            for column in range(idle_columns)]
        self.walk_animations = [
                Animation(
                    [
                        get_frame(walk_sheet, column, row, columns=walk_columns, rows=walk_rows)
                        for column in range(walk_columns)
                    ],
                    frame_duration = 0.12,
                )
                for row in range(walk_rows)
            ]
        self.jump_animation = [get_frame(jump_sheet, column, 0, columns=jump_column, rows=1)
                               for column in range(jump_column)]
        self.jump_left = [pygame.transform.flip(frame, True, False)
                          for frame in self.jump_animation]
        

        self.jump_time = None
        self.jump_duration = 0.48
        self.jump_height = 64
        self.jump_key_held = False

        self.image = self.idle_frames[self.facing]
        self.rect = self.image.get_rect(topleft=pos)

        self.hitbox = pygame.FRect(0, 0, 44, 18)
        self.hitbox.midbottom = (self.rect.centerx, self.rect.bottom - 7)

    def input(self):
        keys = pygame.key.get_pressed()
        self.direction.x = int(keys[pygame.K_d]) - int(keys[pygame.K_a])
        self.direction.y = int(keys[pygame.K_s]) - int(keys[pygame.K_w])
        # self.direction = self.direction.normalize() if self.direction else self.direction

        space = keys[pygame.K_SPACE]

        if space and not self.jump_key_held and self.jump_time is None:
            left = self.direction.x < 0 or (self.direction.x == 0 and self.facing == 3)
            self.jump_frames = self.jump_left if left else self.jump_animation
            self.facing = 3 if left else 1
            self.jump_time = 0.0

        self.jump_key_held = space

    def move(self, dt, walls=(), floor=None):
        dx = self.direction.x * self.speed * dt
        # dy = self.direction.y * self.speed * dt

        self.hitbox.x += dx
        self.collision(dx, "x", walls)

        # self.hitbox.y += dy
        # self.collision(dy, "y", walls)

        if floor is not None:
            self.hitbox.clamp_ip(floor)

        self.rect.midbottom = (self.hitbox.centerx, self.hitbox.bottom + 7)

    def collision(self, amount, axis, walls):
        if amount == 0:
            return

        for wall in walls:
            if not self.hitbox.colliderect(wall):
                continue

            if axis == "x":
                if amount > 0:
                    self.hitbox.right = wall.left
                else:
                    self.hitbox.left = wall.right

            elif amount > 0:
                self.hitbox.bottom = wall.top
            else:
                self.hitbox.top = wall.bottom

    def animate(self, dt):
        if not self.direction:
            self.image = self.idle_frames[self.facing]
            return

        if self.direction.x:
            self.facing = 1 if self.direction.x > 0 else 3
        else:
            self.facing = 0 if self.direction.y > 0 else 2

        animation = self.walk_animations[self.facing]
        animation.update(dt)
        self.image = animation.get_current_frame()

    def spawn_at(self, feet_pos):
        self.hitbox.midbottom = feet_pos
        self.rect.midbottom = (self.hitbox.centerx, self.hitbox.bottom + 7)

    def update(self, dt, walls=(), floor=None):
        self.input()
        self.move(dt, walls, floor)

        if self.jump_time is None:
            self.animate(dt)
            return

        progress = min(self.jump_time / self.jump_duration, 1.0)
        frame_count = len(self.jump_frames)
        frame = min(int(progress * frame_count), frame_count - 1)
        self.image = self.jump_frames[frame]

        self.rect.y -= 4 * self.jump_height * progress * (1 - progress)
        self.jump_time += dt

        if progress >= 1.0:
            self.jump_time = None
