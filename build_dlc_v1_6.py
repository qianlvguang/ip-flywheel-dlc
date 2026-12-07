#!/usr/bin/env python3
"""Build DLC 1.6 (`packs/media_expand_v1_6`):

Focuses on the 12 priority templates (<48 images) plus ~45 high-impact thin
`media_anime_game` macros, with cross-pack SHA-256 deduplication, existing
submodule binding, Fandom Wiki pageimages, AniList, Steam, TVmaze, Commons,
iTunes, HTML, and Openverse fetchers.

Usage:
    python3 build_dlc_v1_6.py --audit-targets
    python3 build_dlc_v1_6.py --fetch [--only id1,id2]
    python3 build_dlc_v1_6.py --apply [--discard 3,17]
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

DLC_ROOT = Path(__file__).resolve().parent
PACK_DIR = DLC_ROOT / "packs" / "media_expand_v1_6"
IMAGES_DIR = PACK_DIR / "images"
STAGING_PATH = DLC_ROOT / ".staging_media_v1_6.json"
IP_FLYWHEEL_ROOT = DLC_ROOT.parent / "ip_flywheel"
STORE_DIR = IP_FLYWHEEL_ROOT / "store"
SHEETS_DIR = STORE_DIR / "contact_sheets"

USER_AGENT = "IPFlywheelDLC/1.6 (+https://github.com/qianlvguang/ip-flywheel-dlc)"

# ---------------------------------------------------------------------------
# Targets: Group A (12 Priority) + Group B (~45 High-Impact Thin Macros)
# ---------------------------------------------------------------------------
TARGETS: list[dict[str, Any]] = [
    # --- Group A: 12 Priority Templates ---
    {
        "doc_id": "kirby", "name_zh": "星之卡比", "name_en": "Kirby",
        "anilist_ids": [2390],
        "fandom_wikis": [{
            "domain": "kirby.fandom.com",
            "pages": [
                "Kirby", "King Dedede", "Meta Knight", "Bandana Waddle Dee",
                "Waddle Dee", "Magolor", "Elfilin", "Marx", "Galacta Knight", "Morpho Knight",
            ],
        }],
        "commons_categories": ["Kirby (series)"],
    },
    {
        "doc_id": "dandys_world", "name_zh": "丹迪的世界", "name_en": "Dandy's World",
        "fandom_wikis": [{
            "domain": "dandys-world-robloxhorror.fandom.com",
            "pages": [
                "Dandy", "Astro", "Pebble", "Shelly", "Sprout", "Vee", "Boxten",
                "Poppy", "Goob", "Scraps", "Shrimpo", "Toodles", "Glisten",
                "Rodger", "Teagan", "Cosmo", "Flutter", "Brightney",
            ],
        }],
        "openverse": ("\"Dandy's World\" roblox", ["dandy", "roblox"]),
    },
    {
        "doc_id": "thomasandfriends", "name_zh": "托马斯和他的朋友们", "name_en": "Thomas & Friends",
        "tvmaze_queries": ["Thomas & Friends"],
        "fandom_wikis": [{
            "domain": "ttte.fandom.com",
            "pages": [
                "Thomas", "Percy", "James", "Gordon", "Henry", "Edward",
                "Toby", "Emily", "Diesel", "Sir Topham Hatt", "Annie and Clarabel", "Harold",
            ],
        }],
        "commons_categories": ["Thomas & Friends"],
    },
    {
        "doc_id": "megaman", "name_zh": "洛克人", "name_en": "Mega Man",
        "steam_appids": [495050, 743890, 743900, 999020, 1798010, 1798020],
        "anilist_ids": [1710, 1835],
        "fandom_wikis": [{
            "domain": "megaman.fandom.com",
            "pages": [
                "Mega Man", "Mega Man X", "Proto Man", "Zero", "Dr. Wily",
                "Dr. Light", "Roll", "Bass", "Sigma", "Axl",
            ],
        }],
    },
    {
        "doc_id": "spirit", "name_zh": "小马王", "name_en": "Spirit: Stallion of the Cimarron",
        "tvmaze_queries": ["Spirit Riding Free", "Spirit Riding Free: Riding Academy", "Spirit Riding Free: Pony Tales"],
        "steam_appids": [1350720],
        "fandom_wikis": [{
            "domain": "spirit.fandom.com",
            "pages": [
                "Spirit", "Rain", "Little Creek", "Lucky Prescott", "Pru Granger",
                "Abigail Stone", "Chica Linda", "Boomerang", "Spirit Jr.",
            ],
        }],
    },
    {
        "doc_id": "scoobydoo", "name_zh": "史酷比", "name_en": "Scooby-Doo",
        "tvmaze_queries": [
            "Scooby-Doo, Where Are You!", "Scooby-Doo! Mystery Incorporated",
            "What's New, Scooby-Doo?", "Be Cool, Scooby-Doo!",
        ],
        "fandom_wikis": [{
            "domain": "scoobydoo.fandom.com",
            "pages": [
                "Scooby-Doo", "Shaggy Rogers", "Velma Dinkley", "Fred Jones",
                "Daphne Blake", "Scrappy-Doo", "Mystery Machine", "Hex Girls",
            ],
        }],
        "commons_categories": ["Scooby-Doo"],
    },
    {
        "doc_id": "thebadguys", "name_zh": "坏蛋联盟", "name_en": "The Bad Guys",
        "tvmaze_queries": ["The Bad Guys: Breaking In"],
        "fandom_wikis": [
            {
                "domain": "dreamworks.fandom.com",
                "pages": [
                    "Mr. Wolf", "Mr. Snake", "Mr. Piranha", "Mr. Shark", "Ms. Tarantula",
                    "Diane Foxington", "Professor Marmalade", "Chief Misty Luggins", "The Bad Guys",
                ],
            },
            {
                "domain": "the-bad-guys.fandom.com",
                "pages": [
                    "Mr. Wolf", "Mr. Snake", "Mr. Piranha", "Mr. Shark", "Ms. Tarantula",
                    "Diane Foxington", "Professor Marmalade", "Chief Misty Luggins",
                ],
            },
        ],
        "itunes_software": "The Bad Guys",
    },
    {
        "doc_id": "pinkpanther", "name_zh": "粉红豹", "name_en": "Pink Panther",
        "tvmaze_queries": ["The Pink Panther Show", "Pink Panther and Pals", "The Pink Panther"],
        "fandom_wikis": [{
            "domain": "pinkpanther.fandom.com",
            "pages": [
                "Pink Panther", "Inspector Clouseau", "Big Nose", "The Ant",
                "The Aardvark", "The Inspector", "Deux-Deux", "Hoot Kloot",
            ],
        }],
        "commons_categories": ["Pink Panther"],
    },
    {
        "doc_id": "monsterhigh", "name_zh": "精灵高中", "name_en": "Monster High",
        "tvmaze_queries": ["Monster High"],
        "steam_appids": [2562130],
        "fandom_wikis": [{
            "domain": "monsterhigh.fandom.com",
            "pages": [
                "Draculaura", "Frankie Stein", "Clawdeen Wolf", "Cleo de Nile",
                "Lagoona Blue", "Ghoulia Yelps", "Deuce Gorgon", "Abbey Bominable",
                "Spectra Vondergeist", "Toralei Stripe", "Twyla", "Operetta",
                "Rochelle Goyle", "Venus McFlytrap", "Robecca Steam",
            ],
        }],
    },
    {
        "doc_id": "junjiito", "name_zh": "伊藤润二", "name_en": "Junji Ito",
        "anilist_ids": [99940, 150653, 111314],
        "fandom_wikis": [{
            "domain": "junjiitomanga.fandom.com",
            "pages": [
                "Tomie Kawakami", "Souichi Tsujii", "Fuchi", "Kirie Goshima",
                "Shuichi Saito", "The Pretty Boy at the Crossroads", "Slug Girl", "Gyo",
            ],
        }],
    },
    {
        "doc_id": "monchhichi", "name_zh": "蒙奇奇", "name_en": "Monchhichi",
        "tvmaze_queries": ["Monchhichi Tribe", "Monchhichi"],
        "html_pages": [("https://www.monchhichi.co.jp/", "Monchhichi Official")],
        "commons_categories": ["Monchhichi"],
        "openverse": ("Monchhichi", ["monchhichi"]),
    },
    {
        "doc_id": "stealabrainrot", "name_zh": "Steal a Brainrot", "name_en": "Steal a Brainrot",
        "fandom_wikis": [
            {
                "domain": "steal-a-brainrot.fandom.com",
                "pages": [
                    "Tralalero Tralala", "Bombardiro Crocodilo", "Tung Tung Tung Sahur",
                    "Ballerina Cappuccina", "Cappuccino Assassino", "Brr Brr Patapim",
                    "Chimpanzini Bananini", "Lirili Larila", "Boneca Ambalabu",
                    "Trippi Troppi", "La Vacca Saturno Saturnita", "Frigo Camelo",
                    "Garamararam", "Orcalero Orcala", "Strawberry Elephant",
                ],
                "category": "Brainrots",
            },
            {
                "domain": "italianbrainrot.fandom.com",
                "pages": [
                    "Tralalero Tralala", "Bombardiro Crocodilo", "Tung Tung Tung Sahur",
                    "Ballerina Cappuccina", "Cappuccino Assassino", "Brr Brr Patapim",
                    "Chimpanzini Bananini", "Lirili Larila",
                ],
                "category": "Characters",
            },
        ],
    },

    # --- Group B: Western Animation / Film Franchises ---
    {
        "doc_id": "toy_story", "name_zh": "玩具总动员", "name_en": "Toy Story",
        "steam_appids": [300820],
        "tvmaze_queries": ["Forky Asks a Question"],
        "fandom_wikis": [{
            "domain": "pixar.fandom.com",
            "pages": [
                "Woody", "Buzz Lightyear", "Jessie", "Rex", "Hamm",
                "Slinky Dog", "Bo Peep", "Forky", "Bullseye", "Lotso",
            ],
        }],
    },
    {
        "doc_id": "frozen", "name_zh": "冰雪奇缘", "name_en": "Frozen (Disney)",
        "fandom_wikis": [{
            "domain": "disney.fandom.com",
            "pages": ["Elsa", "Anna", "Olaf", "Kristoff", "Sven", "Hans", "Marshmallow", "Bruni"],
        }],
        "commons_categories": ["Frozen (2013 film)"],
    },
    {
        "doc_id": "zootopia", "name_zh": "疯狂动物城", "name_en": "Zootopia",
        "tvmaze_queries": ["Zootopia+"],
        "fandom_wikis": [{
            "domain": "zootopia.fandom.com",
            "pages": [
                "Judy Hopps", "Nick Wilde", "Chief Bogo", "Flash", "Gazelle",
                "Clawhauser", "Bellwether", "Mr. Big", "Finnick", "Yax",
            ],
        }],
    },
    {
        "doc_id": "shrek", "name_zh": "怪物史莱克", "name_en": "Shrek",
        "fandom_wikis": [{
            "domain": "shrek.fandom.com",
            "pages": [
                "Shrek", "Donkey", "Princess Fiona", "Puss in Boots", "Lord Farquaad",
                "Gingerbread Man", "Dragon", "Pinocchio", "Fairy Godmother", "Prince Charming",
            ],
        }],
    },
    {
        "doc_id": "ice_age", "name_zh": "冰川时代", "name_en": "Ice Age",
        "steam_appids": [751060],
        "tvmaze_queries": ["Ice Age: Scrat Tales"],
        "fandom_wikis": [{
            "domain": "iceage.fandom.com",
            "pages": ["Scrat", "Manny", "Sid", "Diego", "Ellie", "Buck", "Crash and Eddie"],
        }],
    },
    {"doc_id": "spider_man", "name_zh": "蜘蛛侠", "name_en": "Spider-Man", "steam_appids": [1817070, 1817190, 2651280], "tvmaze_queries": ["The Spectacular Spider-Man", "Ultimate Spider-Man"]},
    {"doc_id": "barbie", "name_zh": "芭比", "name_en": "Barbie", "steam_appids": [2902020], "tvmaze_queries": ["Barbie: Life in the Dreamhouse", "Barbie Dreamhouse Adventures"]},
    {"doc_id": "ghostbusters", "name_zh": "抓鬼敢死队", "name_en": "Ghostbusters", "steam_appids": [1449280], "tvmaze_queries": ["The Real Ghostbusters"]},
    {"doc_id": "jurassic_park", "name_zh": "侏罗纪公园", "name_en": "Jurassic Park", "steam_appids": [1244460], "tvmaze_queries": ["Jurassic World: Camp Cretaceous", "Jurassic World: Chaos Theory"]},
    {"doc_id": "back_to_the_future", "name_zh": "回到未来", "name_en": "Back to the Future", "steam_appids": [31290], "tvmaze_queries": ["Back to the Future"]},
    {"doc_id": "dune", "name_zh": "沙丘", "name_en": "Dune", "steam_appids": [1605220, 1172710], "tvmaze_queries": ["Dune: Prophecy"]},
    {"doc_id": "alien_franchise", "name_zh": "异形", "name_en": "Alien (Franchise)", "steam_appids": [214490, 1150440]},
    {"doc_id": "predator_franchise", "name_zh": "铁血战士", "name_en": "Predator", "steam_appids": [1556200]},
    {"doc_id": "terminator_franchise", "name_zh": "终结者", "name_en": "Terminator", "steam_appids": [954740], "tvmaze_queries": ["Terminator: The Sarah Connor Chronicles", "Terminator Zero"]},
    {"doc_id": "indiana_jones", "name_zh": "夺宝奇兵", "name_en": "Indiana Jones", "steam_appids": [2677660, 32330]},
    {
        "doc_id": "pirates_of_the_caribbean", "name_zh": "加勒比海盗", "name_en": "Pirates of the Caribbean",
        "steam_appids": [311770],
        "fandom_wikis": [{
            "domain": "pirates.fandom.com",
            "pages": ["Jack Sparrow", "Davy Jones", "Hector Barbossa", "Will Turner", "Elizabeth Swann", "Black Pearl"],
        }],
    },
    {"doc_id": "the_hobbit", "name_zh": "霍比特人", "name_en": "The Hobbit", "steam_appids": [285160]},
    {"doc_id": "fast_and_furious", "name_zh": "速度与激情", "name_en": "Fast & Furious", "steam_appids": [678030], "tvmaze_queries": ["Fast & Furious Spy Racers"]},
    {"doc_id": "the_matrix", "name_zh": "黑客帝国", "name_en": "The Matrix", "anilist_ids": [1303]},
    {"doc_id": "itmovie", "name_zh": "小丑回魂 It", "name_en": "It", "tvmaze_queries": ["IT: Welcome to Derry", "It"]},
    {"doc_id": "underdog", "name_zh": "超狗任务 / 弱者超人", "name_en": "Underdog", "tvmaze_queries": ["Underdog"]},

    # --- Group B: Iconic Games, Mascots & Toys ---
    {"doc_id": "pac_man", "name_zh": "吃豆人", "name_en": "Pac-Man", "steam_appids": [1859470, 1665130, 441380], "tvmaze_queries": ["Pac-Man and the Ghostly Adventures"]},
    {"doc_id": "forza", "name_zh": "极限竞速", "name_en": "Forza", "steam_appids": [1551360, 1293830, 2440510]},
    {
        "doc_id": "donkey_kong", "name_zh": "大金刚", "name_en": "Donkey Kong",
        "tvmaze_queries": ["Donkey Kong Country"],
        "fandom_wikis": [{
            "domain": "donkeykong.fandom.com",
            "pages": ["Donkey Kong", "Diddy Kong", "Dixie Kong", "Cranky Kong", "King K. Rool", "Funky Kong", "Candy Kong"],
        }],
    },
    {
        "doc_id": "pikmin", "name_zh": "皮克敏", "name_en": "Pikmin",
        "fandom_wikis": [{
            "domain": "pikmin.fandom.com",
            "pages": [
                "Red Pikmin", "Blue Pikmin", "Yellow Pikmin", "Purple Pikmin", "White Pikmin",
                "Rock Pikmin", "Winged Pikmin", "Ice Pikmin", "Glow Pikmin",
                "Captain Olimar", "Oatchi", "Bulborb",
            ],
        }],
    },
    {
        "doc_id": "world_of_warcraft", "name_zh": "魔兽世界", "name_en": "World of Warcraft",
        "fandom_wikis": [{
            "domain": "wowpedia.fandom.com",
            "pages": [
                "Arthas Menethil", "Illidan Stormrage", "Sylvanas Windrunner", "Thrall",
                "Jaina Proudmoore", "Anduin Wrynn", "Varian Wrynn", "Ragnaros", "Deathwing",
            ],
        }],
    },
    {
        "doc_id": "fortnite", "name_zh": "堡垒之夜", "name_en": "Fortnite",
        "fandom_wikis": [{
            "domain": "fortnite.fandom.com",
            "pages": [
                "Jonesy", "Peely", "Fishstick", "Meowscles", "Midas",
                "Cuddle Team Leader", "Brite Bomber", "Raven", "Drift", "Hope",
            ],
        }],
    },
    {"doc_id": "hello_kitty", "name_zh": "凯蒂猫", "name_en": "Hello Kitty", "tvmaze_queries": ["Hello Kitty and Friends Supercute Adventures", "Hello Kitty's Furry Tale Theater"], "anilist_ids": [4006]},
    {"doc_id": "moomin", "name_zh": "姆明", "name_en": "Moomin", "anilist_ids": [2150], "tvmaze_queries": ["Moominvalley"]},
    {"doc_id": "paddington_bear", "name_zh": "帕丁顿熊", "name_en": "Paddington Bear", "tvmaze_queries": ["The Adventures of Paddington"]},
    {"doc_id": "peter_rabbit", "name_zh": "彼得兔", "name_en": "Peter Rabbit", "tvmaze_queries": ["Peter Rabbit"]},
    {"doc_id": "line_friends", "name_zh": "Line Friends（布朗熊）", "name_en": "Line Friends", "anilist_ids": [18155], "itunes_software": "LINE Friends"},
    {"doc_id": "mr_men_little_miss", "name_zh": "奇先生妙小姐", "name_en": "Mr. Men Little Miss", "tvmaze_queries": ["The Mr. Men Show"]},
    {"doc_id": "hot_wheels", "name_zh": "风火轮", "name_en": "Hot Wheels", "steam_appids": [1271700, 2051120], "tvmaze_queries": ["Hot Wheels Let's Race"]},
    {"doc_id": "monopoly", "name_zh": "大富翁", "name_en": "Monopoly", "steam_appids": [2827970, 562810]},
    {"doc_id": "legorelated", "name_zh": "乐高", "name_en": "LEGO", "steam_appids": [920210, 1544360], "tvmaze_queries": ["LEGO Ninjago"]},

    # --- Group B: Deepening Thin v1.5 / Existing Anime & Games ---
    {"doc_id": "cobra", "name_zh": "眼镜蛇 / 哥布拉", "name_en": "Cobra", "anilist_ids": [2451]},
    {"doc_id": "ohayou_spank", "name_zh": "早上好！斯潘克", "name_en": "Ohayou! Spank", "anilist_ids": [2911]},
    {"doc_id": "haikyuu", "name_zh": "排球少年！！", "name_en": "Haikyu!!", "anilist_ids": [20992, 21698, 106625]},
    {"doc_id": "fate_zero", "name_zh": "Fate/Zero", "name_en": "Fate/Zero", "anilist_ids": [11741]},
    {"doc_id": "code_geass", "name_zh": "反叛的鲁路修", "name_en": "Code Geass: Lelouch of the Rebellion", "anilist_ids": [2904]},
    {"doc_id": "madoka_magica", "name_zh": "魔法少女小圆", "name_en": "Puella Magi Madoka Magica", "anilist_ids": [11981]},
    {"doc_id": "violet_evergarden", "name_zh": "紫罗兰永恒花园", "name_en": "Violet Evergarden", "anilist_ids": [103047]},
    {"doc_id": "overlord", "name_zh": "不死者之王", "name_en": "Overlord", "anilist_ids": [98437, 101474]},
    {"doc_id": "slime_tensura", "name_zh": "关于我转生变成史莱姆这档事", "name_en": "That Time I Got Reincarnated as a Slime", "anilist_ids": [108511, 116742]},
    {"doc_id": "ghost_in_the_shell", "name_zh": "攻壳机动队", "name_en": "Ghost in the Shell", "anilist_ids": [467]},
    {"doc_id": "devil_may_cry", "name_zh": "鬼泣", "name_en": "Devil May Cry", "steam_appids": [631510, 329050]},
    {"doc_id": "monster_hunter", "name_zh": "怪物猎人", "name_en": "Monster Hunter", "steam_appids": [582010, 2246340]},
    {"doc_id": "persona_5", "name_zh": "女神异闻录5", "name_en": "Persona 5", "steam_appids": [1382330, 2254740]},
    {"doc_id": "final_fantasy", "name_zh": "最终幻想", "name_en": "Final Fantasy", "steam_appids": [637650, 39210]},
    {"doc_id": "assassins_creed", "name_zh": "刺客信条", "name_en": "Assassin's Creed", "steam_appids": [812140, 582160]},
    {"doc_id": "grand_theft_auto", "name_zh": "侠盗猎车手", "name_en": "Grand Theft Auto (GTA)", "steam_appids": [1547000, 12210]},
    # --- Additional High-Yield Sequels/Spin-offs for Thin v1.5 Macros ---
    {"doc_id": "cyberpunk_edgerunners", "name_zh": "赛博朋克：边缘行者", "name_en": "Cyberpunk: Edgerunners", "steam_appids": [1091500, 2138330]},
    {"doc_id": "the_witcher", "name_zh": "巫师", "name_en": "The Witcher", "steam_appids": [20920, 355880]},
    {"doc_id": "dark_souls", "name_zh": "黑暗之魂", "name_en": "Dark Souls", "steam_appids": [211420, 335300]},
    {"doc_id": "resident_evil", "name_zh": "生化危机", "name_en": "Resident Evil", "steam_appids": [418370, 952060]},
    {"doc_id": "god_of_war", "name_zh": "战神", "name_en": "God of War", "steam_appids": [2322010]},
    {"doc_id": "red_dead_redemption", "name_zh": "荒野大镖客", "name_en": "Red Dead Redemption", "steam_appids": [2668510]},
    {"doc_id": "elder_scrolls", "name_zh": "上古卷轴", "name_en": "The Elder Scrolls", "steam_appids": [22330, 22320]},
    {"doc_id": "half_life", "name_zh": "半条命", "name_en": "Half-Life", "steam_appids": [380, 420]},
    {"doc_id": "doom_eternal", "name_zh": "毁灭战士：永恒", "name_en": "DOOM Eternal", "steam_appids": [379720]},
    {"doc_id": "ori_blind_forest", "name_zh": "奥日与黑暗森林", "name_en": "Ori and the Blind Forest", "steam_appids": [1057090]},
    {"doc_id": "hades", "name_zh": "哈迪斯", "name_en": "Hades", "steam_appids": [1145350]},
    {"doc_id": "subnautica", "name_zh": "深海迷航", "name_en": "Subnautica", "steam_appids": [848450]},
    {"doc_id": "hollow_knight", "name_zh": "空洞骑士", "name_en": "Hollow Knight", "steam_appids": [1030300]},
    {"doc_id": "elden_ring", "name_zh": "艾尔登法环", "name_en": "Elden Ring", "steam_appids": [2778580]},
    # --- Group C: 16 Flagship Anime Deep Expansion ---
    {"doc_id": "naruto", "name_zh": "火影忍者", "name_en": "Naruto", "anilist_deep": [(1735, 6), (20, 4), (97938, 3)], "steam_appids": [349040, 1020790]},
    {"doc_id": "demon_slayer", "name_zh": "鬼灭之刃", "name_en": "Demon Slayer: Kimetsu no Yaiba", "anilist_deep": [(101922, 3), (142329, 2), (145139, 2)], "steam_appids": [1490890]},
    {"doc_id": "attack_on_titan", "name_zh": "进击的巨人", "name_en": "Attack on Titan", "anilist_deep": [(16498, 3), (110277, 3)], "steam_appids": [667890]},
    {"doc_id": "hunter_x_hunter", "name_zh": "全职猎人", "name_en": "Hunter x Hunter", "anilist_deep": [(11061, 4)]},
    {"doc_id": "jojos_bizarre_adventure", "name_zh": "JOJO的奇妙冒险", "name_en": "JoJo's Bizarre Adventure", "anilist_deep": [(14719, 2), (20474, 2), (21450, 2), (102883, 2)]},
    {"doc_id": "gintama", "name_zh": "银魂", "name_en": "Gintama", "anilist_deep": [(918, 4)]},
    {"doc_id": "fullmetal_alchemist", "name_zh": "钢之炼金术师", "name_en": "Fullmetal Alchemist", "anilist_deep": [(5114, 3)]},
    {"doc_id": "chainsawman", "name_zh": "电锯人", "name_en": "Chainsaw Man", "anilist_deep": [(127230, 3)]},
    {"doc_id": "jujutsukaisen", "name_zh": "咒术回战", "name_en": "Jujutsu Kaisen", "anilist_deep": [(113415, 3), (145064, 3)]},
    {"doc_id": "my_hero_academia", "name_zh": "我的英雄学院", "name_en": "My Hero Academia", "anilist_deep": [(21459, 3), (139630, 3)]},
    {"doc_id": "digimon", "name_zh": "数码宝贝", "name_en": "Digimon", "anilist_deep": [(552, 3), (874, 2)]},
    {"doc_id": "inuyasha", "name_zh": "犬夜叉", "name_en": "InuYasha", "anilist_deep": [(249, 3)]},
    {"doc_id": "sailor_moon", "name_zh": "美少女战士", "name_en": "Sailor Moon", "anilist_deep": [(530, 3)]},
    {"doc_id": "frieren", "name_zh": "葬送的芙莉莲", "name_en": "Frieren: Beyond Journey's End", "anilist_deep": [(154587, 3)]},
    {"doc_id": "spy_x_family", "name_zh": "间谍过家家", "name_en": "SPY x FAMILY", "anilist_deep": [(140960, 3)]},
    {"doc_id": "evangelion", "name_zh": "新世纪福音战士", "name_en": "Neon Genesis Evangelion", "anilist_deep": [(30, 2), (3785, 2)]},
]


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return s[:40] or "char"


def _norm_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def _load_all_docs() -> dict[str, dict[str, Any]]:
    docs: dict[str, dict[str, Any]] = {}
    for p in (
        STORE_DIR / "docs.jsonl",
        DLC_ROOT / "packs" / "server_docs_v1" / "dlc_docs.jsonl",
        DLC_ROOT / "packs" / "media_expand_v1_5" / "macros.jsonl",
    ):
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                docs[r["doc_id"]] = r
    return docs


def _load_existing_submodules() -> tuple[set[str], dict[str, dict[str, str]]]:
    subs: set[str] = set()
    by_parent: dict[str, dict[str, str]] = {}

    def _add(parent: str, did: str, *names: str) -> None:
        subs.add(did)
        if not parent:
            return
        pmap = by_parent.setdefault(parent, {})
        for nm in names:
            k = _norm_key(nm)
            if k:
                pmap.setdefault(k, did)

    docs_p = STORE_DIR / "docs.jsonl"
    if docs_p.is_file():
        for line in docs_p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("doc_level") == "submodule":
                    _add(
                        r.get("ip_doc_id") or "",
                        r["doc_id"],
                        r.get("name_en") or "",
                        r.get("name_zh") or "",
                        *(r.get("aliases") or []),
                    )
    for pack_dir in sorted((DLC_ROOT / "packs").iterdir()):
        if not pack_dir.is_dir() or pack_dir.name == "media_expand_v1_6":
            continue
        cp = pack_dir / "characters.jsonl"
        if not cp.is_file():
            continue
        for line in cp.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                _add(
                    r.get("ip_doc_id") or "",
                    r["doc_id"],
                    r.get("name_en") or "",
                    r.get("name_zh") or "",
                    *(r.get("aliases") or []),
                )
    return subs, by_parent


def _load_existing_shas() -> set[str]:
    shas: set[str] = set()
    for pack_dir in sorted((DLC_ROOT / "packs").iterdir()):
        if not pack_dir.is_dir() or pack_dir.name == "media_expand_v1_6":
            continue
        ap = pack_dir / "assets.jsonl"
        if ap.is_file():
            for line in ap.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    s = json.loads(line).get("sha256")
                    if s:
                        shas.add(s)
    l1_ap = STORE_DIR / "assets.jsonl"
    if l1_ap.is_file():
        for line in l1_ap.read_text(encoding="utf-8").splitlines():
            if line.strip():
                s = json.loads(line).get("sha256")
                if s:
                    shas.add(s)
    return shas


def audit_targets() -> dict[str, Any]:
    docs = _load_all_docs()
    missing: list[str] = []
    bad_cat: list[tuple[str, str]] = []
    seen_ids: set[str] = set()
    dups: list[str] = []
    for t in TARGETS:
        pid = t["doc_id"]
        if pid in seen_ids:
            dups.append(pid)
        seen_ids.add(pid)
        d = docs.get(pid)
        if not d:
            missing.append(pid)
        else:
            cat = d.get("category_type") or ""
            if cat not in ("media_anime_game", "celebrity_band_artist"):
                bad_cat.append((pid, cat))
    return {
        "targets_count": len(TARGETS),
        "missing": missing,
        "bad_cat": bad_cat,
        "duplicate_targets": dups,
    }


def _http_get_bytes(url: str, timeout: int = 20, data: bytes | None = None, headers: dict[str, str] | None = None) -> bytes:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _http_get_json(url: str, timeout: int = 20, data: bytes | None = None, headers: dict[str, str] | None = None) -> Any:
    return json.loads(_http_get_bytes(url, timeout=timeout, data=data, headers=headers).decode("utf-8", errors="replace"))


def _download_to_pack(image_url: str, ip_doc_id: str, min_dim: int = 180) -> tuple[str, str, int, int] | None:
    try:
        raw = _http_get_bytes(image_url, timeout=22)
    except Exception:
        return None
    if len(raw) < 4096 or len(raw) > 1_500_000:
        return None
    try:
        im = Image.open(io.BytesIO(raw))
        im.verify()
        im = Image.open(io.BytesIO(raw))
        w, h = im.size
    except Exception:
        return None
    if w < min_dim or h < min_dim:
        return None
    ext_map = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
    ext = ext_map.get(im.format or "")
    if not ext:
        return None
    digest = hashlib.sha256(raw).hexdigest()
    rel_path = f"images/{ip_doc_id}/{digest[:20]}.{ext}"
    out_path = PACK_DIR / rel_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(raw)
    return digest, rel_path, int(w), int(h)


def _bind_char_id(ip_doc_id: str, cname: str, by_parent: dict[str, dict[str, str]]) -> tuple[str, bool]:
    pmap = by_parent.get(ip_doc_id) or {}
    k = _norm_key(cname)
    if k and k in pmap:
        return pmap[k], True
    return f"{ip_doc_id}__{_slugify(cname)}", False


# ---------------------------------------------------------------------------
# Fetchers
# ---------------------------------------------------------------------------
def _fetch_anilist(ip_doc_id: str, title_zh: str, title_en: str, anilist_id: int, by_parent: dict[str, dict[str, str]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    query = """
    query ($id: Int) {
      Media(id: $id, type: ANIME) {
        siteUrl
        coverImage { extraLarge large }
        bannerImage
        characters(sort: ROLE, perPage: 16) {
          nodes {
            id
            siteUrl
            name { full native }
            image { large }
          }
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"id": anilist_id}}).encode("utf-8")
    res = None
    for attempt in range(2):
        try:
            res = _http_get_json(
                "https://graphql.anilist.co",
                data=payload,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
            )
            break
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:
                time.sleep(5.0)
                continue
            return [], []
        except Exception:
            return [], []
    if not res:
        return [], []
    media = ((res.get("data") or {}).get("Media")) or {}
    site_url = media.get("siteUrl") or f"https://anilist.co/anime/{anilist_id}"
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []

    cov = (media.get("coverImage") or {}).get("extraLarge") or (media.get("coverImage") or {}).get("large")
    if cov:
        cands.append({
            "doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方主视觉封面",
            "label": f"{title_zh} · 官方主视觉海报", "image_url": cov,
            "source_url": site_url, "source_name": "AniList",
        })
    ban = media.get("bannerImage")
    if ban:
        cands.append({
            "doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方横幅视觉",
            "label": f"{title_zh} · 官方宣传横幅", "image_url": ban,
            "source_url": site_url, "source_name": "AniList",
        })
    for ch in ((media.get("characters") or {}).get("nodes")) or []:
        cname = ((ch.get("name") or {}).get("full")) or ""
        cnative = ((ch.get("name") or {}).get("native")) or ""
        cimg = ((ch.get("image") or {}).get("large")) or ""
        csite = ch.get("siteUrl") or site_url
        if not cname or not cimg or "default.jpg" in cimg:
            continue
        sub_id, is_existing = _bind_char_id(ip_doc_id, cname, by_parent)
        if not is_existing:
            chars.append({
                "ip_doc_id": ip_doc_id,
                "doc_id": sub_id,
                "submodule_type": "character",
                "name_zh": cnative or cname,
                "name_en": cname,
                "aliases": [x for x in (cname, cnative) if x],
                "summary_text": f"《{title_zh}》（{title_en}）核心登场角色。",
                "work": title_en,
                "source_url": csite,
                "source_identity": f"anilist-character:{ch.get('id')}",
            })
        cands.append({
            "doc_id": sub_id, "kind": "character_portrait", "kind_label": "角色立绘",
            "label": f"{title_zh} · {cname}", "image_url": cimg,
            "source_url": csite, "source_name": "AniList",
        })
    time.sleep(0.75)
    return cands, chars


