from settings import COLORS, WINDOW_HEIGHT, WINDOW_WIDTH, pygame
from accounts import save_account, verify_account

def draw_menu_button(screen, rect, label, *, hovered, pressed):
    face = rect
    color = '#FF7828'
    if hovered:
        color = '#FF9144'
        if pressed:
            face = rect.move(0, 3)
            color = '#DB5919'

    pygame.draw.rect(screen, COLORS['text_shadow'], rect.move(0, 5), border_radius=14)
    pygame.draw.rect(screen, color, face, border_radius=14)
    screen.blit(label, label.get_rect(center=face.center))


class MenuPanel:
    SIGN_IN_FIELDS = ('Name', 'Learner Reference Number (LRN)', 'Password')
    FORM_FIELDS = {
        'Sign In': SIGN_IN_FIELDS,
        'Sign Up': (*SIGN_IN_FIELDS, 'Confirm Password'),
    }

    def __init__(
        self, title_font, body_font, *, hover_sfx, click_sfx, obtained_books,
        cleared_rooms, level_room_ids,
    ):
        self.title_font = title_font
        self.body_font = body_font
        self.name = None
        self.obtained_books = obtained_books
        self.cleared_rooms = cleared_rooms
        self.level_room_ids = level_room_ids
        self.signed_in_learner_id = None
        self.hover_sfx = hover_sfx
        self.click_sfx = click_sfx
        self.hovered_button = None

        self.rect = pygame.Rect(0, 0, 640, 484)
        self.rect.center = (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2)
        self.close_button = pygame.Rect(self.rect.right - 52, self.rect.top + 18, 34, 34)
        self.submit_button = pygame.Rect(0, 0, 232, 42)
        self.guest_button = pygame.Rect(0, 0, 232, 42)
        self.guest_button.midtop = (self.rect.centerx, self.rect.top + 379)
        self.field_labels = ()
        self.fields = []
        self.values = []
        self.focus = 0
        self.message = ''
        self.shade = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        self.shade.fill((25, 10, 4, 160))

    def open(self, name):
        self.name = name
        self.field_labels = self.FORM_FIELDS.get(name, ())
        self.message = ''
        if name == 'New Game':
            self.submit_button.center = (self.rect.centerx, self.rect.centery + 40)
        elif self.field_labels:
            self.fields = [
                pygame.Rect(self.rect.left + 36, self.rect.top + 111 + index * 69, 568, 36)
                for index in range(len(self.field_labels))
            ]
            submit_offset = 320 if name == 'Sign In' else 379
            self.submit_button.midtop = (self.rect.centerx, self.rect.top + submit_offset)
            self.values = [''] * len(self.fields)
            self.focus = 0
            pygame.key.start_text_input()

    def close(self):
        if self.field_labels:
            pygame.key.stop_text_input()
            self.field_labels = ()
            self.fields = []
            self.values = []
        self.name = None

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.close()
    
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.close_button.collidepoint(event.pos):
                self.close()

            elif self.name == 'New Game' and self.submit_button.collidepoint(event.pos):
                return 'confirm_new_game'
    
            elif self.field_labels:
                if self.submit_button.collidepoint(event.pos):
                    self.click_sfx.play()
                    return self.submit()
    
                if self.name == "Sign In" and self.guest_button.collidepoint(event.pos):
                    self.click_sfx.play()
                    self.close()
                    return "play_guest"
    
                for index, field in enumerate(self.fields):
                    if field.collidepoint(event.pos):
                        self.focus = index
                        break
                    
        elif self.field_labels:
            return self.handle_form_input(event)

    def update_hover(self):
        hovered = None
        if self.field_labels:
            mouse_pos = pygame.mouse.get_pos()
            if self.submit_button.collidepoint(mouse_pos):
                hovered = "submit"
            elif self.name == "Sign In" and self.guest_button.collidepoint(mouse_pos):
                hovered = "guest"

            if hovered is not None and hovered != self.hovered_button:
                self.hover_sfx.play()

            self.hovered_button = hovered
    
    def handle_form_input(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_TAB:
                direction = -1 if event.mod & pygame.KMOD_SHIFT else 1
                self.focus = (self.focus + direction) % len(self.fields)
    
            elif event.key == pygame.K_BACKSPACE:
                self.values[self.focus] = self.values[self.focus][:-1]
                self.message = ""
    
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self.submit()
    
        elif event.type == pygame.TEXTINPUT:
            typed = "".join(char for char in event.text if char.isprintable())
            if self.focus == 1:
                typed = "".join(char for char in typed if char in "0123456789")
    
            value = self.values[self.focus] + typed
            display = self.field_text(self.focus, value)
    
            if typed and self.body_font.size(display)[0] <= self.fields[self.focus].width - 28:
                self.values[self.focus] = value
                self.message = ""

    def submit(self):
        if not self.values[0].strip() or not all(self.values[1:]):
            self.message = 'Fill in all fields.'

        if self.name == "Sign Up":
            name, learner_id, password, confirm = self.values
            if password != confirm:
                self.message = "Passwords do not match"
                return

            try:
                saved = save_account(name.strip(), learner_id, password)
            except (OSError, ValueError):
                self.message = "Could not save the account."
                return

            if not saved:
                self.message = "That LRN already has an account."
                return

            self.message = "Account saved on this PC."
        else:
            name, learner_id, password = self.values

            try:
                signed_in = verify_account(name, learner_id, password)
            except (OSError, ValueError):
                self.message = "Could not read the saved account."
                return

            if signed_in:
                self.signed_in_learner_id = learner_id
                self.close()
                return "signed_in"

            self.message = "Name, LRN, or password is incorrect."
    
        self.values[2:] = [""] * (len(self.values) - 2)
        self.focus = 2

    @staticmethod
    def field_text(index, value):
        return '*' * len(value) if index >= 2 else value

    def draw(self, screen):
        screen.blit(self.shade, (0, 0))
        pygame.draw.rect(screen, COLORS['text_shadow'], self.rect.move(0, 6), border_radius=18)
        pygame.draw.rect(screen, '#FFDA9D', self.rect, border_radius=18)
        header = pygame.Rect(self.rect.left + 10, self.rect.top + 10, self.rect.width - 20, 50)
        pygame.draw.rect(screen, '#67321B', header, border_radius=12)
        label = self.title_font.render(self.name, True, COLORS['menu_text'])
        screen.blit(label, label.get_rect(center=header.center))
        self.draw_button(screen, self.close_button, 'X')

        if self.field_labels:
            self.draw_form(screen)
        elif self.name == 'Start':
            self.draw_start(screen)
        elif self.name == 'New Game':
            text = self.message or 'Reset your progress and start over?'
            label = self.body_font.render(text, True, COLORS['puzzle_text'])
            screen.blit(label, label.get_rect(center=self.rect.center))
            self.draw_button(screen, self.submit_button, 'Reset and Start')
        else:
            self.draw_progress(screen)

    def draw_button(self, screen, rect, text):
        hovered = rect.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(screen, '#FFB058' if hovered else '#FF9144', rect, border_radius=8)
        label = self.body_font.render(text, True, COLORS['puzzle_text'])
        screen.blit(label, label.get_rect(center=rect.center))

    def draw_form(self, screen):
        for index, (field, name, value) in enumerate(zip(self.fields, self.field_labels, self.values)):
            label = self.body_font.render(name, True, COLORS['puzzle_text'])
            screen.blit(label, label.get_rect(bottomleft=(field.left, field.top - 4)))
            pygame.draw.rect(screen, '#FFF5DF', field, border_radius=8)
            border = '#A54517' if index == self.focus else '#AE8054'
            pygame.draw.rect(screen, border, field, width=2, border_radius=8)
            text = self.body_font.render(self.field_text(index, value), True, COLORS['puzzle_text'])
            text_rect = text.get_rect(midleft=(field.left + 12, field.centery))
            screen.blit(text, text_rect)
            if index == self.focus:
                pygame.draw.line(
                    screen, border, (text_rect.right + 2, field.top + 8),
                    (text_rect.right + 2, field.bottom - 8), width=2,
                )

        self.draw_button(screen, self.submit_button, 'Log In' if self.name == 'Sign In' else 'Create Account')
        if self.name == 'Sign In':
            self.draw_button(screen, self.guest_button, 'Play as Guest')
        if self.message:
            message = self.body_font.render(self.message, True, '#8B2415')
            screen.blit(message, message.get_rect(midtop=(self.rect.centerx, self.rect.top + 434)))

    def draw_start(self, screen):
        card = self.rect.inflate(-72, -230)
        pygame.draw.rect(screen, '#F5BA72', card, border_radius=14)
        for text, font, offset in (
            ('LEVEL 1', self.body_font, 54),
            ('Pyramid Entrance', self.title_font, 109),
            ('Find the key and escape the chamber.', self.body_font, 163),
        ):
            label = font.render(text, True, COLORS['puzzle_text'])
            screen.blit(label, label.get_rect(center=(card.centerx, card.top + offset)))

    def draw_progress(self, screen):
        left = self.rect.left + 36
        for level in range(1, 9):
            y = self.rect.top + 91 + (level - 1) * 45
            label = self.body_font.render(f'Level {level}', True, COLORS['puzzle_text'])
            screen.blit(label, label.get_rect(midleft=(left, y)))
            track = pygame.Rect(left + 126, y - 7, 300, 14)
            pygame.draw.rect(screen, '#D5A46F', track, border_radius=7)
            pygame.draw.rect(screen, '#90633C', track, width=1, border_radius=7)
            text = 'Locked'
            room_ids = self.level_room_ids.get(level, set())
            if "escape" in room_ids:
                unlocked = {level - 1, level} <= self.obtained_books
            else:
                unlocked = level == 1 or level in self.obtained_books or level - 1 in self.obtained_books
            if unlocked:
                progress = 0.0
                if level in self.obtained_books and "escape" not in room_ids:
                    progress = 1.0
                elif room_ids:
                    cleared = room_ids.intersection(self.cleared_rooms.get(level, ()))
                    progress = len(cleared) / len(room_ids)

                fill = track.inflate(-4, -4)
                fill.width = round(fill.width * progress)
                if fill.width > 0:
                    pygame.draw.rect(screen, '#65A449', fill, border_radius=5)
                text = f'{progress:.0%}'
            state = self.body_font.render(text, True, COLORS['puzzle_text'])
            screen.blit(state, state.get_rect(midright=(self.rect.right - 36, y)))

class PauseMenu:
    def __init__(self, font, panel_image):
        self.active = False
        self.pressed_button = None

        self.shade = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        self.shade.fill((0, 0, 0, 170))

        self.panel = pygame.transform.smoothscale_by(panel_image, 0.67)
        self.panel_rect = self.panel.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2))

        self.buttons = {}
        for text, offset in (('Continue', -76), ('Restart', 0), ('Quit', 76)):
            rect = pygame.Rect(0, 0, 236, 54)
            rect.center = (self.panel_rect.centerx, self.panel_rect.centery + offset)
            label = font.render(text, True, COLORS['menu_text'])
            self.buttons[text] = (rect, label)

    def handle_events(self, events):
        for event in events:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.active = False
                self.pressed_button = None
                return 'Continue'

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.pressed_button = next(
                    (text for text, (rect, _) in self.buttons.items() if rect.collidepoint(event.pos)),
                    None,
                )
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                text = self.pressed_button
                self.pressed_button = None
                if text is not None and self.buttons[text][0].collidepoint(event.pos):
                    self.active = False
                    return text

    def draw(self, screen):
        if not self.active:
            return

        screen.blit(self.shade, (0, 0))
        screen.blit(self.panel, self.panel_rect)

        mouse_pos = pygame.mouse.get_pos()
        for text, (rect, label) in self.buttons.items():
            draw_menu_button(
                screen, rect, label,
                hovered=rect.collidepoint(mouse_pos),
                pressed=self.pressed_button == text,
            )
