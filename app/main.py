from random import choice, shuffle
from time import perf_counter

from settings import *
from support import *
from player import Player
from scene_manager import MainMenuScene, SceneBurialRoom, SceneManager
from item import Item, BookInventory, load_books
from levels import (
    LEVEL_ORDER_VERSION, create_level, load_level_data, load_level_room_ids,
    migrate_burial_checkpoint, migrate_level_order,
)
from menu_panels import PauseMenu
from hud import HUD
from logging import print_logging
from accounts import load_progress, save_progress


class Game:
    LAST_PLAYABLE_LEVEL = 8

    def __init__(self):
        pygame.init()
        self.display_surface = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SCALED | pygame.RESIZABLE)
        pygame.display.set_caption("Quadra Pyramid")
        self.clock = pygame.time.Clock()
        self.running = True
        self.load_assets()
        self.start_sounds = [self.audio[f"game-start-{index}"] for index in range(1, 4)]
        self.start_sound_order = []
        self.last_start_sound = None

        self.pause_menu = PauseMenu(self.font, self.ui_components["pause-panel"])

        self.learner_id = None
        self.obtained_books = set()
        self.checkpoint = None
        self.cleared_rooms = {}
        self.seen_dialogues = set()

        self.main_menu = MainMenuScene(
            self.font, self.scene_background['start_screen_bg'], self.panel_font, 
            hover_sfx=self.audio['ui-button-hover'], click_sfx=self.audio['ui-button-click'], 
            bg_music=self.audio['main-menu-theme-2'], # change number for other bg theme (1-3)
            on_start=self.play_from_menu,
            on_profile=self.load_profile,
            obtained_books=self.obtained_books,
            get_checkpoint=lambda: self.checkpoint,
            cleared_rooms=self.cleared_rooms,
            level_room_ids=load_level_room_ids(self.book_objects),
        )
        room_ambience = self.audio["torch-fire-loop"]
        room_ambience.set_volume(0.18)
        self.scene = SceneManager(self.main_menu, room_ambience=room_ambience)
        self.player = self.create_player()

        self.hud = HUD(self.ui_components['gear'], self.ui_components['heart'], self.ui_components['heart_empty'], self.ui_components['book'])

        self.book_inventory = BookInventory(
            self.book_objects, self.obtained_books, self.panel_font,
            inventory_open_sfx=self.audio["book-inventory-open"],
            inventory_close_sfx=self.audio["book-inventory-close"],
            book_open_sfx=self.audio["book-open"],
            book_close_sfx=self.audio["book-close"],
            page_turn_sfx=self.audio["book-page-turn"],
        )

        self.maze_layout_id = "classic"
        self.maze_seals = set()
        self.maze_question_decks = {}
        self.bridge_question_deck = []
        self.portal_question_deck = []
        self.mechanism_question_deck = []

    def load_profile(self, learner_id):
        name, books, checkpoint, cleared_rooms = None, set(), None, {}
        if learner_id is not None:
            name, books, checkpoint, cleared_rooms = load_progress(learner_id)

        self.learner_id = learner_id
        checkpoint = migrate_level_order(checkpoint, cleared_rooms)
        self.checkpoint = migrate_burial_checkpoint(checkpoint, books)
        self.seen_dialogues = set((self.checkpoint or {}).get("seen_dialogues", ()))
        self.obtained_books.clear()
        self.obtained_books.update(books)
        self.cleared_rooms.clear()
        self.cleared_rooms.update(cleared_rooms)
        return name

    def save_checkpoint(self, scene=None):
        if scene is None:
            scene = self.scene.active_scene
        room_id = getattr(scene, "room_id", None)

        if room_id is None or getattr(scene, "cage_locked", False):
            return

        position = getattr(scene, "checkpoint_position", self.player.ground_position)
        self.checkpoint = {
            "level": scene.level_number,
            "room": room_id,
            "position": list(position),
            "health": self.player.health,
            "maze_layout_id": self.maze_layout_id,
            "maze_seals": sorted(self.maze_seals),
            "seen_dialogues": sorted(self.seen_dialogues),
            "level_order": LEVEL_ORDER_VERSION,
        }

        if self.learner_id is not None:
            try:
                save_progress(self.learner_id, self.obtained_books, self.checkpoint, self.cleared_rooms)
            except (OSError, ValueError, KeyError) as error:
                print(f"Could not save progress: {error}")

    def record_book(self, level_number):
        self.obtained_books.add(level_number)
        self.save_checkpoint()

    def play_from_menu(self, action):
        checkpoint = self.checkpoint if action == "Continue" else None

        if action == "New Game":
            if self.learner_id is not None:
                try:
                    save_progress(self.learner_id, set(), None, {})
                except (OSError, ValueError, KeyError):
                    self.main_menu.panel.message = "Could not reset the save."
                    return

            self.obtained_books.clear()
            self.cleared_rooms.clear()
            self.checkpoint = None

        if action == "Continue" and checkpoint is None and 1 in self.obtained_books:
            checkpoint = {
                "level": 1,
                "room": "entrance",
                "position": [WINDOW_WIDTH - 90, 705]
            }

        if action in ("Start", "New Game"):
            maze_room = load_level_data(5)["rooms"]["minigame"]
            alternate_ids = maze_room.get("alternate_layouts", {})
            self.maze_layout_id = choice(("classic", *alternate_ids))
            print(f"Stone Maze layout: {self.maze_layout_id}")
        else:
            self.maze_layout_id = (checkpoint or {}).get("maze_layout_id", "classic")

        self.maze_seals = set((checkpoint or {}).get("maze_seals", ()))
        self.seen_dialogues = set((checkpoint or {}).get("seen_dialogues", ()))
        self.main_menu.panel.close()
        self.main_menu.refresh_play_buttons()
        self.player = self.create_player()

        if checkpoint is not None and 1 <= checkpoint["level"] <= self.LAST_PLAYABLE_LEVEL:
            saved_health = checkpoint.get("health", self.player.max_health)
            # Zero hearts means the player was quitting during the last-heart respawn.
            if saved_health > 0:
                self.player.health = min(saved_health, self.player.max_health)
            self.start_level(checkpoint["level"], checkpoint=checkpoint)
        else:
            self.start_level(1)

        self.play_start_sound()

    def play_start_sound(self):
        if not self.start_sound_order:
            self.start_sound_order = list(range(len(self.start_sounds)))
            shuffle(self.start_sound_order)
            if self.start_sound_order[-1] == self.last_start_sound:
                self.start_sound_order[-1], self.start_sound_order[0] = (
                    self.start_sound_order[0], self.start_sound_order[-1]
                )

        self.last_start_sound = self.start_sound_order.pop()
        self.start_sounds[self.last_start_sound].play()

    def create_player(self):
        return Player(
            (0, 0), self.player_image["player-idle"], self.player_image["player-walk"],
            self.player_image["player-jump"],
            jump_sfx=self.audio["player-jump"], hurt_sfx=self.audio["player-hurt"],
        )

    def load_assets(self):
        start_time = perf_counter()

        # backgrounds
        self.scene_background = folder_importer('assets', 'background')
        # player
        self.player_image = folder_importer('assets', 'character', 'player')
        # fonts
        self.font = font_importer('assets', 'fonts', scale=32)['Monocraft']
        self.panel_font = font_importer('assets', 'fonts', scale=20)['Monocraft']
        # audios
        self.audio = audio_importer('assets', 'audio')
        # props
        self.props = folder_importer('assets', 'props')
        # npc
        self.karis = folder_importer('assets', 'character', 'karis')
        # items
        self.book_objects = load_books()

        # ui
        self.ui_components = folder_importer('assets', 'ui')
        load_seconds = perf_counter() - start_time

        # debug
        print_logging({
            "Backgrounds": self.scene_background,
            "Player sprites": self.player_image,
            "Audio": self.audio,
            "Props": self.props,
            "Karis": self.karis,
            "UI": self.ui_components,
            "Book levels": self.book_objects,
        }, load_seconds)

    def load_scene(self, scene):
        self.active_scene = scene

    def start_level(self, level_number=1, *, checkpoint=None):
        self.scene.fade_to(lambda: create_level(self, level_number, checkpoint=checkpoint))

    def open_burial_room(self, source_room, *, entry_side, return_pos, level_number=1,):
        def return_to_source():
            self.player.spawn_at(return_pos)
            return source_room

        def create_room():
            book = self.book_objects[level_number]
            reward = Item("lesson_book", (0, 0), cols=8, sheet=load_image(*book.reward_path))
            room = SceneBurialRoom(
                self.font,
                self.scene_background["burial_chamber_bg"],
                self.player,
                self.props["chest"],
                entry_side=entry_side,
                on_exit=lambda: self.scene.fade_to(return_to_source),
                reward=reward,
                level_number=level_number,
                obtained_books=self.obtained_books,
                on_book_collected=self.record_book,
                chest_open_sfx=self.audio["chest-open"],
                reward_sfx=self.audio["item-reward-reveal"],
            )
            self.player.spawn_at(room.spawn_point)
            return room

        self.scene.fade_to(create_room)

    def return_to_main_menu(self, *, fade=False):
        def show_menu():
            self.main_menu.panel.close()
            self.main_menu.refresh_play_buttons()
            self.main_menu.bg_music.play(loops=-1)
            return self.main_menu

        self.save_checkpoint()
        if fade:
            self.scene.fade_to(show_menu)
        else:
            self.scene.switch(show_menu())

    def update_frame(self, events, dt):
        if self.pause_menu.active:
            action = self.pause_menu.handle_events(events)
            if action == 'Restart':
                level_number = getattr(self.scene.active_scene, "level_number", 1)
                self.player = self.create_player()
                self.start_level(level_number)
            elif action == 'Quit':
                self.return_to_main_menu()
            return

        if self.book_inventory.is_open:
            previous_book = self.book_inventory.selected_book

            for event in events:
                self.book_inventory.handle_event(event)
                if not self.book_inventory.is_open:
                    return

            selected_book = self.book_inventory.selected_book
            if selected_book is not None and selected_book is not previous_book:
                self.clock.tick()
                return

            self.book_inventory.update(dt)
            return

        active = self.scene.active_scene
        reward = getattr(active, "reward", None)

        can_use_hud = (
            active is not self.main_menu
            and self.scene.pending_scene is None
            and self.scene.fade_alpha == 0
            and not getattr(reward, "showing_reward", False)
            and not getattr(active, "dialogue_active", False)
            and not getattr(active, "blocks_hud", False)
        )

        if can_use_hud:
            for event in events:
                action = self.hud.handle_events(event)
                pressed_escape = event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE

                if action == "pause" or pressed_escape:
                    self.pause_menu.active = True
                    print("pause clicked")
                    return

                if action == "books":
                    self.book_inventory.open()
                    print("opened inventory")
                    return

        self.scene.handle_events(events)
        self.scene.update(dt)

    def run(self):

        while self.running:
            dt = self.clock.tick(FRAMERATE) / 1000
            events = pygame.event.get()
            
            if any(event.type == pygame.QUIT for event in events):
                self.running = False
                break

            self.update_frame(events, dt)

            # draw
            self.scene.draw(self.display_surface)
            self.hud.draw(self.display_surface, self.scene, main_menu=self.main_menu, paused=self.pause_menu.active)
            self.book_inventory.draw(self.display_surface)
            self.pause_menu.draw(self.display_surface)
            pygame.display.flip()

        pygame.quit()


if __name__ == '__main__':
    game = Game()
    game.run()