def _fetch_steam(ip_doc_id: str, title_zh: str, appids: list[int], limit: int = 16) -> list[dict[str, Any]]:
    cands: list[dict[str, Any]] = []
    for aid in appids:
        url = f"https://store.steampowered.com/api/appdetails?appids={aid}&l=schinese"
        try:
            data = _http_get_json(url, timeout=18)
        except Exception:
            continue
        entry = data.get(str(aid)) or {}
        if not entry.get("success"):
            continue
        info = entry.get("data") or {}
        store_url = f"https://store.steampowered.com/app/{aid}"
        hdr = info.get("header_image")
        if hdr and hdr.startswith("https://"):
            cands.append({
                "doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "Steam 官方主图",
                "label": f"{title_zh} · {info.get('name', '')} 主图", "image_url": hdr,
                "source_url": store_url, "source_name": "Steam",
            })
        for sc in (info.get("screenshots") or [])[:12]:
            u = sc.get("path_thumbnail") or sc.get("path_full") or ""
            if u.startswith("https://"):
                cands.append({
                    "doc_id": ip_doc_id, "kind": "screenshot", "kind_label": "实机画面截图",
                    "label": f"{title_zh} · 实机截图", "image_url": u,
                    "source_url": store_url, "source_name": "Steam",
                })
                if len(cands) >= limit:
                    return cands
        time.sleep(0.2)
    return cands[:limit]


