from menu_panels import MenuPanel, draw_menu_button
from settings import COLORS, WINDOW_HEIGHT, WINDOW_WIDTH, pygame
from item import Item
from minigames import PlatformMinigame, draw_puzzle_label
from support import load_image

class SceneManager:
    FADE_SECONDS = 0.25  # Duration of each half of the transition.

    def __init__(self, scene, *, room_ambience=None):
        self.room_ambience = room_ambience
        # Reuse one black overlay for fade-out and fade-in.
        self.fade_overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
        self.fade_overlay.fill('black')
        self.fade_alpha = 0.0
        self.pending_scene = None
        self.switch(scene)

    def switch(self, new_scene):
        self.active_scene = new_scene
        if self.room_ambience is None:
            return
        if getattr(new_scene, "room_id", None) is None or getattr(new_scene, "escaped", False):
            self.stop_room_ambience()
        elif not self.room_ambience.get_num_channels():
            self.room_ambience.play(loops=-1)

    def stop_room_ambience(self):
        if self.room_ambience is not None:
            self.room_ambience.stop()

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

                if pressed in ('Start', 'Continue'):
                    self.on_start(pressed)
                    return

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

class SceneEntrance:
    def __init__(self, background, player, *, floor_y=662, on_exit=None, on_back=None, dialogue=None):
        self.player = player
        self.on_exit = on_exit
        self.on_back = on_back
        self.dialogue = dialogue

        self.background = pygame.transform.smoothscale(
            background, (WINDOW_WIDTH, WINDOW_HEIGHT)
        )

        feet_height = player.hitbox.height
        half_hitbox = player.hitbox.width / 2
        left = -half_hitbox if on_back is not None else 0
        right = WINDOW_WIDTH + (half_hitbox if on_exit is not None else 0)
        self.floor = pygame.FRect(
            left,
            floor_y - feet_height,
            right - left,
            feet_height,
        )

    @property
    def dialogue_active(self):
        return self.dialogue is not None and self.dialogue.active

    def handle_events(self, events):
        if self.dialogue_active:
            self.dialogue.handle_events(events)

    def update(self, dt):
        if self.dialogue_active:
            self.dialogue.update(dt)
            return
        self.player.update(dt, floor=self.floor)

        if (
            self.on_exit is not None
            and self.player.direction.x > 0
            and self.player.hitbox.centerx >= WINDOW_WIDTH
        ):
            self.on_exit()
        elif (
            self.on_back is not None
            and self.player.direction.x < 0
            and self.player.hitbox.centerx <= 0
        ):
            self.on_back()

    def draw(self, screen):
        screen.blit(self.background, (0, 0))
        screen.blit(self.player.image, self.player.rect)
        if self.dialogue_active:
            self.dialogue.draw(screen)

