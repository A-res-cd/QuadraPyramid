import json
import re

from settings import *
from animation import Animation
from support import folder_importer, ASSETS_FOLDER, load_image

SQUARE_ROOT_TAG = re.compile(r"\[\[sqrt:([^\[\]\n]+)\]\]")


def render_formula_line(font, text, ink):
    runs = []
    start = 0
    for match in SQUARE_ROOT_TAG.finditer(text):
        if match.start() > start:
            runs.append((font.render(text[start:match.start()], True, ink), False))
        runs.append((font.render(match.group(1), True, ink), True))
        start = match.end()
    if start < len(text):
        runs.append((font.render(text[start:], True, ink), False))

    hook_width = 12
    padding = 2
    bar_space = 5
    radical_width = hook_width + 2 * padding
    width = sum(run.get_width() + (radical_width if rooted else 0) for run, rooted in runs)
    text_height = max(run.get_height() for run, _ in runs)
    height = max(font.get_linesize(), bar_space + text_height)
    formula = pygame.Surface((width, height), pygame.SRCALPHA)
    x = 0
    for run, rooted in runs:
        if rooted:
            end = x + radical_width + run.get_width()
            pygame.draw.lines(
                formula, ink, False,
                [(x + 1, height - 10), (x + 4, height - 12),
                 (x + 7, height - 4), (x + hook_width, 2), (end - 2, 2)],
                2,
            )
            formula.blit(run, (x + hook_width + padding, bar_space))
            x = end
        else:
            formula.blit(run, (x, bar_space))
            x += run.get_width()
    return formula


def get_frame(sheet, column, *, columns):
    width, height = sheet.get_size()
    frame_width = width // columns

    frame = sheet.subsurface((
        column * frame_width,
        0,
        frame_width,
        height
    ))

    return pygame.transform.smoothscale_by(frame, 0.5)

def get_book_frame(sheet, column, row):
    frame_width = sheet.get_width() // 5
    frame_height = sheet.get_height() // 2

    return sheet.subsurface((
        column * frame_width,
        row * frame_height,
        frame_width,
        frame_height,
    ))

def load_books():
    books = {}

    for level in range(1, 9):
        folder = ("items", "books", f"level{level}")
        name = f"level-{level:02d}-book"
        lesson_path = ASSETS_FOLDER / "lessons" / f"book{level}-lesson.json"
        lesson = json.loads(lesson_path.read_text(encoding="utf-8"))
        
        books[level] = Book(
            level_number=level,
            title=f"Level {level}",
            cover=load_image(*folder, f"{name}-idle.png"),
            animation_path=(*folder, f"{name}.png"),
            reward_path=(*folder, f"{name}-show.png"),
            spreads=lesson["spreads"],
        )

    return books

class Item(pygame.sprite.Sprite):
    def __init__(self, name, pos, cols, sheet):
        super().__init__()
        self.name = name

        frames = [
            get_frame(sheet, column, columns=cols)
            for column in range(cols)
        ]

        self.animation = Animation(frames, frame_duration=0.25)

        self.image = self.animation.get_current_frame()
        self.rect = self.image.get_frect(midbottom=pos)

        # chest
        self.opened = False
        self.interaction_rect = pygame.FRect(0, 0, self.rect.width + 48, 48)
        self.interaction_rect.center = self.rect.midbottom

        self.showing_reward = False
        self.reveal_progress = 0.0

    def handle_events(self, event):
        if (
            self.name == "chest"
            and event.type == pygame.KEYDOWN
            and event.key == pygame.K_e
        ):
            self.opened = True

    def show_reward(self):
        self.showing_reward = True
        self.reveal_progress = 0.0

    def handle_reward_event(self, event):
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_e, pygame.K_ESCAPE):
            self.showing_reward = False

    def update(self, dt):
        self.animation.update(dt)
        self.image = self.animation.get_current_frame()

        if self.showing_reward:
            self.reveal_progress = min(1.0, self.reveal_progress + dt / 0.25)

    def draw_reward(self, screen):
        if self.showing_reward:
            scale = 220 / max(self.image.get_size())
            image = pygame.transform.scale_by(self.image, scale)

            x, y = screen.get_rect().center
            y += round(60 * (1- self.reveal_progress))
            screen.blit(image, image.get_rect(center=(x, y)))


