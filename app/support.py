from settings import *
from pathlib import Path

ASSETS_FOLDER = Path(__file__).resolve().parents[1] / "assets"

def folder_importer(*path):
    surfaces = {}
    for folder_path, _, file_names in walk(join(*path)):
        for file_name in file_names:
            full_path = join(folder_path, file_name)
            surfaces[file_name.split('.')[0]] = pygame.image.load(full_path).convert_alpha()

    return surfaces

def audio_importer(*path):
    audios = {}
    for folder_path, _, file_names in walk(join(*path)):
        for file_name in file_names:
            audios[file_name.split('.')[0]] = pygame.mixer.Sound(join(folder_path, file_name))
            
    return audios

def font_importer(*path, scale):
    fonts = {}
    for folder_path, _, file_names in walk(join(*path)):
        for file_name in file_names:
            fonts[file_name.split('.')[0]] = pygame.font.Font(join(folder_path, file_name), scale)
    return fonts
    

def load_image(*parts):
    return pygame.image.load(ASSETS_FOLDER.joinpath(*parts)).convert_alpha()
