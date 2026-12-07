import pygame
from os import walk
from os.path import join
from math import isfinite

WINDOW_WIDTH, WINDOW_HEIGHT = 1280, 720
FRAMERATE = 60
BG_COLOR = '#aaaaaa'

COLORS = {
    'menu_text': '#FFFDF5',
    'karis_name': '#DDFDFF',
    'body_text': '#050904',
    'puzzle_text': '#230500',
    'coin_rush_text': '#FFFCD2',
    'badge_text': '#FEFBF4',
    'formula_builder_text': '#FFFCEB',
    'ancient_mechanism_title': '#F4C444',
    'lost_kingdom_title': '#FBC433',
    'quest_title_highlight': '#FCD204',
    'quest_title_shade': '#FCAC03',
    'level_complete_text': '#FBBC12',
    'check_text': '#FCE454',
    'mechanism_timer': '#EA5236',
    'level_callout': '#CC130C',
    'quadra_logo_highlight': '#014491',
    'quadra_logo_shade': '#001453',
    'pyramid_logo_highlight': '#0062CC',
    'pyramid_logo_shade': '#0025A6',
    'logo_outline': '#FEFEFE',
    'text_shadow': '#0D0905',
}
