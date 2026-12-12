import json
from functools import cache
from random import shuffle

from dialoguebox import DialogueBox
from item import Item, get_frame
from minigames import (
    AncientMechanism, AnswerPortals, FactorBridge, FallingFireballs, FormulaBuilder, LavaCross, RelicRun,
    SceneMinigame, StoneMaze,
)
from scene_manager import SceneBurialRoom, SceneEntrance, SceneLevel1, SceneLevel2, ScenePyramidEscape
from settings import pygame
from support import ASSETS_FOLDER, load_image

LEVEL_ORDER_VERSION = 2

def load_level_data(level_number):
    path = ASSETS_FOLDER / "levels" / f"level{level_number}.json"
    return json.loads(path.read_text(encoding="utf-8"))

@cache
def load_question_data(minigame):
    path = ASSETS_FOLDER / "data" / f"{minigame}-questions.json"
    return json.loads(path.read_text(encoding="utf-8"))

def draw_questions(bank, deck, count):
    if len(bank) < count:
        raise ValueError(f"Need {count} questions for this round")

    questions = []
    while len(questions) < count:
        if not deck:
            deck.extend(bank)
            shuffle(deck)
        # A round that crosses a reshuffle still gets distinct questions.
        index = next(i for i, question in enumerate(deck) if question not in questions)
        questions.append(deck.pop(index))
    return questions

def load_level_room_ids(level_numbers):
    level_room_ids = {}
    for level_number in level_numbers:
        try:
            level_room_ids[level_number] = set(load_level_data(level_number)["rooms"])
        except FileNotFoundError:
            continue
        except json.JSONDecodeError as error:
            if error.doc.strip():
                raise
    return level_room_ids

def migrate_level_order(checkpoint, cleared_rooms):
    if checkpoint is None or checkpoint.get("level_order") == LEVEL_ORDER_VERSION:
        return checkpoint

    destinations = {4: 5, 3: 4}
    for old_level, new_level in destinations.items():
        if "minigame" in cleared_rooms.get(old_level, ()):
            cleared_rooms[old_level].remove("minigame")
            cleared_rooms.setdefault(new_level, set()).add("minigame")

    checkpoint = dict(checkpoint, level_order=LEVEL_ORDER_VERSION)
    if checkpoint["room"] == "minigame":
        checkpoint["level"] = destinations.get(checkpoint["level"], checkpoint["level"])
    return checkpoint

def migrate_burial_checkpoint(checkpoint, obtained_books):
    if checkpoint is None or checkpoint["level"] != 8:
        return checkpoint

    if 8 not in obtained_books and checkpoint["room"] != "escape":
        level, room_id = 7, "burial"
    elif checkpoint["room"] == "burial":
        level, room_id = 8, "escape"
    else:
        return checkpoint

    spawn = load_level_data(level)["rooms"][room_id]["spawn"]
    return dict(checkpoint, level=level, room=room_id, position=spawn)

def create_karis_dialogue(game):
    karis_sheet = game.karis["Karis"]
    portraits = [get_frame(karis_sheet, index, columns=5) for index in range(5)]
    return DialogueBox(game.panel_font, portraits, talk_sfx=game.audio.get("karis-talk"))

@cache
def load_karis_dialogues():
    path = ASSETS_FOLDER / "dialogue" / "karis.json"
    return json.loads(path.read_text(encoding="utf-8"))

def create_room_intro(game, level_number, room_id):
    script = load_karis_dialogues()[str(level_number)][room_id]
    dialogue_id = script.get("id", f"entrance:{level_number}")
    cage_intro = level_number == 1 and room_id == "entrance"
    if not cage_intro and (
        dialogue_id in game.seen_dialogues
        or room_id in game.cleared_rooms.get(level_number, ())
    ):
        return None

    dialogue = create_karis_dialogue(game)
    if cage_intro:
        silhouette = dialogue.portraits[0].copy()
        silhouette.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
        dialogue.portraits.append(silhouette)

    dialogue.open_pages(
        (
            page.get("speaker", "Karis"),
            -1 if page.get("portrait") == "silhouette" else 0,
            page["text"],
        )
        for page in script["pages"]
    )
    if not cage_intro:
        game.seen_dialogues.add(dialogue_id)
    return dialogue

def burial_dialogue_options(game, room_data, level_number):
    before = room_data.get("before_reward_dialogue", ())
    after = room_data.get("after_reward_dialogue", ())
    extras = room_data.get("extra_rewards", ())
    books = {level_number, *(entry["book"] for entry in extras)}
    if books <= game.obtained_books or not (before or after or any(
        entry.get("after_reward_dialogue") for entry in extras
    )):
        return {}

    return {
        "dialogue": create_karis_dialogue(game),
        "before_reward": [(0, line) for line in before],
        "after_reward": [(1, line) for line in after],
    }