class Book:
    def __init__(self, level_number, title, cover, animation_path, reward_path,spreads):
        self.level_number = level_number
        self.title = title
        self.cover = cover
        self.animation_path = animation_path
        self.reward_path = reward_path
        self.spreads = spreads

class BookInventory:
    FRAME_DURATION = 0.14
    BOOK_MARGIN = 50
    SQUARE_ROOT = SQUARE_ROOT_TAG

    def __init__(
        self, books, obtained_books, font, *,
        inventory_open_sfx, inventory_close_sfx, book_open_sfx, book_close_sfx, page_turn_sfx,
    ):
        self.books = books
        self.obtained_books = obtained_books
        self.inventory_open_sfx = inventory_open_sfx
        self.inventory_close_sfx = inventory_close_sfx
        self.book_open_sfx = book_open_sfx
        self.book_close_sfx = book_close_sfx
        self.page_turn_sfx = page_turn_sfx

        self.columns = 4
        self.rows = 2
        self.slot_rects = {}

        self.is_open = False
        self.selected_book = None
        self.frame_index = 0
        self.frame_time = 0.0
        self.spread_index = 0
        self.opening_images = []
        self.reading_bounds = None

        self.page_turn_images = []
        self.turn_time = 0.0
        self.pending_spread = None

        self.show_inventory_overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        self.show_inventory_overlay.fill((12, 9, 14, 235))

        self.font = font
        self.covers = {}
        self.silhouettes = {}

        self.prepared_book = None

        width, height, gap = 180, 208, 16
        grid_width = self.columns * width + (self.columns - 1)
        grid_height = self.rows * height + (self.rows - 1) * gap
        left = (WINDOW_WIDTH - grid_width) // 2
        top = (WINDOW_HEIGHT - grid_height) // 2

        for index, level in enumerate(sorted(self.books)):
            row, column = divmod(index, self.columns)
            x = left + column * (width + gap)
            y = top + row * (height + gap)
            self.slot_rects[level] = pygame.Rect(x, y, width, height)

            cover = pygame.transform.smoothscale(self.books[level].cover, (126, 140))
            self.covers[level] = cover

            silhouettes = cover.copy()
            silhouettes.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGB_MULT)
            self.silhouettes[level] = silhouettes

    def open(self):
        self.is_open = True
        self.inventory_open_sfx.play()

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.selected_book is None:
                self.is_open = False
                self.inventory_close_sfx.play()
            else:
                self.selected_book = None
                self.pending_spread = None
                self.book_close_sfx.play()
            return

        if self.selected_book is not None:
            if (event.type != pygame.KEYDOWN or self.frame_index < len(self.opening_images) - 1
                    or self.pending_spread is not None):
                return

            if event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                step = 1 if event.key == pygame.K_RIGHT else -1
                target = self.spread_index + step
                if 0 <= target < len(self.selected_book.spreads):
                    self.pending_spread = target
                    self.turn_time = 0.0
                    self.page_turn_sfx.play()
            return

        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for level_number, rect in self.slot_rects.items():
                if level_number in self.obtained_books and rect.collidepoint(event.pos):
                    self.select_book(self.books[level_number])
                    return

    def select_book(self, book):
        self.prepare_book_frames(book)
        self.selected_book = book
        self.frame_index = 0
        self.frame_time = 0.0
        self.spread_index = 0
        self.pending_spread = None
        self.turn_time = 0.0
        self.book_open_sfx.play()

    def prepare_book_frames(self, book):
        if book is self.prepared_book:
            return

        sheet = load_image(*book.animation_path)
        opening_frames = [get_book_frame(sheet, col, 0) for col in range(5)]
        page_turn_frames = [get_book_frame(sheet, col, 1) for col in range(5)]
        frames = opening_frames + page_turn_frames

        bounds = frames[0].get_bounding_rect().unionall(
            [frame.get_bounding_rect() for frame in frames[1:]]
        )
        open_top = opening_frames[-1].get_bounding_rect().top
        reading_scale = min(
            (WINDOW_WIDTH - 2 * self.BOOK_MARGIN) / bounds.width,
            (WINDOW_HEIGHT - 2 * self.BOOK_MARGIN) / (bounds.bottom - open_top),
        )
        animation_height = WINDOW_HEIGHT - self.BOOK_MARGIN - 12
        images = []
        for frame in frames:
            top = frame.get_bounding_rect().top
            crop = pygame.Rect(bounds.left, top, bounds.width, bounds.bottom - top)
            scale = min(reading_scale, animation_height / crop.height)
            images.append(pygame.transform.smoothscale_by(frame.subsurface(crop), scale))

        opening_count = len(opening_frames)
        self.opening_images = images[:opening_count]
        self.page_turn_images = images[opening_count:]
        self.reading_bounds = self.opening_images[-1].get_bounding_rect()
        self.prepared_book = book

    def update(self, dt):
        if self.selected_book is None:
            return

        if self.pending_spread is not None:
            self.turn_time += dt
            if self.turn_time >= len(self.page_turn_images) * self.FRAME_DURATION:
                self.spread_index = self.pending_spread
                self.pending_spread = None
            return

        self.frame_time += dt
        last_frame = len(self.opening_images) - 1
        self.frame_index = min(int(self.frame_time / self.FRAME_DURATION), last_frame)

    def draw(self, screen):
        if not self.is_open:
            return

        screen.blit(self.show_inventory_overlay, (0, 0))

        if self.selected_book is not None:
            self.draw_book(screen)
            return

        for level, rect in self.slot_rects.items():
            if level in self.obtained_books:
                image = self.covers[level]
            else:
                image = self.silhouettes[level]

            screen.blit(image, image.get_rect(midtop=(rect.centerx, rect.top + 12)))

            if level in self.obtained_books:
                text = self.books[level].title
            else:
                text = "???"

            label = self.font.render(text, True, "white")
            screen.blit(label, label.get_rect(midbottom=(rect.centerx, rect.bottom - 17)))

    def draw_book(self, screen):
        center_x = screen.get_width() // 2
        art_anchor = (center_x, screen.get_height() - self.BOOK_MARGIN)
        if self.pending_spread is not None:
            last_frame = len(self.page_turn_images) - 1
            index = min(int(self.turn_time / self.FRAME_DURATION), last_frame)
            if self.pending_spread < self.spread_index:
                index = last_frame - index
            frame = self.page_turn_images[index]
            screen.blit(frame, frame.get_rect(midbottom=art_anchor))
            return

        frame = self.opening_images[self.frame_index]
        frame_rect = frame.get_rect(midbottom=art_anchor)
        screen.blit(frame, frame_rect)
        if self.frame_index < len(self.opening_images) - 1:
            return

        book_rect = self.reading_bounds.move(frame_rect.left, frame_rect.top)
        spread = self.selected_book.spreads[self.spread_index]
        ink = "#3B2415"
        for offset, (side, inset) in enumerate((("left", 0.12), ("right", 0.56))):
            page = pygame.Rect(
                book_rect.left + round(book_rect.width * inset),
                book_rect.top + round(book_rect.height * 0.15),
                round(book_rect.width * 0.30),
                round(book_rect.height * 0.57),
            )
            text = self.render_lesson_page(spread[side], ink, page.width)
            old_clip = screen.get_clip()
            screen.set_clip(page.clip(old_clip))
            screen.blit(text, page.topleft)
            screen.set_clip(old_clip)

            number = str(self.spread_index * 2 + offset + 1)
            label = self.font.render(number, True, ink)
            screen.blit(label, label.get_rect(midtop=(page.centerx, page.bottom + 12)))

        controls = self.font.render("Left / Right to turn    Esc for books", True, "white")
        screen.blit(controls, controls.get_rect(midbottom=(center_x, screen.get_height() - 10)))

    def render_lesson_page(self, text, ink, width):
        if not self.SQUARE_ROOT.search(text):
            return self.font.render(text, True, ink, wraplength=width)

        lines = []
        for line in text.split("\n"):
            if self.SQUARE_ROOT.search(line):
                lines.append(self.render_formula_line(line, ink))
            else:
                lines.append(self.font.render(line or " ", True, ink, wraplength=width))

        page = pygame.Surface(
            (max(line.get_width() for line in lines), sum(line.get_height() for line in lines)),
            pygame.SRCALPHA,
        )
        y = 0
        for line in lines:
            page.blit(line, (0, y))
            y += line.get_height()
        return page

    def render_formula_line(self, text, ink):
        return render_formula_line(self.font, text, ink)
