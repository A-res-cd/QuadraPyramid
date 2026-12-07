from menu_panels import MenuPanel, draw_menu_button
from settings import COLORS, WINDOW_HEIGHT, WINDOW_WIDTH, pygame
from item import Item

class SceneManager:
    FADE_SECONDS = 0.25  # Duration of each half of the transition.

    def __init__(self, scene):
        self.active_scene = scene
        # Reuse one black overlay for fade-out and fade-in.
        self.fade_overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
        self.fade_overlay.fill('black')
        self.fade_alpha = 0.0
        self.pending_scene = None

    def switch(self, new_scene):
        self.active_scene = new_scene

    def fade_to(self, create_scene):
        # Wait until the screen is black to create and enter the next scene.
        if self.pending_scene is None and self.fade_alpha == 0:
            self.pending_scene = create_scene

    def handle_events(self, events):
        if self.pending_scene is None and self.fade_alpha == 0:
            self.active_scene.handle_events(events)

    def update(self, dt):
        fade_step = 255 * dt / self.FADE_SECONDS
        if self.pending_scene is not None:
            self.fade_alpha = min(255, self.fade_alpha + fade_step)
            if self.fade_alpha == 255:
                self.switch(self.pending_scene())
                self.pending_scene = None
        elif self.fade_alpha > 0:
            self.fade_alpha = max(0, self.fade_alpha - fade_step)
        else:
            self.active_scene.update(dt)

    def draw(self, screen):
        self.active_scene.draw(screen)
        if self.fade_alpha > 0:
            self.fade_overlay.set_alpha(round(self.fade_alpha))
            screen.blit(self.fade_overlay, (0, 0))

