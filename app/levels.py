from dialoguebox import DialogueBox
from item import get_frame
from scene_manager import SceneLevel1
from settings import WINDOW_WIDTH


def create_level(game, level_number):
    if level_number == 1:
        return create_level_one(game)

    raise ValueError(f"Level {level_number} is not implemented yet")


def create_level_one(game):
    # Prepare the book while the screen is covered by the fade.
    game.book_inventory.prepare_book_frames(game.book_objects[1])
    karis_sheet = game.karis["Karis"]
    portraits = [get_frame(karis_sheet, index, columns=5) for index in range(5)]
    dialogue = DialogueBox(game.panel_font, portraits, talk_sfx=game.audio['karis-talk'])

    level = SceneLevel1(
        game.font,
        game.scene_background["level1_bg"],
        game.player,
        game.props["cage"],
        dialogue=dialogue,
        on_exit=lambda: game.open_burial_room(
            level,
            entry_side="left",
            return_pos=(WINDOW_WIDTH - 90, 705),
            level_number=1,
        ),
    )
    game.player.spawn_at(level.spawn_point)
    game.main_menu.bg_music.stop()
    game.clock.tick()  # Keep loading time out of the next frame's dt.
    return level
