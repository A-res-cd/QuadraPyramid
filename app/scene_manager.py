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
    PROFILE_CARD_POSITION = (62, 26)

    def __init__(
        self, font, background, panel_font, hover_sfx, click_sfx, bg_music, on_start,
        *, on_profile, obtained_books, get_checkpoint, cleared_rooms, level_room_ids,
    ):
        self.background = pygame.transform.smoothscale(background.convert(), (WINDOW_WIDTH, WINDOW_HEIGHT))
        self.title_label = self.render_title(font)
        self.title_rect = self.title_label.get_rect(midtop=(WINDOW_WIDTH // 2, 182))
        self.panel = MenuPanel(
            font, panel_font, hover_sfx=hover_sfx, click_sfx=click_sfx,
            obtained_books=obtained_books,
            cleared_rooms=cleared_rooms,
            level_room_ids=level_room_ids,
        )
        self.on_start = on_start
        self.on_profile = on_profile
        self.get_checkpoint = get_checkpoint
        self.is_guest = False
        self.profile_name = None
        self.profile_lrn = None
        self.profile_card = None
        self.logout_rect = None
        self.logout_label = panel_font.render("Log Out", True, COLORS["puzzle_text"])
        self.logout_hover_label = panel_font.render("Log Out", True, COLORS["menu_text"])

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
            ('Continue', 500, 280, 56, font),
            ('New Game', 580, 280, 56, font),
            ('Progress', 580, 280, 56, font),
        ):
            rect = pygame.Rect(0, 0, width, height)
            rect.center = (WINDOW_WIDTH // 2, center_y)
            color = COLORS['text_shadow'] if text == 'Sign Up' else COLORS['menu_text']
            label = label_font.render(text, True, color)
            self.buttons[text] = (rect, label)

        back_label = panel_font.render("←  Back to Sign In", True, COLORS["puzzle_text"])
        back_rect = back_label.get_rect().inflate(24, 14)
        back_rect.topleft = self.PROFILE_CARD_POSITION
        self.buttons["Back to Sign In"] = (back_rect, back_label)

        prompt = "If you don't have an account yet,"
        self.signup_prompt = panel_font.render(prompt, True, COLORS['menu_text'])
        self.signup_prompt_shadow = panel_font.render(prompt, True, COLORS['text_shadow'])
        self.signup_prompt_rect = self.signup_prompt.get_rect(midbottom=(WINDOW_WIDTH // 2, 613))
        self.signup_link_hover = panel_font.render('Sign Up', True, COLORS['quadra_logo_shade'])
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

    def refresh_play_buttons(self):
        checkpoint = self.get_checkpoint()
        if checkpoint is not None or 1 in self.panel.obtained_books:
            self.visible_buttons = ('Continue', 'New Game', 'Progress')
            self.buttons['Progress'][0].centery = 660
        else:
            self.visible_buttons = ('Start', 'Progress')
            self.buttons['Progress'][0].centery = 580

        self.profile_card = None
        self.logout_rect = None
        if self.profile_name is not None:
            level = checkpoint["level"] if checkpoint is not None else 1
            self.profile_card = self.render_profile_card(level)

    def render_profile_card(self, level):
        font = self.panel.body_font
        width, padding = 384, 14
        name = f"Name: {self.profile_name}"
        if font.size(name)[0] > width - 2 * padding:
            while font.size(name + "...")[0] > width - 2 * padding:
                name = name[:-1]
            name += "..."

        label_text = (name, f"LRN: {self.profile_lrn}", "Current Progress", f"Level {level}")
        line_height = font.get_linesize() + 2
        height = padding * 2 + 4 * line_height + 8
        card = pygame.Surface((width, height + 3), pygame.SRCALPHA)
        rect = pygame.Rect(0, 0, width, height)
        pygame.draw.rect(card, COLORS["text_shadow"], rect.move(0, 3), border_radius=8)
        pygame.draw.rect(card, "#FFA46A", rect, border_radius=8)
        pygame.draw.rect(card, "#A55027", rect, width=2, border_radius=8)
        for index, text in enumerate(label_text):
            y = padding + index * line_height + (8 if index >= 2 else 0)
            label = font.render(text, True, COLORS["puzzle_text"])
            card.blit(label, (padding, y))

        logout_rect = self.logout_label.get_rect().inflate(12, 4)
        level_center_y = height - padding - line_height + self.logout_label.get_height() // 2
        logout_rect.midright = (width - padding, level_center_y)
        self.logout_rect = logout_rect.move(self.PROFILE_CARD_POSITION)
        return card

    def button_at(self, position):
        if self.logout_rect is not None and self.logout_rect.collidepoint(position):
            return "Log Out"
        if self.is_guest and self.buttons["Back to Sign In"][0].collidepoint(position):
            return "Back to Sign In"
        return next(
            (text for text in self.visible_buttons if self.buttons[text][0].collidepoint(position)),
            None,
        )

    def handle_events(self, events):
        for event in events:
            if self.panel.name is not None:
                result = self.panel.handle_event(event)
                if result == 'play_guest' and self.is_guest:
                    continue
                if result in ('play_guest', 'signed_in'):
                    learner_id = self.panel.signed_in_learner_id if result == 'signed_in' else None
                    try:
                        profile_name = self.on_profile(learner_id)
                    except (OSError, ValueError, KeyError):
                        self.panel.open('Sign In')
                        self.panel.message = 'Could not load saved progress.'
                    else:
                        self.is_guest = result == 'play_guest'
                        self.profile_name = profile_name
                        self.profile_lrn = learner_id
                        self.refresh_play_buttons()
                elif result == 'confirm_new_game':
                    self.on_start('New Game')
                    return
                continue

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.pressed_button = self.button_at(event.pos)
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                pressed = self.pressed_button
                self.pressed_button = None
                if pressed is None or pressed != self.button_at(event.pos):
                    continue

                self.click_sfx.play()

                if pressed == "Log Out":
                    self.on_profile(None)
                    self.profile_name = None
                    self.profile_lrn = None
                    self.profile_card = None
                    self.logout_rect = None
                    self.panel.signed_in_learner_id = None
                    self.hovered_button = None
                    self.visible_buttons = ("Sign In", "Sign Up")
                    return

                if pressed in ('Start', 'Continue'):
                    self.on_start(pressed)
                    return

                self.panel.open("Sign In" if pressed == "Back to Sign In" else pressed)

    def update(self, dt):
        self.panel.update_hover()

        if self.panel.name is not None:
            self.hovered_button = None
            return

        hovered = self.button_at(pygame.mouse.get_pos())

        if hovered is not None and hovered != self.hovered_button:
            self.hover_sfx.play()

        self.hovered_button = hovered

    def draw(self, screen):
        screen.blit(self.background, (0, 0))
        screen.blit(self.title_label, self.title_rect)
        mouse_pos = pygame.mouse.get_pos()
        if self.profile_card is not None:
            screen.blit(self.profile_card, self.PROFILE_CARD_POSITION)
            hovered = self.panel.name is None and self.logout_rect.collidepoint(mouse_pos)
            color = "#783817" if hovered else "#FFD2A5"
            label = self.logout_hover_label if hovered else self.logout_label
            pygame.draw.rect(screen, color, self.logout_rect, border_radius=4)
            screen.blit(label, label.get_rect(center=self.logout_rect.center))
        if self.is_guest:
            rect, label = self.buttons["Back to Sign In"]
            draw_menu_button(
                screen, rect, label,
                hovered=self.panel.name is None and rect.collidepoint(mouse_pos),
                pressed=self.pressed_button == "Back to Sign In",
            )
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
    def __init__(self, font, background, player, cage, on_exit=None, *, dialogue=None, cage_unlock_sfx=None):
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

        self.cage_unlock_sfx = cage_unlock_sfx

    def handle_events(self, events):
        if self.dialogue is not None and self.dialogue.active:
            self.dialogue.handle_events(events)
            if self.cage_locked and not self.dialogue.active:
                self.cage_locked = False
                if self.cage_unlock_sfx is not None:
                    self.cage_unlock_sfx.play()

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

class SceneLevel2:
    def __init__(self, font, background, player, on_exit=None, *, dialogue=None):
        self.background
        pass

class SceneBurialRoom:
    def __init__(
        self, font, background, player, chest, entry_side, on_exit, *,
        reward, level_number, obtained_books, on_book_collected, chest_open_sfx, reward_sfx,
    ):
        self.background = pygame.transform.smoothscale(background.convert(), (WINDOW_WIDTH, WINDOW_HEIGHT))

        self.player = player
        self.entry_side = entry_side
        self.on_exit = on_exit
        self.reward = reward
        self.level_number = level_number
        self.obtained_books = obtained_books
        self.reward_acquired = level_number in obtained_books
        self.on_book_collected = on_book_collected
        self.chest_open_sfx = chest_open_sfx
        self.reward_sfx = reward_sfx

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
                if self.chest.opened:
                    self.chest_open_sfx.play()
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
                self.on_book_collected(self.level_number)
                self.reward.show_reward()
                self.reward_sfx.play()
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
        # pygame.draw.rect(screen, "yellow", self.chest.interaction_rect, 3)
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
