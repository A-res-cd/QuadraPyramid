from settings import *
from math import sin, tau

class HUD:
    def __init__(self, gear, heart_active, heart_inactive, book):
        self.gear = pygame.transform.smoothscale(gear, (48, 48))
        self.gear_rect = self.gear.get_rect(topleft=(36,36))

        self.heart_full = pygame.transform.smoothscale(heart_active, (64, 64))
        self.heart_empty = pygame.transform.smoothscale(heart_inactive, (64, 64))

        self.book = pygame.transform.smoothscale(book, (80, 89))
        self.book_rect = self.book.get_rect(topleft=((WINDOW_WIDTH - 132, 132)))

    def handle_events(self, event):
        if event.type != pygame.MOUSEBUTTONUP or event.button != 1:
            return

        if self.gear_rect.collidepoint(event.pos):
            return "pause"

        if self.book_rect.collidepoint(event.pos):
            return "books"

    def draw(self, screen, scene_manager, *, main_menu, paused):
        

        scene = scene_manager.active_scene
        reward = getattr(scene, "reward", None)

        if (
            scene is main_menu
            or paused
            or scene_manager.pending_scene is not None
            or scene_manager.fade_alpha > 0
            or getattr(reward, "showing_reward", False)
            or getattr(scene, "dialogue_active", False)
            or getattr(scene, "blocks_hud", False)
        ):
            return

        mouse_pos = pygame.mouse.get_pos()
        seconds = pygame.time.get_ticks() / 1000
        debug_collision = getattr(scene, "debug_collision", False)

        for image, rect in ((self.gear, self.gear_rect), (self.book, self.book_rect)):
            offset_x = 0
            if rect.collidepoint(mouse_pos):
                offset_x = round(3 * sin(seconds * tau * 7))

            screen.blit(image, rect.move(offset_x, 0))
            if debug_collision:
                pygame.draw.rect(screen, "magenta", rect, 2)
            
        player = scene.player
        # screen.blit(self.gear, self.gear_rect)
        # screen.blit(self.book, self.book_rect)
        
        heart_width = self.heart_full.get_width()
        gap = 8
        row_width = player.max_health * heart_width + (player.max_health - 1) * gap
        start_x = screen.get_width() - 64 - row_width

        for index in range(player.max_health):
            heart = self.heart_full if index < player.health else self.heart_empty
            x = start_x + index * (heart_width + gap)
            rect = heart.get_rect(topleft=(x, 36))
            screen.blit(heart, rect)
            if debug_collision:
                pygame.draw.rect(screen, "white", rect, 2)
