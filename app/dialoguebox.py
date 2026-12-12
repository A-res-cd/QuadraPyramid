from settings import COLORS, pygame


class DialogueBox:
    def __init__(self, font, portraits, *, talk_sfx=None):
        self.talk_sfx = talk_sfx
        self.letters_since_blip = 0

        self.font = font
        self.portraits = portraits
        self.lines = ()
        self.index = 0
        self.continue_label = font.render("E  Continue", True, "#67321B")
        self.close_label = font.render("E  Close", True, "#67321B")

        self.letters_per_second = 35
        self.revealed = 0.0
        self.reveal_label = font.render("E  Show full line", True, "#67321B")

    @property
    def active(self):
        return self.index < len(self.lines)

    def open(self, speaker, lines):
        """Show a conversation made of (portrait index, text) pairs."""
        self.open_pages((speaker, portrait, text) for portrait, text in lines)

    def open_pages(self, pages):
        """Allow each page to display a different speaker and portrait."""
        pages = tuple(pages)
        labels = {speaker: self.font.render(speaker, True, COLORS["karis_name"])
                  for speaker in dict.fromkeys(page[0] for page in pages)}
        self.speaker_labels = tuple(labels[speaker] for speaker, _, _ in pages)
        self.lines = tuple((portrait, text) for _, portrait, text in pages)
        self.index = 0
        self.revealed = 0.0
        self.letters_since_blip = 0

    def update(self, dt):
        if not self.active:
            return
    
        _, text = self.lines[self.index]
        previous = int(self.revealed)
        self.revealed = min(
            len(text),
            self.revealed + self.letters_per_second * dt,
        )
    
        new_letters = text[previous:int(self.revealed)]
        self.letters_since_blip += sum(char.isalpha() for char in new_letters)
    
        if self.letters_since_blip >= 3:
            self.letters_since_blip %= 3
            if self.talk_sfx is not None:
                self.talk_sfx.play()

    def handle_events(self, events):
        if not self.active:
            return

        for event in events:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
                _, text = self.lines[self.index]

                if self.revealed < len(text):
                    self.revealed = float(len(text))
                else:
                    self.index += 1
                    self.revealed = 0.0

                break  # One action per press.

    def wrap_text(self, text, width):
        rows = []
        line = ""
        for word in text.split():
            candidate = f"{line} {word}" if line else word
            if line and self.font.size(candidate)[0] > width:
                rows.append(line)
                line = word
            else:
                line = candidate
        if line:
            rows.append(line)
        return rows

    def draw(self, screen):
        if not self.active:
            return

        portrait_index, text = self.lines[self.index]
        margin, padding = 28, 24
        width = min(1000, screen.get_width() - 2 * margin)
        rows = self.wrap_text(text, width - 2 * padding)
        line_height = self.font.get_linesize() + 4
        box = pygame.Rect(0, 0, width, max(116, len(rows) * line_height + 62))
        box.midbottom = (screen.get_width() // 2, screen.get_height() - margin)

        portrait = self.portraits[portrait_index]
        screen.blit(portrait, portrait.get_rect(bottomright=(box.right - padding, box.top + 6)))
        pygame.draw.rect(screen, COLORS["text_shadow"], box.move(0, 5), border_radius=13)
        pygame.draw.rect(screen, "#FFE3B3", box, border_radius=13)
        pygame.draw.rect(screen, "#A6622C", box, width=3, border_radius=13)

        speaker = self.speaker_labels[self.index]
        name_box = pygame.Rect(box.left + 14, box.top - 32, max(112, speaker.get_width() + 36), 38)
        pygame.draw.rect(screen, "#67321B", name_box, border_radius=8)
        pygame.draw.rect(screen, "#C58845", name_box, width=2, border_radius=8)
        screen.blit(speaker, speaker.get_rect(center=name_box.center))

        remaining = int(self.revealed)
        for index, row in enumerate(rows):
            if remaining <= 0:
                break

            label = self.font.render(row[:remaining], True, COLORS["body_text"])
            screen.blit(label, (box.left + padding, box.top + 22 + index * line_height))
            remaining -= len(row) + 1

        if self.revealed < len(text):
            hint = self.reveal_label
        elif self.index == len(self.lines) - 1:
            hint = self.close_label
        else:
            hint = self.continue_label

        screen.blit(hint, hint.get_rect(bottomright=(box.right - padding, box.bottom - 12)))