def _fetch_tvmaze(ip_doc_id: str, title_zh: str, title_en: str, query: str, by_parent: dict[str, dict[str, str]], limit: int = 18) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    try:
        shows = _http_get_json(f"https://api.tvmaze.com/search/shows?q={urllib.parse.quote_plus(query)}", timeout=16)
    except Exception:
        return [], []
    if not shows:
        return [], []
    q_tokens = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 3]
    show = shows[0].get("show") or {}
    for row in shows[:5]:
        cand_show = row.get("show") or {}
        cand_name = (cand_show.get("name") or "").lower()
        if not q_tokens or any(t in cand_name for t in q_tokens):
            show = cand_show
            break
    sid = show.get("id")
    surl = show.get("url") or "https://www.tvmaze.com/"
    if not sid:
        return [], []
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []
    try:
        imgs = _http_get_json(f"https://api.tvmaze.com/shows/{sid}/images", timeout=15)
        for im in imgs[:6]:
            res_map = im.get("resolutions") or {}
            u = ((res_map.get("original") or {}).get("url")) or ((res_map.get("medium") or {}).get("url")) or ""
            if u.startswith("https://"):
                cands.append({
                    "doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方海报与剧照",
                    "label": f"{title_zh} · TVmaze ({im.get('type', 'poster')})", "image_url": u,
                    "source_url": surl, "source_name": "TVmaze",
                })
    except Exception:
        pass
    try:
        cast = _http_get_json(f"https://api.tvmaze.com/shows/{sid}/cast", timeout=15)
        seen_c: set[str] = set()
        for row in cast[:14]:
            ch = row.get("character") or {}
            cname = (ch.get("name") or "").strip()
            cimg = ((ch.get("image") or {}).get("medium")) or ((ch.get("image") or {}).get("original")) or ""
            if not cname or not cimg.startswith("https://") or cname in seen_c:
                continue
            seen_c.add(cname)
            sub_id, is_existing = _bind_char_id(ip_doc_id, cname, by_parent)
            if not is_existing:
                chars.append({
                    "ip_doc_id": ip_doc_id, "doc_id": sub_id, "submodule_type": "character",
                    "name_zh": cname, "name_en": cname, "aliases": [cname],
                    "summary_text": f"《{title_zh}》（{title_en}）登场角色。",
                    "work": title_en, "source_url": ch.get("url") or surl,
                    "source_identity": f"tvmaze-character:{ch.get('id')}",
                })
            cands.append({
                "doc_id": sub_id, "kind": "character_portrait", "kind_label": "角色剧照",
                "label": f"{title_zh} · {cname}", "image_url": cimg,
                "source_url": ch.get("url") or surl, "source_name": "TVmaze",
            })
    except Exception:
        pass
    return cands[:limit], chars