def create_level(game, level_number, *, checkpoint=None):
    if level_number == 1:
        return create_level_one(game, checkpoint=checkpoint)
    if level_number == 2:
        return create_level_two(game, checkpoint=checkpoint)
    if level_number == 3:
        return create_level_three(game, checkpoint=checkpoint)
    if level_number == 4:
        return create_level_four(game, checkpoint=checkpoint)
    if level_number == 5:
        return create_level_five(game, checkpoint=checkpoint)
    if level_number == 6:
        return create_level_six(game, checkpoint=checkpoint)
    if level_number == 7:
        return create_level_seven(game, checkpoint=checkpoint)
    if level_number == 8:
        return create_level_eight(game, checkpoint=checkpoint)

    raise ValueError(f"Level {level_number} is not implemented yet")

def enter_exit_destination(game, level_number, exit_data, enter_room):
    destination_level = exit_data.get("level", level_number)
    if destination_level == level_number:
        return enter_room(exit_data["room"], exit_data["spawn"])

    arrival = {"room": exit_data["room"], "position": exit_data["spawn"]}
    return create_level(game, destination_level, checkpoint=arrival)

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

    dialogue = create_room_intro(game, level_number, "entrance") if checkpoint is None else None

    def enter_room(room_id, position):
        room = build_room(room_id)
        room.room_id = room_id
        room.level_number = level_number

        if isinstance(room, SceneMinigame):
            room.spawn_at(position)
        else:
            game.player.spawn_at(position)
        game.clock.tick()
        return room

    def follow_exit(room_id, side):
        exit_data = rooms[room_id]["exits"][side]

        def load_next_room():
            next_room = enter_exit_destination(game, level_number, exit_data, enter_room)
            # The burial room is complete when the player collects its book.
            if side == "right" and room_id in ("entrance", "minigame"):
                game.cleared_rooms.setdefault(level_number, set()).add(room_id)
            game.save_checkpoint(next_room)
            return next_room

        game.scene.fade_to(load_next_room)

    def build_room(room_id):
        if room_id == "entrance":
            return entrance

        if room_id == "minigame":
            def respawn_at_checkpoint():
                challenge.respawn()
                return scene

            challenge = LavaCross(
                rooms[room_id],
                game.player,
                on_burn_finished=lambda: game.scene.fade_to(respawn_at_checkpoint),
            )
            scene = SceneMinigame(
                challenge,
                on_complete=lambda: follow_exit(room_id, "right"),
                on_back=lambda: follow_exit(room_id, "left"),
                dialogue=create_room_intro(game, level_number, room_id),
                exit_sfx=game.audio["ui-button-click"],
            )
            return scene

        if room_id == "burial":
            reward = Item(
                "lesson_book", (0, 0), cols=8,
                sheet=load_image(*book.reward_path),
            )
            on_right_exit = None
            if "right" in rooms[room_id]["exits"]:
                on_right_exit = lambda: follow_exit(room_id, "right")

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
                on_right_exit=on_right_exit,
                **burial_dialogue_options(game, rooms[room_id], level_number),
            )

        raise ValueError(f"Unknown Level {level_number} room: {room_id}")

    entrance = SceneLevel1(
        rooms["entrance"],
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
        position = rooms[room_id]["spawn"] if room_id == "minigame" else checkpoint["position"]

    game.main_menu.bg_music.stop()
    return enter_room(room_id, position)

def create_level_two(game, *, checkpoint=None):
    level_number = 2
    level_data = load_level_data(level_number)
    rooms = level_data["rooms"]
    book = game.book_objects[level_number]
    game.book_inventory.prepare_book_frames(book)

    def enter_room(room_id, position):
        room_data = rooms[room_id]

        if room_id == "entrance":
            room = SceneLevel2(
                room_data,
                game.player,
                on_exit=lambda side: follow_exit(room_id, side),
                dialogue=create_room_intro(game, level_number, room_id),
            )

        elif room_id == "minigame":
            cleared = room_id in game.cleared_rooms.get(level_number, ())
            bank = load_question_data("factor-bridge")
            question = bank[0] if cleared else draw_questions(bank, game.bridge_question_deck, 1)[0]
            bridge = FactorBridge(
                room_data, game.player, game.panel_font, question,
                lever_sfx=game.audio["ui-button-click"], bridge_sfx=game.audio["cage-unlock"],
            )

            if cleared:
                bridge.restore_bridge()

            room = SceneMinigame(
                bridge,
                on_complete=lambda: follow_exit(room_id, "right"),
                on_back=lambda: follow_exit(room_id, "left"),
                dialogue=create_room_intro(game, level_number, room_id),
                exit_sfx=game.audio["ui-button-click"],
            )

        elif room_id == "burial":
            reward = Item(
                "lesson_book", (0, 0), cols=8,
                sheet=load_image(*book.reward_path),
            )
            on_right_exit = None
            if "right" in room_data["exits"]:
                on_right_exit = lambda: follow_exit(room_id, "right")
            room = SceneBurialRoom(
                game.font,
                load_image(room_data["background"]),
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
                on_right_exit=on_right_exit,
                **burial_dialogue_options(game, room_data, level_number),
            )

        else:
            raise ValueError(f"Unknown Level {level_number} room: {room_id}")

        room.room_id = room_id
        room.level_number = level_number

        if isinstance(room, SceneMinigame):
            room.spawn_at(position)
        else:
            game.player.spawn_at(position)

        game.clock.tick()
        return room

    def follow_exit(room_id, side):
        exit_data = rooms[room_id]["exits"][side]

        def load_next_room():
            next_room = enter_exit_destination(game, level_number, exit_data, enter_room)

            if side == "right" and room_id in ("entrance", "minigame"):
                game.cleared_rooms.setdefault(level_number, set()).add(room_id)

            game.save_checkpoint(next_room)
            return next_room

        game.scene.fade_to(load_next_room)

    if checkpoint is None:
        room_id = level_data["start_room"]
        position = rooms[room_id]["spawn"]
    else:
        room_id = checkpoint["room"]
        position = checkpoint["position"]

    game.main_menu.bg_music.stop()
    return enter_room(room_id, position)

def create_level_three(game, *, checkpoint=None):
    def build_minigame(background, room_data, on_death):
        cleared = "minigame" in game.cleared_rooms.get(3, ())
        bank = load_question_data("answer-portals")
        count = AnswerPortals.ROUND_LENGTH
        questions = bank[:count] if cleared else draw_questions(bank, game.portal_question_deck, count)
        portals = AnswerPortals(
            background, game.player, room_data, game.panel_font, questions, on_death=on_death,
            correct_sfx=game.audio["item-reward-reveal"],
        )
        if cleared:
            portals.restore_completion()
        return portals

    return create_level_with_intro(game, 3, checkpoint=checkpoint, build_minigame=build_minigame)


def create_level_four(game, *, checkpoint=None):
    def build_minigame(background, room_data, on_death):
        return FallingFireballs(
            background, game.player, room_data["spawn"], room_data["strike_positions"],
            on_death=on_death, warning_sfx=game.audio["ui-button-hover"],
        )

    return create_level_with_intro(game, 4, checkpoint=checkpoint, build_minigame=build_minigame)


def draw_stone_maze_questions(decks):
    banks = load_question_data("stone-maze")
    questions = {}
    for symbol, bank in banks.items():
        question, = draw_questions(bank["questions"], decks.setdefault(symbol, []), 1)
        questions[symbol] = {
            "name": bank["name"],
            "book": bank["book"],
            "topic": bank["topic"],
            **question,
        }
    return questions


def create_level_five(game, *, checkpoint=None):
    def build_minigame(background, room_data, on_death):
        layouts = {
            "classic": room_data["layout"],
            **room_data.get("alternate_layouts", {}),
        }
        maze_data = dict(room_data, layout=layouts.get(game.maze_layout_id, layouts["classic"]))
        questions = draw_stone_maze_questions(game.maze_question_decks)
        if "minigame" in game.cleared_rooms.get(5, ()):
            game.maze_seals.update(StoneMaze.SEALS)
        return StoneMaze(
            background, game.player, maze_data, questions, seals=game.maze_seals,
            on_death=on_death, question_sfx=game.audio["ui-button-click"],
            seal_sfx=game.audio["item-reward-reveal"],
        )

    return create_level_with_intro(game, 5, checkpoint=checkpoint, build_minigame=build_minigame)


def create_level_six(game, *, checkpoint=None):
    def build_minigame(background, room_data, on_death):
        relic_run = RelicRun(
            background, game.player, room_data, game.panel_font,
            on_death=on_death, chest_open_sfx=game.audio["chest-open"],
            relic_sfx=game.audio["item-reward-reveal"],
        )
        if "minigame" in game.cleared_rooms.get(6, ()):
            relic_run.restore_completion()
        return relic_run

    return create_level_with_intro(game, 6, checkpoint=checkpoint, build_minigame=build_minigame)


def create_level_seven(game, *, checkpoint=None):
    def build_minigame(background, room_data, _on_death):
        formula_builder = FormulaBuilder(
            background, game.player, room_data, game.panel_font, game.font,
            inspect_sfx=game.audio["ui-button-click"], unlock_sfx=game.audio["cage-unlock"],
        )
        if "minigame" in game.cleared_rooms.get(7, ()):
            formula_builder.restore_completion()
        return formula_builder

    return create_level_with_intro(game, 7, checkpoint=checkpoint, build_minigame=build_minigame)


def create_level_eight(game, *, checkpoint=None):
    def build_minigame(background, room_data, _on_death):
        mechanism = AncientMechanism(
            background, game.player, room_data, game.panel_font, game.font,
            plate_sfx=game.audio["ui-button-click"], gate_sfx=game.audio["cage-unlock"],
        )
        if "minigame" in game.cleared_rooms.get(8, ()):
            mechanism.restore_completion()
        return mechanism

    return create_level_with_intro(game, 8, checkpoint=checkpoint, build_minigame=build_minigame)


def create_level_with_intro(game, level_number, *, checkpoint=None, build_minigame=None):
    level_data = load_level_data(level_number)
    rooms = level_data["rooms"]
    book = game.book_objects[level_number]
    game.book_inventory.prepare_book_frames(book)

    def enter_room(room_id, position):
        room_data = rooms[room_id]
        background = load_image(room_data["background"])
        exits = room_data["exits"]
        on_right = (lambda: follow_exit(room_id, "right")) if "right" in exits else None
        on_left = (lambda: follow_exit(room_id, "left")) if "left" in exits else None

        if room_id == "entrance":
            room = SceneEntrance(
                background,
                game.player,
                on_exit=on_right,
                on_back=on_left,
                dialogue=create_room_intro(game, level_number, room_id),
            )
        elif room_id == "minigame" and build_minigame is not None:
            def respawn_at_checkpoint():
                challenge.respawn()
                game.save_checkpoint(room)
                return room

            challenge = build_minigame(
                background, room_data, lambda: game.scene.fade_to(respawn_at_checkpoint)
            )
            room = SceneMinigame(
                challenge,
                on_complete=on_right,
                on_back=on_left,
                dialogue=create_room_intro(game, level_number, room_id),
                exit_sfx=game.audio["ui-button-click"],
            )
        elif room_id == "burial":
            reward = Item(
                "lesson_book", (0, 0), cols=8,
                sheet=load_image(*book.reward_path),
            )
            extra_rewards = []
            for entry in room_data.get("extra_rewards", ()):
                extra_book = game.book_objects[entry["book"]]
                extra_reward = Item(
                    "lesson_book", (0, 0), cols=8,
                    sheet=load_image(*extra_book.reward_path),
                )
                after = [(1, line) for line in entry.get("after_reward_dialogue", ())]
                extra_rewards.append((entry["book"], extra_reward, entry["position"], after))
            room = SceneBurialRoom(
                game.font,
                background,
                game.player,
                game.props["chest"],
                entry_side="left",
                on_exit=on_left,
                reward=reward,
                level_number=level_number,
                obtained_books=game.obtained_books,
                on_book_collected=game.record_book,
                chest_open_sfx=game.audio["chest-open"],
                reward_sfx=game.audio["item-reward-reveal"],
                on_right_exit=on_right,
                chest_position=room_data.get("chest_position"),
                extra_rewards=extra_rewards,
                **burial_dialogue_options(game, room_data, level_number),
            )
        elif room_id == "escape":
            def finish_escape():
                game.scene.stop_room_ambience()
                game.audio["item-reward-reveal"].play()
                game.cleared_rooms.setdefault(level_number, set()).add(room_id)
                game.save_checkpoint(room)

            room = ScenePyramidEscape(
                background, game.player, room_data, game.panel_font, game.font,
                on_back=on_left,
                on_escape=finish_escape,
                on_menu=lambda: game.return_to_main_menu(fade=True),
                escaped=room_id in game.cleared_rooms.get(level_number, ()),
            )
        else:
            raise ValueError(f"Unknown Level {level_number} room: {room_id}")

        room.level_number = level_number
        room.room_id = room_id
        if isinstance(room, (SceneMinigame, ScenePyramidEscape)):
            room.spawn_at(position)
        else:
            game.player.spawn_at(position)
        game.clock.tick()
        return room

    def follow_exit(room_id, side):
        exit_data = rooms[room_id]["exits"][side]

        def load_next_room():
            room = enter_exit_destination(game, level_number, exit_data, enter_room)
            if side == "right" and room_id in ("entrance", "minigame"):
                game.cleared_rooms.setdefault(level_number, set()).add(room_id)
            game.save_checkpoint(room)
            return room

        game.scene.fade_to(load_next_room)

    if checkpoint is None:
        room_id = level_data["start_room"]
        position = rooms[room_id]["spawn"]
    else:
        room_id = checkpoint["room"]
        position = checkpoint["position"]

    game.main_menu.bg_music.stop()
    return enter_room(room_id, position)