class MainMenuScene:
    def __init__(self, font, background, panel_font, hover_sfx, click_sfx, bg_music, on_start):
        self.background = pygame.transform.smoothscale(background.convert(), (WINDOW_WIDTH, WINDOW_HEIGHT))
        self.title_label = self.render_title(font)
        self.title_rect = self.title_label.get_rect(midtop=(WINDOW_WIDTH // 2, 182))
        self.panel = MenuPanel(font, panel_font, hover_sfx=hover_sfx, click_sfx=click_sfx)
        self.on_start = on_start

        self.hover_sfx = hover_sfx
        self.click_sfx = click_sfx
        self.bg_music = bg_music

        self.bg_music.set_volume(0.5)
        self.bg_music.play(loops=-1)

        self.pressed_button = None
        self.hovered_button = None

        self.buttons = {}
        for text, center_y, width, height, label_font in (
            ('Sign In', 525, 400, 56, font),
            ('Sign Up', 628, 126, 30, panel_font),
            ('Start', 500, 280, 56, font),
            ('Progress', 580, 280, 56, font),
        ):
            rect = pygame.Rect(0, 0, width, height)
            rect.center = (WINDOW_WIDTH // 2, center_y)
            color = COLORS['text_shadow'] if text == 'Sign Up' else COLORS['menu_text']
            label = label_font.render(text, True, color)
            self.buttons[text] = (rect, label)

        prompt = "If you don't have an account yet,"
        self.signup_prompt = panel_font.render(prompt, True, COLORS['menu_text'])
        self.signup_prompt_shadow = panel_font.render(prompt, True, COLORS['text_shadow'])
        self.signup_prompt_rect = self.signup_prompt.get_rect(midbottom=(WINDOW_WIDTH // 2, 613))
        self.signup_link_hover = panel_font.render('Sign Up', True, COLORS['quadra_logo_shade'])
        self.avatar = pygame.Surface((60, 60), pygame.SRCALPHA)
        pygame.draw.circle(self.avatar, '#CBE7FC', (30, 30), 30)
        pygame.draw.circle(self.avatar, '#7791A6', (30, 25), 10)
        pygame.draw.ellipse(self.avatar, '#7791A6', (5, 43, 50, 26))
        avatar_mask = pygame.Surface(self.avatar.get_size(), pygame.SRCALPHA)
        pygame.draw.circle(avatar_mask, 'white', (30, 30), 30)
        self.avatar.blit(avatar_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        self.visible_buttons = ('Sign In', 'Sign Up')
        self.pressed_button = None

    @staticmethod
    def render_title(font):
        lines = (
            ('QUADRA', COLORS['quadra_logo_highlight']),
            ('PYRAMID', COLORS['pyramid_logo_highlight']),
        )
        line_height = font.get_height()
        line_step = line_height - 4
        width = max(font.size(text)[0] for text, _ in lines) + 4
        title = pygame.Surface((width, line_height + line_step + 5), pygame.SRCALPHA)

        for index, (text, color) in enumerate(lines):
            face = font.render(text, False, color)
            outline = font.render(text, False, COLORS['logo_outline'])
            shadow = font.render(text, False, COLORS['text_shadow'])
            rect = face.get_rect(midtop=(width // 2, 2 + index * line_step))
            title.blit(shadow, rect.move(1, 2))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    title.blit(outline, rect.move(dx, dy))
            title.blit(face, rect)

        return pygame.transform.scale(title, (title.get_width() * 3, title.get_height() * 3))

    def handle_events(self, events):
        for event in events:
            if self.panel.name is not None:
                if self.panel.handle_event(event) in ('play_guest', "signed_in"):
                    self.visible_buttons = ('Start', 'Progress')
                continue

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.pressed_button = next(
                    (text for text in self.visible_buttons if self.buttons[text][0].collidepoint(event.pos)),
                    None,
                )
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                pressed = self.pressed_button
                self.pressed_button = None
                if pressed is None or not self.buttons[pressed][0].collidepoint(event.pos):
                    continue

                self.click_sfx.play()

                if pressed == 'Start':
                    self.on_start()
                    return

                self.panel.open(pressed)

    def update(self, dt):
        self.panel.update_hover()

        if self.panel.name is not None:
            self.hovered_button = None
            return

        mouse_pos = pygame.mouse.get_pos()
        hovered = next(
            (name for name in self.visible_buttons
             if self.buttons[name][0].collidepoint(mouse_pos)),
             None,
        )

        if hovered is not None and hovered != self.hovered_button:
            self.hover_sfx.play()

        self.hovered_button = hovered

    def draw(self, screen):
        screen.blit(self.background, (0, 0))
        screen.blit(self.title_label, self.title_rect)
        screen.blit(self.avatar, (62, 26))
        mouse_pos = pygame.mouse.get_pos()
        if 'Sign Up' in self.visible_buttons:
            screen.blit(self.signup_prompt_shadow, self.signup_prompt_rect.move(1, 2))
            screen.blit(self.signup_prompt, self.signup_prompt_rect)

        for text in self.visible_buttons:
            rect, label = self.buttons[text]
            if text == 'Sign Up':
                hovered = rect.collidepoint(mouse_pos)
                link_color = COLORS['quadra_logo_shade'] if hovered else COLORS['text_shadow']
                label = self.signup_link_hover if hovered else label
                link_rect = label.get_rect(center=rect.center)
                screen.blit(label, link_rect)
                pygame.draw.line(screen, link_color, link_rect.bottomleft, link_rect.bottomright, 2)
                continue

            draw_menu_button(
                screen, rect, label,
                hovered=rect.collidepoint(mouse_pos),
                pressed=self.pressed_button == text,
            )

        if self.panel.name is not None:
            self.panel.draw(screen)

class SceneLevel1:
    def __init__(self, font, background, player, cage, on_exit=None, *, dialogue=None):
        sx = WINDOW_WIDTH / background.get_width()
        sy = WINDOW_HEIGHT / background.get_height()

        self.player = player
        self.on_exit = on_exit
        self.dialogue = dialogue

        self.background = pygame.transform.smoothscale(background.convert(), (WINDOW_WIDTH, WINDOW_HEIGHT))
        self.cage = pygame.transform.smoothscale(cage.convert_alpha(), (round(cage.get_width() * sx - 100), round(cage.get_height() * sy - 100)))

        self.cage_rect = self.cage.get_frect(topleft=(round(127 * sx + 100), round(300 * sy + 100)))
        # pygame.draw.rect(self.background, (255, 0, 0), self.cage_rect, 2)  # Debugging: Draw a red rectangle around the cage

        # Give the feet room to reach the right screen edge before clamping.
        half = player.hitbox.width / 2
        self.floor = pygame.FRect(-half, 642, WINDOW_WIDTH + 2 * half, 70)

        self.walls = [
            pygame.FRect(
                self.cage_rect.left + 30,
                self.cage_rect.bottom - 28,
                self.cage_rect.width - 60,
                28,
            ),
        ]

        self.cage_locked = dialogue is not None
        self.cage_floor = self.floor.clip(self.cage_rect.inflate(-60, 0))
        self.spawn_point = (self.cage_floor.centerx, self.cage_floor.bottom - 2)
        self.intro_delay = 3.0 if self.dialogue is not None else None

    def handle_events(self, events):
        if self.dialogue is not None and self.dialogue.active:
            self.dialogue.handle_events(events)
            self.cage_locked = self.dialogue.active

    def update(self, dt):

        if self.intro_delay is not None:
            self.intro_delay -= dt

            self.player.update(dt, floor=self.cage_floor)

            if self.intro_delay <= 0:
                self.intro_delay = None
                self.dialogue.open("Karis", (
                    (0, "Hey! I'm Karis. Looks like you're locked in."),
                    (1, "Here's the silver key. I'll open the cage for you. "
                        "Head right once you're free."),
                ))

            return
    
        if self.dialogue is not None:
            self.dialogue.update(dt)

        if self.cage_locked:
            return
        self.player.update(dt, floor=self.floor)
        # Walking off the right side leads to the Burial Room.
        if (self.on_exit is not None
                and self.player.hitbox.centerx >= WINDOW_WIDTH
                and self.player.direction.x > 0):
            self.on_exit()

    # debug only
    # def update(self, dt):
    #     floor = self.cage_floor if self.cage_locked else self.floor
    #     self.player.update(dt, floor=floor)

    #     if self.cage_locked or self.on_exit is None:
    #         return

    #     x = self.player.hitbox.centerx
    #     dx = self.player.direction.x

    #     if x >= WINDOW_WIDTH and dx > 0:
    #         self.on_exit("left")
    #     elif x <= 0 and dx < 0:
    #         self.on_exit("right")

    def draw(self, screen):
        screen.blit(self.background, (0, 0))
        screen.blit(self.player.image, self.player.rect)
        if self.cage_locked:
            screen.blit(self.cage, self.cage_rect)
            # pygame.draw.rect(screen, "red", self.cage_floor, 2)

        # pygame.draw.rect(screen, "lime", self.floor, 2)
        # pygame.draw.rect(screen, "yellow", self.player.hitbox, 2)
        if self.dialogue is not None:
            self.dialogue.draw(screen)
        
class SceneBurialRoom:
    def __init__(self, font, background, player, chest, entry_side, on_exit, *, reward, level_number, obtained_books):
        self.background = pygame.transform.smoothscale(background.convert(), (WINDOW_WIDTH, WINDOW_HEIGHT))

        self.player = player
        self.entry_side = entry_side
        self.on_exit = on_exit
        self.reward = reward
        self.level_number = level_number
        self.obtained_books = obtained_books
        self.reward_acquired = level_number in obtained_books

        self.reward_overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        self.reward_overlay.fill((12, 9, 14, 235))

        name = reward.name.replace("_", " ").title()
        self.reward_title = font.render(f"{name} aquired", True, "#FFD080")
        self.reward_prompt = pygame.font.Font(None, 26).render(
            "Press E or Esc to close", True, "white"
        )

        half_hitbox = player.hitbox.width / 2

        if entry_side == "left":
            self.spawn_point = (96, 710)
            left, right = -half_hitbox, WINDOW_WIDTH - 20
        else:
            self.spawn_point = (WINDOW_WIDTH - 96, 710)
            left, right = 20, WINDOW_WIDTH + half_hitbox

        self.floor = pygame.FRect(left, 680, right - left, 36)
        self.chest = Item("chest", (WINDOW_WIDTH // 2, 680), cols=6, sheet=chest)

        if self.reward_acquired:
            self.chest.opened = True
            animation = self.chest.animation
            animation.current_frame_index = len(animation.frames) - 1
            self.chest.image = animation.get_current_frame()

        self.interact_prompt = font.render("Press E to interact", True, "white")

    def handle_events(self, events):
        if self.reward.showing_reward:
            for event in events:
                self.reward.handle_reward_event(event)
                if not self.reward.showing_reward:
                    break
            return

        if self.chest.opened:
            return
        
        if not self.player.hitbox.colliderect(self.chest.interaction_rect):
            return

        for event in events:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
                self.chest.handle_events(event)
                return

    def update(self, dt):
        if self.reward.showing_reward:
            self.reward.update(dt)
            return

        if self.chest.opened and not self.reward_acquired:
            animation = self.chest.animation
            if animation.current_frame_index < len(animation.frames) - 1:
                self.chest.update(dt)
            else:
                self.reward_acquired = True
                self.obtained_books.add(self.level_number)
                self.reward.show_reward()
                print(f"Reward acquired: {self.reward.name}")
            return

        self.player.update(dt, floor=self.floor)
        x = self.player.hitbox.centerx
        dx = self.player.direction.x

        if self.entry_side == "left" and x <= 0 and dx < 0:
            self.on_exit()
        elif self.entry_side == "right" and x >= WINDOW_WIDTH and dx > 0:
            self.on_exit()


    def draw(self, screen):
        screen.blit(self.background, (0, 0))
        screen.blit(self.chest.image, self.chest.rect)
        pygame.draw.rect(screen, "yellow", self.chest.interaction_rect, 3)
        screen.blit(self.player.image, self.player.rect)

        if not self.chest.opened and self.player.hitbox.colliderect(self.chest.interaction_rect):
            prompt_rect = self.interact_prompt.get_rect(midbottom=(self.chest.rect.centerx, self.chest.rect.top - 12))
            screen.blit(self.interact_prompt, prompt_rect)

        if self.reward.showing_reward:
            screen.blit(self.reward_overlay, (0, 0))
            x, y = screen.get_rect().center

            title_rect = self.reward_title.get_rect(center=(x, y - 160))
            prompt_rect = self.reward_prompt.get_rect(center=(x, y + 190))

            screen.blit(self.reward_title, title_rect)
            self.reward.draw_reward(screen)
            screen.blit(self.reward_prompt, prompt_rect)

class SceneLevel2:
    def __init__(self):
        pass