def _fetch_fandom_wiki(
    ip_doc_id: str,
    title_zh: str,
    title_en: str,
    domain: str,
    pages: list[str],
    by_parent: dict[str, dict[str, str]],
    category: str | None = None,
    limit: int = 18,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []
    seen_pages: set[str] = set()

    def _consume_pages_dict(pages_dict: dict[str, Any]) -> None:
        for p in pages_dict.values():
            title = (p.get("title") or "").strip()
            if not title or title in seen_pages:
                continue
            thumb = p.get("thumbnail") or {}
            src = thumb.get("source") or ""
            w = int(thumb.get("width") or 0)
            h = int(thumb.get("height") or 0)
            if not src.startswith("https://") or ".svg" in src.lower() or w < 180 or h < 180:
                continue
            seen_pages.add(title)
            page_url = f"https://{domain}/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
            sub_id, is_existing = _bind_char_id(ip_doc_id, title, by_parent)
            if not is_existing:
                chars.append({
                    "ip_doc_id": ip_doc_id, "doc_id": sub_id, "submodule_type": "character",
                    "name_zh": title, "name_en": title, "aliases": [title],
                    "summary_text": f"《{title_zh}》（{title_en}）角色/实体参考。",
                    "work": title_en, "source_url": page_url,
                    "source_identity": f"fandom:{domain}:{title}",
                })
            cands.append({
                "doc_id": sub_id, "kind": "character_portrait", "kind_label": "Wiki 角色图鉴",
                "label": f"{title_zh} · {title}", "image_url": src,
                "source_url": page_url, "source_name": f"Fandom ({domain.split('.')[0]})",
            })

    for i in range(0, len(pages), 20):
        chunk = pages[i : i + 20]
        qs = urllib.parse.urlencode({
            "action": "query",
            "titles": "|".join(chunk),
            "prop": "pageimages",
            "piprop": "thumbnail",
            "pithumbsize": "640",
            "redirects": "1",
            "format": "json",
        })
        try:
            data = _http_get_json(f"https://{domain}/api.php?{qs}", timeout=16)
            _consume_pages_dict(((data.get("query") or {}).get("pages")) or {})
        except Exception:
            pass
        time.sleep(0.15)

    if category and len(cands) < limit:
        qs = urllib.parse.urlencode({
            "action": "query",
            "generator": "categorymembers",
            "gcmtitle": f"Category:{category}",
            "gcmlimit": "25",
            "gcmnamespace": "0",
            "prop": "pageimages",
            "piprop": "thumbnail",
            "pithumbsize": "640",
            "format": "json",
        })
        try:
            data = _http_get_json(f"https://{domain}/api.php?{qs}", timeout=16)
            _consume_pages_dict(((data.get("query") or {}).get("pages")) or {})
        except Exception:
            pass

    return cands[:limit], chars


def _fetch_commons_category(ip_doc_id: str, title_zh: str, category: str, limit: int = 8) -> list[dict[str, Any]]:
    qs = urllib.parse.urlencode({
        "action": "query", "generator": "categorymembers", "gcmtitle": f"Category:{category}",
        "gcmtype": "file", "gcmlimit": str(min(limit * 2, 24)), "prop": "imageinfo",
        "iiprop": "url|size|mime", "iiurlwidth": "960", "format": "json",
    })
    try:
        data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{qs}", timeout=18)
    except Exception:
        return []
    pages = ((data.get("query") or {}).get("pages")) or {}
    out: list[dict[str, Any]] = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        mime = ii.get("mime") or ""
        if mime not in ("image/jpeg", "image/png", "image/webp"):
            continue
        u = ii.get("thumburl") or ii.get("url") or ""
        if not u.startswith("https://"):
            continue
        title = (p.get("title") or "").replace("File:", "").rsplit(".", 1)[0]
        out.append({
            "doc_id": ip_doc_id, "kind": "commons_reference", "kind_label": "Commons 实物与场景参考",
            "label": f"{title_zh} · {title[:48]}", "image_url": u,
            "source_url": ii.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/Category:{urllib.parse.quote(category.replace(' ', '_'))}",
            "source_name": "Wikimedia Commons",
        })
        if len(out) >= limit:
            break
    return out


def _fetch_itunes_software(ip_doc_id: str, title_zh: str, term: str, limit: int = 5) -> list[dict[str, Any]]:
    try:
        data = _http_get_json(f"https://itunes.apple.com/search?term={urllib.parse.quote_plus(term)}&entity=software&limit=4", timeout=15)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    for r in data.get("results") or []:
        tname = (r.get("trackName") or "").lower()
        if term.lower().split()[0] not in tname:
            continue
        for u in [r.get("artworkUrl512")] + list(r.get("screenshotUrls") or [])[:4]:
            if u and u.startswith("https://") and u not in seen_u:
                seen_u.add(u)
                out.append({
                    "doc_id": ip_doc_id, "kind": "official_app_visual", "kind_label": "官方应用视觉",
                    "label": f"{title_zh} · {r.get('trackName', term)[:40]}", "image_url": u,
                    "source_url": r.get("trackViewUrl") or "https://apps.apple.com/", "source_name": "App Store",
                })
                if len(out) >= limit:
                    return out
    return out


def _fetch_html_images(ip_doc_id: str, title_zh: str, page_url: str, source_name: str, limit: int = 6) -> list[dict[str, Any]]:
    try:
        html = _http_get_bytes(page_url, timeout=18).decode("utf-8", errors="replace")
    except Exception:
        return []
    raw_urls = re.findall(r'(?:src|data-src|content)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)(?:\?[^"\']*)?)["\']', html, re.I)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for u in raw_urls:
        full = urllib.parse.urljoin(page_url, u)
        if not full.startswith("https://") or full in seen:
            continue
        low = full.lower()
        if any(bad in low for bad in ("favicon", "sprite", "logo_w", "icon-", "banner_sp", "1x1", "pixel")):
            continue
        seen.add(full)
        out.append({
            "doc_id": ip_doc_id, "kind": "official_site", "kind_label": "官方网站视觉",
            "label": f"{title_zh} · {source_name}", "image_url": full,
            "source_url": page_url, "source_name": source_name,
        })
        if len(out) >= limit:
            break
    return out


def _fetch_openverse(ip_doc_id: str, title_zh: str, query: str, req_tokens: list[str], limit: int = 6) -> list[dict[str, Any]]:
    try:
        data = _http_get_json(f"https://api.openverse.org/v1/images/?q={urllib.parse.quote_plus(query)}&page_size=20", timeout=18)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for rec in data.get("results") or []:
        u = rec.get("url") or ""
        t = (rec.get("title") or "").strip()
        if not u.startswith("https://") or ".svg" in u.lower():
            continue
        if req_tokens and not any(tok in t.lower() for tok in req_tokens):
            continue
        out.append({
            "doc_id": ip_doc_id, "kind": "visual_reference", "kind_label": "开放图库参考",
            "label": f"{title_zh} · {t[:48] or query}", "image_url": u,
            "source_url": rec.get("foreign_landing_url") or u, "source_name": "Openverse",
        })
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------------------
# Contact Sheet Rendering
# ---------------------------------------------------------------------------
def _composite_white(im: Image.Image) -> Image.Image:
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        return bg
    return im.convert("RGB")


def _render_contact_sheets(items: list[dict[str, Any]], cols: int = 6, rows: int = 8, prefix: str = "dlc_v16_media_") -> list[str]:
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    for old in SHEETS_DIR.glob(f"{prefix}*.jpg"):
        old.unlink()
    per_sheet = cols * rows
    cell_w, cell_h = 260, 240
    img_h = 186
    written: list[str] = []
    font = ImageFont.load_default()
    total = max(1, math.ceil(len(items) / per_sheet))
    for s_idx in range(total):
        chunk = items[s_idx * per_sheet : (s_idx + 1) * per_sheet]
        canvas = Image.new("RGB", (cols * cell_w, rows * cell_h), (245, 245, 242))
        draw = ImageDraw.Draw(canvas)
        for local_i, item in enumerate(chunk):
            r, c = local_i // cols, local_i % cols
            x0, y0 = c * cell_w, r * cell_h
            try:
                im = _composite_white(Image.open(PACK_DIR / item["pack_rel_path"]))
                im.thumbnail((cell_w - 16, img_h - 10))
                canvas.paste(im, (x0 + (cell_w - im.width) // 2, y0 + 5 + (img_h - 10 - im.height) // 2))
            except Exception:
                draw.rectangle([x0 + 8, y0 + 8, x0 + cell_w - 8, y0 + img_h - 8], outline=(200, 60, 60))
            draw.rectangle([x0 + 2, y0 + 2, x0 + cell_w - 3, y0 + cell_h - 3], outline=(210, 210, 205))
            draw.text((x0 + 8, y0 + img_h + 1), f"[{item['cell_idx']}] {item['ip_doc_id']}"[:34], fill=(20, 20, 20), font=font)
            draw.text((x0 + 8, y0 + img_h + 16), f"{item['source_name'][:18]} | {item['width']}x{item['height']}"[:34], fill=(80, 80, 80), font=font)
            draw.text((x0 + 8, y0 + img_h + 31), item.get("label", "").split("·", 1)[-1].strip()[:34], fill=(110, 110, 110), font=font)
        out_path = SHEETS_DIR / f"{prefix}{s_idx + 1:02d}.jpg"
        canvas.save(out_path, format="JPEG", quality=88)
        written.append(str(out_path))
    return written


def _fetch_anilist_deep(ip_doc_id: str, title_zh: str, title_en: str, anilist_id: int, max_pages: int, by_parent: dict[str, dict[str, str]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    query = """
    query ($id: Int, $page: Int) {
      Media(id: $id, type: ANIME) {
        siteUrl
        coverImage { extraLarge large }
        bannerImage
        characters(sort: [FAVOURITES_DESC], page: $page, perPage: 25) {
          pageInfo { hasNextPage }
          nodes {
            id
            siteUrl
            name { full native }
            image { large }
          }
        }
      }
    }
    """
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []
    seen_char_ids: set[str] = set()
    for page in range(1, max_pages + 1):
        payload = json.dumps({"query": query, "variables": {"id": anilist_id, "page": page}}).encode("utf-8")
        res = None
        for attempt in range(2):
            try:
                res = _http_get_json(
                    "https://graphql.anilist.co",
                    data=payload,
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                )
                break
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt == 0:
                    time.sleep(6.0)
                    continue
                res = None
                break
            except Exception:
                res = None
                break
        if not res:
            break
        media = ((res.get("data") or {}).get("Media")) or {}
        site_url = media.get("siteUrl") or f"https://anilist.co/anime/{anilist_id}"
        if page == 1:
            cov = (media.get("coverImage") or {}).get("extraLarge") or (media.get("coverImage") or {}).get("large")
            if cov:
                cands.append({
                    "doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方主视觉封面",
                    "label": f"{title_zh} · 官方主视觉海报", "image_url": cov,
                    "source_url": site_url, "source_name": "AniList",
                })
            ban = media.get("bannerImage")
            if ban:
                cands.append({
                    "doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方横幅视觉",
                    "label": f"{title_zh} · 官方宣传横幅", "image_url": ban,
                    "source_url": site_url, "source_name": "AniList",
                })
        ch_conn = media.get("characters") or {}
        for ch in ch_conn.get("nodes") or []:
            cname = ((ch.get("name") or {}).get("full")) or ""
            cnative = ((ch.get("name") or {}).get("native")) or ""
            cimg = ((ch.get("image") or {}).get("large")) or ""
            csite = ch.get("siteUrl") or site_url
            if not cname or not cimg or "default.jpg" in cimg:
                continue
            sub_id, is_existing = _bind_char_id(ip_doc_id, cname, by_parent)
            if not is_existing and sub_id not in seen_char_ids:
                seen_char_ids.add(sub_id)
                chars.append({
                    "ip_doc_id": ip_doc_id,
                    "doc_id": sub_id,
                    "submodule_type": "character",
                    "name_zh": cnative or cname,
                    "name_en": cname,
                    "aliases": [x for x in (cname, cnative) if x],
                    "summary_text": f"《{title_zh}》（{title_en}）核心登场角色。",
                    "work": title_en,
                    "source_url": csite,
                    "source_identity": f"anilist-character:{ch.get('id')}",
                })
            cands.append({
                "doc_id": sub_id, "kind": "character_portrait", "kind_label": "角色立绘",
                "label": f"{title_zh} · {cname}", "image_url": cimg,
                "source_url": csite, "source_name": "AniList",
            })
        time.sleep(0.8)
        if not ((ch_conn.get("pageInfo") or {}).get("hasNextPage")):
            break
    return cands, chars


def _gather_target(spec: dict[str, Any], by_parent: dict[str, dict[str, str]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pid = spec["doc_id"]
    zh = spec["name_zh"]
    en = spec["name_en"]
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []

    for aid in spec.get("anilist_ids", []):
        ac, ach = _fetch_anilist(pid, zh, en, aid, by_parent)
        cands.extend(ac)
        chars.extend(ach)
    for aid, max_p in spec.get("anilist_deep", []):
        ac, ach = _fetch_anilist_deep(pid, zh, en, aid, max_p, by_parent)
        cands.extend(ac)
        chars.extend(ach)
    if "steam_appids" in spec:
        cands.extend(_fetch_steam(pid, zh, spec["steam_appids"], limit=18))
    for tq in spec.get("tvmaze_queries", []):
        tc, tch = _fetch_tvmaze(pid, zh, en, tq, by_parent, limit=18)
        cands.extend(tc)
        chars.extend(tch)
    for fw in spec.get("fandom_wikis", []):
        fc, fch = _fetch_fandom_wiki(pid, zh, en, fw["domain"], fw["pages"], by_parent, category=fw.get("category"), limit=20)
        cands.extend(fc)
        chars.extend(fch)
    for cat in spec.get("commons_categories", []):
        cands.extend(_fetch_commons_category(pid, zh, cat, limit=8))
    if "itunes_software" in spec:
        cands.extend(_fetch_itunes_software(pid, zh, spec["itunes_software"], limit=5))
    for purl, sname in spec.get("html_pages", []):
        cands.extend(_fetch_html_images(pid, zh, purl, sname, limit=6))
    if "openverse" in spec:
        oq, otoks = spec["openverse"]
        cands.extend(_fetch_openverse(pid, zh, oq, otoks, limit=6))
    return cands, chars


def fetch_all(only: set[str] | None = None) -> dict[str, Any]:
    docs_all = _load_all_docs()
    existing_subs, by_parent = _load_existing_submodules()
    seen_sha = _load_existing_shas()

    assets_out: list[dict[str, Any]] = []
    chars_by_id: dict[str, dict[str, Any]] = {}
    ip_counts: dict[str, int] = {}

    seeded_shas: set[str] = set()
    if STAGING_PATH.is_file() and only:
        prev = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
        for r in prev.get("assets", []):
            if (PACK_DIR / r["pack_rel_path"]).is_file():
                assets_out.append(r)
                seen_sha.add(r["sha256"])
                ip_counts[r["ip_doc_id"]] = ip_counts.get(r["ip_doc_id"], 0) + 1
        for c in prev.get("characters", []):
            chars_by_id[c["doc_id"]] = c
    elif (PACK_DIR / "assets.jsonl").is_file() and only:
        for line in (PACK_DIR / "assets.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if (PACK_DIR / r["pack_rel_path"]).is_file():
                assets_out.append(r)
                seen_sha.add(r["sha256"])
                seeded_shas.add(r["sha256"])
                ip_counts[r["ip_doc_id"]] = ip_counts.get(r["ip_doc_id"], 0) + 1
        if (PACK_DIR / "characters.jsonl").is_file():
            for line in (PACK_DIR / "characters.jsonl").read_text(encoding="utf-8").splitlines():
                if line.strip():
                    c = json.loads(line)
                    chars_by_id[c["doc_id"]] = c

    for spec in TARGETS:
        pid = spec["doc_id"]
        if only and pid not in only:
            continue
        cands, chars = _gather_target(spec, by_parent)
        for ch in chars:
            if ch["doc_id"] not in existing_subs and ch["doc_id"] not in docs_all and ch["doc_id"] not in chars_by_id:
                chars_by_id[ch["doc_id"]] = ch
        for cand in cands:
            dl = _download_to_pack(cand["image_url"], pid)
            if not dl:
                continue
            digest, rel_path, w, h = dl
            if digest in seen_sha:
                # Remove newly written file if it was a cross-pack duplicate not already referenced in assets_out
                if not any(a["pack_rel_path"] == rel_path for a in assets_out):
                    f = PACK_DIR / rel_path
                    if f.is_file():
                        f.unlink()
                continue
            seen_sha.add(digest)
            doc_id = cand["doc_id"]
            if doc_id != pid and doc_id not in chars_by_id and doc_id not in existing_subs:
                doc_id = pid
            assets_out.append({
                "ip_doc_id": pid,
                "doc_id": doc_id,
                "kind": cand["kind"],
                "kind_label": cand["kind_label"],
                "label": cand["label"],
                "work": spec["name_en"],
                "source_url": cand["source_url"],
                "image_url": cand["image_url"],
                "source_name": cand["source_name"],
                "width": w,
                "height": h,
                "sha256": digest,
                "pack_rel_path": rel_path,
                "verification": "visual_match",
                "rights": "reference_only_unverified_reuse",
            })
            ip_counts[pid] = ip_counts.get(pid, 0) + 1
        time.sleep(0.1)

    for i, r in enumerate(assets_out):
        r["cell_idx"] = i

    STAGING_PATH.write_text(
        json.dumps({"assets": assets_out, "characters": list(chars_by_id.values())}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    new_items = [r for r in assets_out if r["sha256"] not in seeded_shas]
    sheets = _render_contact_sheets(
        new_items if seeded_shas else assets_out,
        prefix="dlc_v16_deep_" if seeded_shas else "dlc_v16_media_",
    )
    return {
        "total_fetched": len(assets_out),
        "new_fetched": len(new_items),
        "characters_staged": len(chars_by_id),
        "ip_counts": ip_counts,
        "low_ips": [s["doc_id"] for s in TARGETS if ip_counts.get(s["doc_id"], 0) < 4],
        "sheets": sheets,
    }


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def apply_pack(discard_indices: set[int]) -> dict[str, Any]:
    if not STAGING_PATH.is_file():
        raise FileNotFoundError(f"Missing staging file: {STAGING_PATH}")
    staging = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
    kept_assets: list[dict[str, Any]] = []
    for row in staging.get("assets", []):
        if row["cell_idx"] in discard_indices:
            continue
        cleaned = {k: v for k, v in row.items() if k != "cell_idx"}
        kept_assets.append(cleaned)

    docs_all = _load_all_docs()
    kept_doc_ids = {r["doc_id"] for r in kept_assets}
    seen_char_ids: set[str] = set()
    kept_chars: list[dict[str, Any]] = []
    for c in staging.get("characters", []):
        cid = c["doc_id"]
        pid = c.get("ip_doc_id") or ""
        if cid not in kept_doc_ids or cid in seen_char_ids:
            continue
        if (docs_all.get(pid) or {}).get("category_type") != "media_anime_game":
            continue
        seen_char_ids.add(cid)
        kept_chars.append(c)

    kept_paths = {r["pack_rel_path"] for r in kept_assets}
    removed_files = 0
    if IMAGES_DIR.is_dir():
        for p in IMAGES_DIR.rglob("*"):
            if p.is_file():
                rel = str(p.relative_to(PACK_DIR))
                if rel not in kept_paths:
                    p.unlink()
                    removed_files += 1

    counts: dict[str, int] = {}
    for r in kept_assets:
        counts[r["ip_doc_id"]] = counts.get(r["ip_doc_id"], 0) + 1

    PACK_DIR.mkdir(parents=True, exist_ok=True)
    (PACK_DIR / "scope.json").write_text(json.dumps({
        "pack_id": "media_expand_v1_6",
        "version": "1.6.0",
        "description": "Priority thin template expansion (12 user-requested IPs) + 45+ thin media_anime_game macros, offline-bundled.",
        "entities": [{"doc_id": pid} for pid in counts],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    _write_jsonl(PACK_DIR / "macros.jsonl", [])
    _write_jsonl(PACK_DIR / "characters.jsonl", kept_chars)
    _write_jsonl(PACK_DIR / "names.jsonl", [])
    _write_jsonl(PACK_DIR / "identity_aliases.jsonl", [])
    _write_jsonl(PACK_DIR / "asset_reassignments.jsonl", [])
    _write_jsonl(PACK_DIR / "asset_exclusions.jsonl", [])
    _write_jsonl(PACK_DIR / "assets.jsonl", kept_assets)
    (PACK_DIR / "coverage.json").write_text(json.dumps({
        "pack_id": "media_expand_v1_6",
        "characters_count": len(kept_chars),
        "assets_count": len(kept_assets),
        "counts_by_ip": counts,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Media Expand Pack v1.6 (`media_expand_v1_6`)\n\n",
        "> **离线随包原图**：本包所有参考图均已随仓库直接附带在 `images/` 目录中（单文件 `< 1.5 MB`），无需联网下载。\n\n",
        f"聚焦 12 个重点薄弱模板与全库 `media_anime_game` 补厚，新增 **{len(kept_chars)} 个**角色子条目，共挂载 **{len(kept_assets)} 张**经 `6×8` 拼图视觉审计的参考图。\n\n",
        "| `ip_doc_id` | 名称 | 新增参考图 |\n|---|---|---:|\n",
    ]
    for s in TARGETS:
        pid = s["doc_id"]
        lines.append(f"| `{pid}` | {s['name_zh']} | {counts.get(pid, 0)} |\n")
    (PACK_DIR / "README.md").write_text("".join(lines), encoding="utf-8")

    STAGING_PATH.unlink()
    return {
        "characters_kept": len(kept_chars),
        "assets_kept": len(kept_assets),
        "orphans_removed": removed_files,
        "counts": counts,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit-targets", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--only", default="", help="Comma-separated doc_ids to re-fetch")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--discard", default="", help="Comma-separated cell_idx to discard")
    args = parser.parse_args()

    if args.audit_targets:
        print(json.dumps(audit_targets(), ensure_ascii=False, indent=2))
    elif args.fetch:
        only_set = {x.strip() for x in args.only.split(",") if x.strip()} or None
        print(json.dumps(fetch_all(only=only_set), ensure_ascii=False, indent=2))
    elif args.apply:
        discard_set = {int(x.strip()) for x in args.discard.split(",") if x.strip()}
        print(json.dumps(apply_pack(discard_set), ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