class ScenePyramidEscape(PlatformMinigame):
    def __init__(
        self, background, player, room_data, font, title_font, *,
        on_back, on_escape, on_menu, escaped=False,
    ):
        light = load_image("props", "ancient-mechanism", "escape-light-overlay.png")
        background.blit(light, (0, 0))
        floor = pygame.FRect(0, room_data["floor_y"], background.get_width(), 1)
        super().__init__(
            background, player, room_data["spawn"], (floor,),
            jump_height=64, speed=820, player_scale=0.6,
        )
        self.escape_x = room_data["escape_x"]
        self.on_back = on_back
        self.on_escape = on_escape
        self.on_menu = on_menu
        self.escaped = escaped
        self.walk_hint = font.render("Follow the corridor toward daylight.", True, "#FFE1A6")
        self.ending_title = title_font.render("Pyramid escaped!", True, "#FFE1A6")
        self.menu_hint = font.render("Press Enter for the main menu.", True, "#FFE1A6")

    def handle_events(self, events):
        if not self.escaped:
            super().handle_events(events)
        elif any(event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN for event in events):
            self.on_menu()

    def update(self, dt):
        if self.escaped:
            return
        super().update(min(dt, 1 / 30))
        feet = self.player.hitbox
        if self.ground is not None:
            self.checkpoint_position = feet.midbottom
            if feet.centerx >= self.escape_x:
                self.escaped = True
                self.player.direction.update(0, 0)
                self.player.animate(0)
                self.on_escape()
                return
        if self.on_back is not None and feet.left <= 0 and self.player.direction.x < 0:
            self.on_back()

    def draw(self, screen):
        screen.blit(self.background, (-self.camera_x, 0))
        self.draw_player(screen)
        if self.escaped:
            draw_puzzle_label(screen, self.ending_title, (WINDOW_WIDTH // 2, 70))
            draw_puzzle_label(screen, self.menu_hint, (WINDOW_WIDTH // 2, 675))
        else:
            draw_puzzle_label(screen, self.walk_hint, (WINDOW_WIDTH // 2, 675))


class SceneLevel1:
    def __init__(self, room_data, player, cage, on_exit=None, *, dialogue=None, cage_unlock_sfx=None):
        self.player = player
        self.on_exit = on_exit
        self.dialogue = dialogue
        self.cage_unlock_sfx = cage_unlock_sfx

        background = load_image(room_data["background"])
        sx = WINDOW_WIDTH / background.get_width()
        sy = WINDOW_HEIGHT / background.get_height()

        self.background = pygame.transform.smoothscale(
            background.convert(), (WINDOW_WIDTH, WINDOW_HEIGHT)
        )

        cage_size = (
            round(cage.get_width() * sx - 100),
            round(cage.get_height() * sy - 100)
        )
        self.cage = pygame.transform.smoothscale(cage.convert_alpha(), cage_size)
        self.cage_rect = self.cage.get_frect(
            topleft=(round(127 * sx + 100), round(300 * sy + 100))
        )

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

    @property
    def dialogue_active(self):
        return self.intro_delay is None and self.dialogue is not None and self.dialogue.active

    def handle_events(self, events):
        if self.dialogue_active:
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

            return
    
        if self.dialogue is not None:
            self.dialogue.update(dt)

        if self.cage_locked:
            return

        self.player.update(dt, floor=self.floor)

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
        pygame.draw.rect(screen, "yellow", self.player.hitbox, 2)
        if self.dialogue_active:
            self.dialogue.draw(screen)

class SceneLevel2(SceneEntrance):
    def __init__(self, room_data, player, on_exit=None, *, dialogue=None):
        super().__init__(
            load_image(room_data["background"]),
            player,
            on_exit=(lambda: on_exit("right")) if on_exit is not None else None,
            on_back=(lambda: on_exit("left")) if on_exit is not None else None,
            dialogue=dialogue,
        )
        half = player.hitbox.width / 2
        self.floor = pygame.FRect(-half, 642, WINDOW_WIDTH + 2 * half, 70)

class SceneBurialRoom:
    def __init__(
        self, font, background, player, chest, entry_side, on_exit, *,
        reward, level_number, obtained_books, on_book_collected, chest_open_sfx, reward_sfx,
        on_right_exit=None, dialogue=None, before_reward=(), after_reward=(),
        chest_position=None, extra_rewards=(),
    ):
        self.background = pygame.transform.smoothscale(background.convert(), (WINDOW_WIDTH, WINDOW_HEIGHT))

        self.player = player
        self.entry_side = entry_side
        self.on_exit = on_exit
        self.on_right_exit = on_right_exit
        self.dialogue = dialogue
        self.level_number = level_number
        self.obtained_books = obtained_books
        self.rewards = {level_number: reward}
        self.after_rewards = {level_number: after_reward}
        self.active_book = None
        self.on_book_collected = on_book_collected
        self.chest_open_sfx = chest_open_sfx
        self.reward_sfx = reward_sfx

        self.reward_overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        self.reward_overlay.fill((12, 9, 14, 235))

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

        if self.on_right_exit is not None:
            right = WINDOW_WIDTH + half_hitbox

        self.floor = pygame.FRect(left, 680, right - left, 36)
        if chest_position is None:
            chest_position = (WINDOW_WIDTH // 2, 680)
        self.chest = Item("chest", chest_position, cols=6, sheet=chest)
        self.chests = {level_number: self.chest}
        for book, extra_reward, position, after in extra_rewards:
            self.rewards[book] = extra_reward
            self.chests[book] = Item("chest", position, cols=6, sheet=chest)
            self.after_rewards[book] = after

        for book, chest_item in self.chests.items():
            if book in obtained_books:
                chest_item.opened = True
                animation = chest_item.animation
                animation.current_frame_index = len(animation.frames) - 1
                chest_item.image = animation.get_current_frame()

        self.reward_titles = {}
        self.interact_prompts = {}
        for book, item in self.rewards.items():
            name = f"Book {book}" if extra_rewards else item.name.replace("_", " ").title()
            prompt = f"Press E to collect {name}" if extra_rewards else "Press E to interact"
            self.reward_titles[book] = font.render(f"{name} acquired", True, "#FFD080")
            self.interact_prompts[book] = font.render(prompt, True, "white")
        exit_hint = "Collect both lesson books to continue" if extra_rewards else "Collect the lesson book to continue"
        self.locked_exit_prompt = font.render(exit_hint, True, "white")

        if self.dialogue is not None and before_reward and not self.reward_acquired:
            self.dialogue.open("Karis", before_reward)

    @property
    def dialogue_active(self):
        return self.dialogue is not None and self.dialogue.active

    @property
    def reward(self):
        return self.rewards[self.active_book if self.active_book is not None else self.level_number]

    @property
    def reward_acquired(self):
        return self.rewards.keys() <= self.obtained_books

    def nearby_book(self):
        return next(
            (
                book for book, chest in self.chests.items()
                if not chest.opened and self.player.hitbox.colliderect(chest.interaction_rect)
            ),
            None,
        )

    def handle_events(self, events):
        if self.dialogue_active:
            self.dialogue.handle_events(events)
            return

        if self.active_book is not None:
            if self.reward.showing_reward:
                for event in events:
                    self.reward.handle_reward_event(event)
                    if not self.reward.showing_reward:
                        after = self.after_rewards[self.active_book]
                        self.active_book = None
                        if self.dialogue is not None and after:
                            self.dialogue.open("Karis", after)
                        break
            return

        book = self.nearby_book()
        if book is None:
            return

        for event in events:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
                self.chests[book].handle_events(event)
                self.active_book = book
                self.chest_open_sfx.play()
                return

    def update(self, dt):
        if self.dialogue_active:
            self.dialogue.update(dt)
            return

        if self.reward.showing_reward:
            self.reward.update(dt)
            return

        if self.active_book is not None:
            chest = self.chests[self.active_book]
            animation = chest.animation
            if animation.current_frame_index < len(animation.frames) - 1:
                chest.update(dt)
            else:
                self.on_book_collected(self.active_book)
                self.reward.show_reward()
                self.reward_sfx.play()
                print(f"Reward acquired: Book {self.active_book}")
            return

        self.player.update(dt, floor=self.floor)
        x = self.player.hitbox.centerx
        dx = self.player.direction.x

        if self.entry_side == "left" and x <= 0 and dx < 0:
            self.on_exit()
        elif x >= WINDOW_WIDTH and dx > 0:
            if self.on_right_exit is not None:
                if self.reward_acquired:
                    self.on_right_exit()
            elif self.entry_side == "right":
                self.on_exit()


    def draw(self, screen):
        screen.blit(self.background, (0, 0))
        for chest in self.chests.values():
            screen.blit(chest.image, chest.rect)
        screen.blit(self.player.image, self.player.rect)
        pygame.draw.rect(screen, "yellow", self.player.hitbox, 2)

        if self.dialogue_active:
            self.dialogue.draw(screen)
            return

        if self.on_right_exit is not None and not self.reward_acquired:
            if self.player.hitbox.centerx >= WINDOW_WIDTH - 180:
                prompt_rect = self.locked_exit_prompt.get_rect(
                    bottomright=(WINDOW_WIDTH - 32, 610)
                )
                screen.blit(self.locked_exit_prompt, prompt_rect)

        book = self.nearby_book()
        if book is not None and self.active_book is None:
            chest_rect = self.chests[book].rect
            prompt = self.interact_prompts[book]
            prompt_rect = prompt.get_rect(midbottom=(chest_rect.centerx, chest_rect.top - 12))
            screen.blit(prompt, prompt_rect)

        if self.reward.showing_reward:
            screen.blit(self.reward_overlay, (0, 0))
            x, y = screen.get_rect().center

            title = self.reward_titles[self.active_book]
            title_rect = title.get_rect(center=(x, y - 160))
            prompt_rect = self.reward_prompt.get_rect(center=(x, y + 190))

            screen.blit(title, title_rect)
            self.reward.draw_reward(screen)
            screen.blit(self.reward_prompt, prompt_rect)
