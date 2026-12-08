import json

from dialoguebox import DialogueBox
from item import Item, get_frame
from scene_manager import SceneBurialRoom, SceneLevel1, SceneLevel2
from settings import WINDOW_WIDTH
from support import ASSETS_FOLDER, load_image

def load_level_data(level_number):
    path = ASSETS_FOLDER / "levels" / f"level{level_number}.json"
    return json.loads(path.read_text(encoding="utf-8"))

def load_level_room_ids(level_numbers):
    level_room_ids = {}
    for level_number in level_numbers:
        try:
            level_room_ids[level_number] = set(load_level_data(level_number)["rooms"])
        except FileNotFoundError:
            continue
    return level_room_ids

def create_level(game, level_number):
    if level_number == 1:
        return create_level_one(game)
    if level_number == 2:
        return create_level_two(game)

    raise ValueError(f"Level {level_number} is not implemented yet")

def enter_room(game, make_room, spawn_point):
    def load_next_room():
        room = make_room
        game.player.spawn_at(spawn_point)
        game.clock.tick()
        return room

    game.scene.fade_to(load_next_room)

def create_level_one(game, *, checkpoint=None):
    level_number = 1
    level_data = load_level_data(level_number)
    rooms = level_data["rooms"]

    book = game.book_objects[level_number]
    game.book_inventory.prepare_book_frames(book)

    dialogue = None
    if checkpoint is None:
        karis_sheet = game.karis["Karis"]
        portraits = [get_frame(karis_sheet, index, columns=5) for index in range(5)]
        dialogue = DialogueBox(game.panel_font, portraits, talk_sfx=game.audio['karis-talk'])

    def enter_room(room_id, position):
        room = build_room(room_id)
        room.room_id = room_id
        room.level_number = level_number

        game.player.spawn_at(position)
        game.clock.tick()
        return room

    def follow_exit(room_id, side):
        exit_data = rooms[room_id]["exits"][side]

        def load_next_room():
            next_room = enter_room(exit_data["room"], exit_data["spawn"])
            # The burial room is complete when the player collects its book.
            if room_id != "burial":
                game.cleared_rooms.setdefault(level_number, set()).add(room_id)
            game.save_checkpoint(next_room)
            return next_room

        game.scene.fade_to(load_next_room)

    def build_room(room_id):
        if room_id == "entrance":
            return entrance

        if room_id == "burial":
            reward = Item(
                "lesson_book", (0, 0), cols=8,
                sheet=load_image(*book.reward_path),
            )
            return SceneBurialRoom(
                game.font,
                load_image(rooms[room_id]["background"]),
                game.player,
                game.props["chest"],
                entry_side="left",
                on_exit=lambda: follow_exit(room_id, "left"),
                reward=reward,
                level_number=level_number,
                obtained_books=game.obtained_books,
                on_book_collected=game.record_book,
                chest_open_sfx=game.audio["chest-open"],
                reward_sfx=game.audio["item-reward-reveal"],
            )

        raise ValueError(f"Unknown Level {level_number} room: {room_id}")

    entrance = SceneLevel1(
        game.font,
        game.scene_background["level1_bg"],
        game.player,
        game.props["cage"],
        dialogue=dialogue,
        on_exit=lambda: follow_exit("entrance", "right"),
        cage_unlock_sfx=game.audio["cage-unlock"],
    )

    if checkpoint is None:
        room_id = level_data["start_room"]
        position = rooms[room_id]["spawn"]
    else:
        room_id = checkpoint["room"]
        position = checkpoint["position"]

    game.main_menu.bg_music.stop()
    return enter_room(room_id, position)

def create_level_two(game):
    game.book_inventory.prepare_book_frames(game.book_objects[2])
    level_room_bg = []

    level = SceneLevel2(
        game.font,
    )

    return level
