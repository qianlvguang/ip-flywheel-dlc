#!/usr/bin/env python3
"""Build DLC 1.7.3 (`packs/eval_51_expand_v1_7_3`):

Expand objective reference images for the 30 thin IPs among the 44 IPs
corresponding to the 51 online evaluation templates:
  - 24 general/media/sports-league IPs -> >= 100 unique verified match images
  - 6 brand/celebrity/artist/org/university IPs -> >= 64 unique verified match images

Usage:
    python3 build_dlc_v1_7_3.py --audit-targets
    python3 build_dlc_v1_7_3.py --fetch [--only id1,id2] [--resume]
    python3 build_dlc_v1_7_3.py --status
    python3 build_dlc_v1_7_3.py --render-sheets [--only id1,id2]
    python3 build_dlc_v1_7_3.py --apply [--discard 3,17] [--discard-file path]
"""
from __future__ import annotations

import argparse
import hashlib
import html as html_lib
import io
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageStat

DLC_ROOT = Path(__file__).resolve().parent
CODING_ROOT = DLC_ROOT.parent
FLYWHEEL_ROOT = CODING_ROOT / "ip_flywheel"
RUNTIME_DIR = Path(os.environ.get("IP_FLYWHEEL_RUNTIME") or (FLYWHEEL_ROOT / "runtime"))
PACK_ID = "eval_51_expand_v1_7_3"
PACK_DIR = DLC_ROOT / "packs" / PACK_ID
IMAGES_DIR = PACK_DIR / "images"

SCRATCH_DIR = Path("/Users/nitro/.gemini/antigravity/brain/aebc6c71-7ac9-44bf-80db-1ab3f6e75c4d/scratch")
STAGING_PATH = SCRATCH_DIR / "staging_v1_7_3.json"
SHEETS_DIR = SCRATCH_DIR / "contact_sheets_v1_7_3"

USER_AGENT = "IPFlywheelDLC/1.7.3 (+https://github.com/qianlvguang/ip-flywheel-dlc)"

COMMONS_BAD_TOKENS = (
    "logo", "wordmark", "flag_of_", "map_of_", "location_map", "blank",
    "placeholder", "wikimedia", "wikipedia", "disambig", "icon_",
    "svg_icon", "signature", "autograph", "grave", "tomb", "cemetery",
    "bus_stop", "street_sign", "highway", "map_", "diagram", "chart",
    "table", "graph", "ranking", "performance", "position", "history.png",
    "balans", "chant", "a6-ees", "park_and_ride", "bus_rally", "europeancupsemis",
)

# ---------------------------------------------------------------------------
# 30 Target IPs
# ---------------------------------------------------------------------------
TARGETS: list[dict[str, Any]] = [
    # --- Group 1: >= 100 unique match images (24 IPs) ---
    {
        "doc_id": "streetfighter", "name_zh": "街头霸王", "name_en": "Street Fighter", "target": 100, "buffer": 12,
        "steam_appids": [1364780, 310950, 586200],
        "jikan": [("anime", 876), ("manga", 1601)],
        "commons_categories": ["Street Fighter"],
    },
    {
        "doc_id": "chainsawman", "name_zh": "电锯人", "name_en": "Chainsaw Man", "target": 100, "buffer": 16,
        "anilist_ids": [127230, 105778],
        "jikan": [("anime", 44511), ("manga", 116778)],
        "itunes_media": [("Chainsaw Man", ("tvSeason", "ebook", "album"), 10)],
    },
    {
        "doc_id": "squishmallows", "name_zh": "Squishmallows", "name_en": "Squishmallows", "target": 100, "buffer": 16,
        "commons_categories": ["Squishmallows"],
        "commons_search": [("Squishmallows", 15)],
        "openverse": [("Squishmallows plush", ["squishmallow"], 15)],
        "itunes_media": [("Squishmallows", ("ebook", "software", "album"), 12)],
    },
    {
        "doc_id": "sevendeadlysins", "name_zh": "七大罪", "name_en": "The Seven Deadly Sins", "target": 100, "buffer": 26,
        "anilist_ids": [20789, 99539, 108928],
        "jikan": [("anime", 23755), ("manga", 44485)],
        "tvmaze_queries": [("The Seven Deadly Sins", 1, 12)],
    },
    {
        "doc_id": "minions", "name_zh": "小黄人 / 神偷奶爸", "name_en": "Minions", "target": 100, "buffer": 46,
        "tvmaze_queries": [("Saturday Morning Minions", 1, 15), ("Despicable Me", 1, 10)],
        "itunes_media": [
            ("Minions", ("movie", "tvSeason", "ebook", "software", "album"), 25),
            ("Despicable Me", ("movie", "tvSeason", "ebook", "software", "album"), 25),
        ],
        "commons_categories": ["Minions (Despicable Me)", "Despicable Me"],
        "commons_search": [("Minions Despicable Me", 15)],
        "openverse": [("Minions Despicable Me", ["minion"], 20)],
    },
    {
        "doc_id": "nhl", "name_zh": "NHL 国家冰球联盟", "name_en": "NHL", "target": 100, "buffer": 50,
        "commons_categories": [
            "National Hockey League", "NHL jerseys", "Stanley Cup",
            "Boston Bruins", "Toronto Maple Leafs", "Montreal Canadiens",
            "New York Rangers", "Chicago Blackhawks", "Detroit Red Wings",
            "Edmonton Oilers", "Pittsburgh Penguins", "Colorado Avalanche",
            "Vegas Golden Knights", "Tampa Bay Lightning", "Florida Panthers",
        ],
        "openverse": [("NHL hockey jersey", ["nhl", "hockey"], 12)],
    },
    {
        "doc_id": "kirby", "name_zh": "星之卡比", "name_en": "Kirby", "target": 100, "buffer": 54,
        "mediawiki_wikis": [
            {"api": "https://wikirby.com/w/api.php", "base": "https://wikirby.com/wiki/", "name": "WiKirby",
             "categories": ["Characters", "Copy Abilities", "Kirby games", "Enemies"]},
        ],
        "anilist_ids": [2390],
        "commons_categories": ["Kirby (series)"],
        "itunes_media": [("Kirby", ("ebook", "album"), 15)],
    },
    {
        "doc_id": "hatsune_miku", "name_zh": "初音未来", "name_en": "Hatsune Miku", "target": 100, "buffer": 54,
        "steam_appids": [1761390, 707300, 1874190],
        "vocadb_artist_id": 1,
        "commons_categories": ["Hatsune Miku"],
        "itunes_media": [("Hatsune Miku", ("album", "musicVideo", "software"), 20)],
    },
    {
        "doc_id": "zelda", "name_zh": "塞尔达传说", "name_en": "The Legend of Zelda", "target": 100, "buffer": 64,
        "mediawiki_wikis": [
            {"api": "https://zeldawiki.wiki/api.php", "base": "https://zeldawiki.wiki/wiki/", "name": "Zelda Wiki",
             "categories": ["Characters", "Enemies", "Bosses", "Items"]},
        ],
        "commons_categories": ["The Legend of Zelda"],
        "tvmaze_queries": [("The Legend of Zelda", 1, 15)],
        "itunes_media": [("Legend of Zelda", ("ebook", "album"), 15)],
    },
    {
        "doc_id": "thesimpsonver2", "name_zh": "辛普森一家", "name_en": "The Simpsons", "target": 100, "buffer": 70,
        "tvmaze_queries": [("The Simpsons", 1, 55)],
        "commons_categories": ["The Simpsons"],
        "itunes_media": [("The Simpsons", ("tvSeason", "movie", "ebook", "software"), 25)],
    },
    {
        "doc_id": "rilakkuma", "name_zh": "轻松熊", "name_en": "Rilakkuma", "target": 100, "buffer": 70,
        "tvmaze_queries": [("Rilakkuma and Kaoru", 1, 15), ("Rilakkuma's Theme Park Adventure", 1, 15)],
        "html_pages": [
            ("https://www.san-x.co.jp/rilakkuma/", "San-X Rilakkuma"),
            ("https://www.san-x.co.jp/blog/rilakkuma/", "San-X Rilakkuma Blog"),
        ],
        "commons_categories": ["Rilakkuma"],
        "commons_search": [("Rilakkuma", 25)],
        "itunes_media": [("Rilakkuma", ("ebook", "software", "album", "tvSeason"), 25)],
        "openverse": [("Rilakkuma", ["rilakkuma"], 20)],
    },
    {
        "doc_id": "meitanteikonan", "name_zh": "名侦探柯南", "name_en": "Detective Conan", "target": 100, "buffer": 70,
        "anilist_ids": [235, 779, 780, 1495, 1363, 1504],
        "jikan": [("anime", 235), ("manga", 1061)],
        "tvmaze_queries": [("Case Closed", 1, 20)],
        "commons_categories": ["Case Closed"],
    },
    {
        "doc_id": "strawberryshortcake", "name_zh": "草莓甜心", "name_en": "Strawberry Shortcake", "target": 100, "buffer": 70,
        "tvmaze_queries": [
            ("Strawberry Shortcake", 1, 20),
            ("Strawberry Shortcake's Berry Bitty Adventures", 1, 25),
            ("Strawberry Shortcake: Berry in the Big City", 1, 25),
        ],
        "itunes_media": [("Strawberry Shortcake", ("movie", "tvSeason", "ebook", "software", "album"), 35)],
        "google_books": [('"Strawberry Shortcake"', ["strawberry shortcake"], 25)],
        "commons_search": [("Strawberry Shortcake character", 12), ("Strawberry Shortcake doll", 12)],
        "openverse": [("Strawberry Shortcake doll", ["strawberry", "shortcake"], 15)],
        "archive_org": [('"Strawberry Shortcake" AND (doll OR cartoon OR book)', ["strawberry"], 20)],
    },
    {
        "doc_id": "miffyrabbit", "name_zh": "米菲兔", "name_en": "Miffy", "target": 100, "buffer": 70,
        "tvmaze_queries": [("Miffy and Friends", 1, 20), ("Miffy's Adventures Big and Small", 1, 25)],
        "commons_categories": ["Miffy", "Nijntje", "Miffy Museum"],
        "commons_search": [("Nijntje", 25), ("Miffy", 25)],
        "itunes_media": [("Miffy", ("tvSeason", "ebook", "software", "album"), 30)],
        "google_books": [('"Miffy" "Dick Bruna"', ["miffy"], 25)],
        "openverse": [("Miffy Nijntje", ["miffy"], 20), ("Nijntje", ["nijntje"], 20)],
    },
    {
        "doc_id": "coraline", "name_zh": "鬼妈妈", "name_en": "Coraline", "target": 100, "buffer": 70,
        "commons_categories": ["Coraline", "Coraline (film)", "Laika (company)"],
        "commons_search": [("Coraline", 20)],
        "itunes_media": [("Coraline", ("movie", "ebook", "audiobook", "album"), 25)],
        "google_books": [('"Coraline" "Neil Gaiman"', ["coraline"], 25)],
        "openverse": [("Coraline Laika", ["coraline"], 20), ("Coraline stop motion", ["coraline"], 15)],
        "archive_org": [('"Coraline" AND ("Neil Gaiman" OR "Laika" OR "Henry Selick")', ["coraline"], 20)],
        "flickr_tags": [("coraline,laika", ["coraline"], 15), ("coraline,doll", ["coraline"], 15)],
    },
    {
        "doc_id": "adventuretime", "name_zh": "探险活宝", "name_en": "Adventure Time", "target": 100, "buffer": 70,
        "tvmaze_queries": [
            ("Adventure Time", 1, 45),
            ("Adventure Time: Distant Lands", 1, 10),
            ("Adventure Time: Fionna & Cake", 1, 15),
        ],
        "steam_appids": [728240, 368220, 979060],
        "itunes_media": [("Adventure Time", ("tvSeason", "ebook", "album"), 25)],
        "commons_categories": ["Adventure Time"],
    },
    {
        "doc_id": "anpanman", "name_zh": "面包超人", "name_en": "Anpanman", "target": 100, "buffer": 70,
        "anilist_ids": [1960, 10306, 10307, 10308, 10309, 21210],
        "jikan": [("anime", 1960)],
        "commons_categories": ["Anpanman", "Anpanman Museum"],
        "commons_search": [("Anpanman", 20)],
        "itunes_media": [("Anpanman", ("album", "ebook", "movie"), 20)],
    },
    {
        "doc_id": "berserk", "name_zh": "剑风传奇", "name_en": "Berserk", "target": 100, "buffer": 70,
        "anilist_ids": [33, 21560, 30002, 10218, 12113, 12115],
        "jikan": [("manga", 2), ("anime", 33)],
        "steam_appids": [502280],
        "tvmaze_queries": [("Berserk", 2, 15)],
        "commons_categories": ["Berserk (manga)"],
    },
    {
        "doc_id": "dav_pilkey_dogman", "name_zh": "神探狗狗", "name_en": "Dav Pilkey / Dog Man", "target": 100, "buffer": 70,
        "steam_appids": [2954790],
        "itunes_media": [
            ("Dog Man", ("ebook", "audiobook", "movie", "software"), 25),
            ("Cat Kid Comic Club", ("ebook", "audiobook"), 15),
            ("Captain Underpants", ("movie", "tvSeason", "ebook", "software"), 25),
        ],
        "google_books": [
            ('"Dog Man" "Dav Pilkey"', ["dog man", "pilkey"], 25),
            ('"Cat Kid Comic Club" "Dav Pilkey"', ["cat kid", "pilkey"], 15),
        ],
        "tvmaze_queries": [("The Epic Tales of Captain Underpants", 1, 20)],
        "commons_search": [("Dog Man", 10), ("Dav Pilkey", 10)],
        "openverse": [("Dog Man Pilkey", ["dog man"], 12)],
    },
    {
        "doc_id": "amongus", "name_zh": "太空狼人杀", "name_en": "Among Us", "target": 100, "buffer": 70,
        "steam_appids": [945360, 1849900],
        "itunes_media": [("Among Us", ("software", "ebook", "album"), 25)],
        "html_pages": [("https://www.innersloth.com/games/among-us/", "Innersloth Among Us")],
        "commons_categories": ["Among Us"],
        "commons_search": [("Among Us", 20)],
        "openverse": [("Among Us crewmate", ["among us"], 20), ("Among Us game", ["among us"], 15)],
        "google_books": [('"Among Us"', ["among us"], 15)],
    },
    {
        "doc_id": "crayonshinchan", "name_zh": "蜡笔小新", "name_en": "Crayon Shin-chan", "target": 100, "buffer": 70,
        "anilist_ids": [966, 8360, 8361, 8362, 8363, 8364],
        "jikan": [("anime", 966), ("manga", 2435)],
        "tvmaze_queries": [("Crayon Shin-chan", 1, 20)],
        "commons_categories": ["Crayon Shin-chan"],
        "steam_appids": [2061250, 2699820],
    },
    {
        "doc_id": "lupinthethird", "name_zh": "鲁邦三世", "name_en": "Lupin III", "target": 100, "buffer": 70,
        "anilist_ids": [1412, 1425, 20906, 100957, 134241],
        "jikan": [("anime", 1412), ("anime", 1425)],
        "tvmaze_queries": [("Lupin the Third", 1, 20), ("Lupin III", 1, 20)],
        "commons_categories": ["Lupin III"],
    },
    {
        "doc_id": "sesame_street", "name_zh": "芝麻街", "name_en": "Sesame Street", "target": 100, "buffer": 105,
        "tvmaze_queries": [
            ("Sesame Street", 1, 50),
            ("Elmo's World", 1, 15),
            ("Sesame Street Mecha Builders", 1, 15),
        ],
        "commons_categories": [
            "Sesame Street", "Elmo", "Big Bird", "Cookie Monster",
            "Oscar the Grouch", "Bert and Ernie", "Grover", "Sesame Place",
        ],
        "itunes_media": [("Sesame Street", ("tvSeason", "movie", "ebook", "album", "software"), 25)],
        "openverse": [("Sesame Street", ["sesame street"], 15)],
    },
    {
        "doc_id": "annabelle", "name_zh": "安娜贝尔", "name_en": "Annabelle", "target": 85, "buffer": 115,
        "itunes_media": [
            ("Annabelle", ("movie",), 15),
            ("Annabelle: Creation", ("movie",), 10),
            ("Annabelle Comes Home", ("movie",), 10),
            ("The Conjuring", ("movie",), 15),
            ("Annabelle Joseph Bishara", ("album",), 10),
            ("The Conjuring Joseph Bishara", ("album",), 10),
        ],
        "shopify_stores": [
            ("https://trickortreatstudios.com", "annabelle", "Trick or Treat Studios"),
            ("https://horrormerchstore.com", "annabelle", "Horror Merch Store"),
            ("https://www.madabouthorror.co.uk", "annabelle", "Mad About Horror"),
            ("https://www.fright-rags.com", "annabelle", "Fright-Rags"),
            ("https://cavitycolors.com", "annabelle", "Cavity Colors"),
            ("https://www.mezcotoyz.com", "annabelle", "Mezco Toyz"),
            ("https://store.necaonline.com", "annabelle", "NECA Store"),
            ("https://www.funkoeurope.com", "annabelle", "Funko Europe"),
        ],
        "html_pages": [
            ("https://www.warnerbros.com/movies/annabelle", "Warner Bros Annabelle"),
            ("https://www.warnerbros.com/movies/annabelle-creation", "Warner Bros Annabelle Creation"),
            ("https://www.warnerbros.com/movies/annabelle-comes-home", "Warner Bros Annabelle Comes Home"),
        ],
        "openverse": [
            ("Annabelle Comes Home", ["annabelle"], 20),
            ("Annabelle Creation", ["annabelle"], 20),
            ("Annabelle doll conjuring", ["annabelle"], 25),
        ],
        "commons_categories": ["Annabelle (doll)", "Annabelle (film)", "The Conjuring", "Warrens' Occult Museum"],
        "commons_search": [("Annabelle Comes Home", 12), ("Annabelle Creation", 12), ("REAL ANNABELLE", 10)],
        "flickr_tags": [
            ("annabelle,conjuring", ["annabelle"], 20),
            ("annabelle,comes,home", ["annabelle"], 20),
            ("annabelle,creation", ["annabelle"], 20),
            ("annabelle,neca", ["annabelle"], 15),
            ("annabelle,mezco", ["annabelle"], 15),
            ("annabelle,funko", ["annabelle"], 15),
        ],
        "exclude_tokens": ["annabelle wallis", "annabelle gish", "annabelle s", "flower", "hydrangea", "rose", "actress", "model", "scrubs", "20251023_", "burke", "whitford", "attanasio", "azade", "click link"],
    },

    # --- Group 2: >= 64 unique match images (6 IPs, non-media_anime_game -> NO characters.jsonl!) ---
    {
        "doc_id": "junjiito", "name_zh": "伊藤润二", "name_en": "Junji Ito", "target": 64, "buffer": 32,
        "anilist_ids": [99940, 150653, 111314, 10417],
        "jikan": [("anime", 36124), ("manga", 436)],
        "tvmaze_queries": [("Junji Ito Collection", 1, 12), ("Junji Ito Maniac", 1, 12), ("Uzumaki", 1, 8)],
        "itunes_media": [("Junji Ito", ("ebook", "tvSeason", "movie"), 18)],
        "google_books": [('"Junji Ito"', ["junji ito"], 20)],
        "commons_categories": ["Junji Ito"],
    },
    {
        "doc_id": "oster", "name_zh": "奥斯特（Oster）小家电", "name_en": "Oster", "target": 64, "buffer": 62,
        "vtex_stores": [
            ("https://www.oster.com.mx", "Oster Mexico", 60),
            ("https://www.oster.com.co", "Oster Colombia", 30),
        ],
        "commons_categories": ["Osterizer", "Oster"],
        "exclude_tokens": ["ostern", "easter", "hans", "peter", "john", "person", "portrait", "church", "berlin", "munich"],
    },
    {
        "doc_id": "wwe_wrestle", "name_zh": "WWE 世界摔角娱乐", "name_en": "WWE", "target": 64, "buffer": 80,
        "steam_appids": [2315690, 1942660, 1255630, 1142100],
        "tvmaze_queries": [("WWE Raw", 1, 20), ("WWE SmackDown", 1, 20), ("WWE NXT", 1, 15), ("WrestleMania", 1, 10)],
        "commons_categories": ["WWE", "WrestleMania", "WWE Championship", "WWE Raw", "WWE SmackDown"],
        "itunes_media": [("WWE", ("movie", "tvSeason", "ebook", "software"), 20)],
    },
    {
        "doc_id": "taylorswift", "name_zh": "泰勒·斯威夫特 Taylor Swift", "name_en": "Taylor Swift", "target": 64, "buffer": 80,
        "commons_categories": [
            "Taylor Swift", "Taylor Swift in concert", "The Eras Tour",
            "Reputation Stadium Tour", "1989 World Tour", "Red Tour",
        ],
        "itunes_media": [("Taylor Swift", ("album", "musicVideo", "movie", "ebook"), 35)],
    },
    {
        "doc_id": "abba", "name_zh": "ABBA 乐队", "name_en": "ABBA", "target": 64, "buffer": 80,
        "itunes_artist_filter": "abba",
        "commons_categories": [
            "ABBA", "ABBA The Museum", "ABBA Voyage", "ABBA concerts", "ABBA discography",
            "Agnetha Fältskog", "Björn Ulvaeus", "Benny Andersson", "Anni-Frid Lyngstad",
        ],
        "itunes_media": [("ABBA", ("album", "musicVideo", "movie", "ebook"), 35)],
        "exclude_tokens": ["eban", "nigeria", "abia", "aba ", "abbaye", "abbey"],
    },
    {
        "doc_id": "ucl_wenzi", "name_zh": "加州大学系统", "name_en": "University of California", "target": 64, "buffer": 80,
        "allow_logos": True,
        "commons_categories": [
            "Seals of the University of California",
            "University of California logos",
            "UCLA logos",
            "UCLA Bruins",
            "California Golden Bears",
            "Sather Tower",
            "Sather Gate",
            "Royce Hall",
            "Powell Library",
            "Bruin Bear",
        ],
        "commons_search": [
            ("University of California seal", 12),
            ("UCLA logo", 12),
            ("UC Berkeley seal", 12),
            ("UC San Diego logo", 10),
            ("UC Davis logo", 10),
            ("UC Irvine logo", 10),
            ("UC Santa Barbara", 10),
            ("UC Santa Cruz", 10),
        ],
        "exclude_tokens": [
            "uefa", "champions league", "university college london", "london", "football club", "soccer", "premier league",
            "shooting", "protest", "strike", "march", "divest", "palestine", "genocide", "beaver", "dna", "actress",
            "bancroft", "fryer", "1905", "kalifornien", "self-portrait", "bicycles", "rally", "sanders", "construction", "kumeyaay",
        ],
    },

    # --- Group 3: 10 Major Sports & Football Leagues -> >= 100 unique match images ---
    {
        "doc_id": "league_nfl", "name_zh": "美国国家橄榄球联盟（NFL）", "name_en": "NFL", "target": 100, "buffer": 48,
        "commons_categories": ["National Football League", "Super Bowl", "NFL jerseys"],
        "commons_team_categories": [
            ("league_nfl__kansas_city_chiefs", "Kansas City Chiefs", 3),
            ("league_nfl__dallas_cowboys", "Dallas Cowboys", 3),
            ("league_nfl__san_francisco_49ers", "San Francisco 49ers", 3),
            ("league_nfl__philadelphia_eagles", "Philadelphia Eagles", 3),
            ("league_nfl__new_england_patriots", "New England Patriots", 3),
            ("league_nfl__green_bay_packers", "Green Bay Packers", 3),
            ("league_nfl__pittsburgh_steelers", "Pittsburgh Steelers", 3),
            ("league_nfl__buffalo_bills", "Buffalo Bills", 3),
            ("league_nfl__baltimore_ravens", "Baltimore Ravens", 3),
            ("league_nfl__chicago_bears", "Chicago Bears", 3),
            ("league_nfl__detroit_lions", "Detroit Lions", 3),
            ("league_nfl__las_vegas_raiders", "Las Vegas Raiders", 3),
            ("league_nfl__los_angeles_rams", "Los Angeles Rams", 3),
            ("league_nfl__miami_dolphins", "Miami Dolphins", 3),
            ("league_nfl__minnesota_vikings", "Minnesota Vikings", 3),
            ("league_nfl__new_york_giants", "New York Giants", 3),
            ("league_nfl__seattle_seahawks", "Seattle Seahawks", 3),
            ("league_nfl__cincinnati_bengals", "Cincinnati Bengals", 3),
        ],
    },
    {
        "doc_id": "league_mlb", "name_zh": "美国职业棒球大联盟（MLB）", "name_en": "MLB", "target": 100, "buffer": 52,
        "commons_categories": ["Major League Baseball", "World Series"],
        "commons_team_categories": [
            ("league_mlb__new_york_yankees", "New York Yankees", 3),
            ("league_mlb__los_angeles_dodgers", "Los Angeles Dodgers", 3),
            ("league_mlb__boston_red_sox", "Boston Red Sox", 3),
            ("league_mlb__chicago_cubs", "Chicago Cubs", 3),
            ("league_mlb__san_francisco_giants", "San Francisco Giants", 3),
            ("league_mlb__st_louis_cardinals", "St. Louis Cardinals", 3),
            ("league_mlb__atlanta_braves", "Atlanta Braves", 3),
            ("league_mlb__houston_astros", "Houston Astros", 3),
            ("league_mlb__philadelphia_phillies", "Philadelphia Phillies", 3),
            ("league_mlb__new_york_mets", "New York Mets", 3),
            ("league_mlb__texas_rangers", "Texas Rangers", 3),
            ("league_mlb__san_diego_padres", "San Diego Padres", 3),
            ("league_mlb__toronto_blue_jays", "Toronto Blue Jays", 3),
            ("league_mlb__seattle_mariners", "Seattle Mariners", 3),
            ("league_mlb__baltimore_orioles", "Baltimore Orioles", 3),
            ("league_mlb__detroit_tigers", "Detroit Tigers", 3),
            ("league_mlb__cleveland_guardians", "Cleveland Guardians", 3),
            ("league_mlb__los_angeles_angels", "Los Angeles Angels", 3),
        ],
    },
    {
        "doc_id": "nba", "name_zh": "NBA 美职篮", "name_en": "NBA", "target": 100, "buffer": 52,
        "commons_categories": ["National Basketball Association", "NBA Finals"],
        "commons_team_categories": [
            ("nba__los_angeles_lakers", "Los Angeles Lakers", 3),
            ("nba__boston_celtics", "Boston Celtics", 3),
            ("nba__golden_state_warriors", "Golden State Warriors", 3),
            ("nba__chicago_bulls", "Chicago Bulls", 3),
            ("nba__miami_heat", "Miami Heat", 3),
            ("nba__new_york_knicks", "New York Knicks", 3),
            ("nba__san_antonio_spurs", "San Antonio Spurs", 3),
            ("nba__denver_nuggets", "Denver Nuggets", 3),
            ("nba__milwaukee_bucks", "Milwaukee Bucks", 3),
            ("nba__dallas_mavericks", "Dallas Mavericks", 3),
            ("nba__philadelphia_76ers", "Philadelphia 76ers", 3),
            ("nba__phoenix_suns", "Phoenix Suns", 3),
            ("nba__oklahoma_city_thunder", "Oklahoma City Thunder", 3),
            ("nba__toronto_raptors", "Toronto Raptors", 3),
            ("nba__cleveland_cavaliers", "Cleveland Cavaliers", 3),
            ("nba__houston_rockets", "Houston Rockets", 3),
            ("nba__brooklyn_nets", "Brooklyn Nets", 3),
            ("nba__minnesota_timberwolves", "Minnesota Timberwolves", 3),
        ],
    },
    {
        "doc_id": "premier_league", "name_zh": "英格兰足球超级联赛（英超）", "name_en": "Premier League", "target": 100, "buffer": 72,
        "commons_categories": ["Premier League", "FA Premier League", "Premier League players"],
        "commons_team_categories": [
            ("premier_league__arsenal_fc", "Arsenal F.C.", 10),
            ("premier_league__chelsea_fc", "Chelsea F.C.", 10),
            ("premier_league__liverpool_fc", "Liverpool F.C.", 10),
            ("premier_league__manchester_city", "Manchester City F.C.", 10),
            ("premier_league__manchester_united", "Manchester United F.C.", 10),
            ("premier_league__tottenham_hotspur", "Tottenham Hotspur F.C.", 10),
            ("premier_league__newcastle_united", "Newcastle United F.C.", 8),
            ("premier_league__aston_villa", "Aston Villa F.C.", 8),
            ("premier_league__everton_fc", "Everton F.C.", 8),
            ("premier_league__leeds_united", "Leeds United F.C.", 8),
            ("premier_league__nottingham_forest", "Nottingham Forest F.C.", 8),
            ("premier_league__brighton_hove_albion", "Brighton & Hove Albion F.C.", 8),
            ("premier_league__fulham_fc", "Fulham F.C.", 8),
            ("premier_league__brentford_fc", "Brentford F.C.", 8),
            ("premier_league__crystal_palace", "Crystal Palace F.C.", 8),
        ],
    },
    {
        "doc_id": "league_la_liga", "name_zh": "西班牙足球甲级联赛（西甲）", "name_en": "La Liga", "target": 100, "buffer": 74,
        "commons_categories": ["La Liga", "Primera División de España"],
        "commons_team_categories": [
            ("league_la_liga__real_madrid", "Real Madrid CF", 6),
            ("league_la_liga__fc_barcelona", "FC Barcelona", 6),
            ("league_la_liga__atl_tico_de_madrid", "Atlético de Madrid", 6),
            ("league_la_liga__sevilla_fc", "Sevilla FC", 5),
            ("league_la_liga__valencia_cf", "Valencia CF", 5),
            ("league_la_liga__athletic_bilbao", "Athletic Bilbao", 5),
            ("league_la_liga__real_sociedad", "Real Sociedad", 5),
            ("league_la_liga__villarreal_cf", "Villarreal CF", 5),
            ("league_la_liga__real_betis_balompi", "Real Betis", 5),
            ("league_la_liga__rcd_espanyol_barcelona", "RCD Espanyol", 5),
            ("league_la_liga__celta_de_vigo", "RC Celta de Vigo", 5),
            ("league_la_liga__ca_osasuna", "CA Osasuna", 4),
            ("league_la_liga__getafe_cf", "Getafe CF", 4),
            ("league_la_liga__rayo_vallecano", "Rayo Vallecano", 4),
        ],
    },
    {
        "doc_id": "league_ligue_1", "name_zh": "法国足球甲级联赛（法甲）", "name_en": "Ligue 1", "target": 100, "buffer": 80,
        "commons_categories": ["Ligue 1", "Ligue 1 players", "Coupe de France", "Parc des Princes", "Stade Vélodrome", "Groupama Stadium", "Stade Pierre-Mauroy"],
        "commons_search": [("Paris Saint-Germain", 15), ("Olympique de Marseille", 15), ("Olympique Lyonnais", 15)],
        "commons_team_categories": [
            ("league_ligue_1__paris_saint_germain", "Paris Saint-Germain F.C.", 14),
            ("league_ligue_1__olympique_marseille", "Olympique de Marseille", 14),
            ("league_ligue_1__olympique_lyon", "Olympique Lyonnais", 14),
            ("league_ligue_1__as_monaco", "AS Monaco FC", 14),
            ("league_ligue_1__losc_lille", "LOSC Lille", 12),
            ("league_ligue_1__ogc_nice", "OGC Nice", 12),
            ("league_ligue_1__rc_lens", "RC Lens", 12),
            ("league_ligue_1__stade_rennais_fc", "Stade Rennais F.C.", 12),
            ("league_ligue_1__rc_strasbourg_alsace", "RC Strasbourg Alsace", 12),
            ("league_ligue_1__fc_toulouse", "Toulouse FC", 12),
            ("league_ligue_1__aj_auxerre", "AJ Auxerre", 12),
            ("league_ligue_1__le_havre_ac", "Le Havre AC", 10),
            ("league_ligue_1__angers_sco", "Angers SCO", 10),
            ("league_ligue_1__stade_brestois_29", "Stade Brestois 29", 10),
        ],
    },
    {
        "doc_id": "league_serie_a", "name_zh": "意大利足球甲级联赛（意甲）", "name_en": "Serie A", "target": 100, "buffer": 82,
        "commons_categories": ["Serie A", "Coppa Italia"],
        "commons_search": [("AC Milan", 12), ("Inter Milan", 12), ("Juventus", 12)],
        "commons_team_categories": [
            ("league_serie_a__ac_milan", "AC Milan", 12),
            ("league_serie_a__inter_milan", "Inter Milan", 12),
            ("league_serie_a__juventus_fc", "Juventus FC", 12),
            ("league_serie_a__as_roma", "AS Roma", 12),
            ("league_serie_a__ssc_napoli", "SSC Napoli", 12),
            ("league_serie_a__ss_lazio", "S.S. Lazio", 12),
            ("league_serie_a__acf_fiorentina", "ACF Fiorentina", 12),
            ("league_serie_a__atalanta_bc", "Atalanta BC", 12),
            ("league_serie_a__bologna_fc_1909", "Bologna FC 1909", 10),
            ("league_serie_a__torino_fc", "Torino FC", 10),
            ("league_serie_a__genoa_cfc", "Genoa CFC", 10),
            ("league_serie_a__udinese_calcio", "Udinese Calcio", 10),
            ("league_serie_a__cagliari_calcio", "Cagliari Calcio", 10),
            ("league_serie_a__parma_calcio_1913", "Parma Calcio 1913", 10),
            ("league_serie_a__us_lecce", "US Lecce", 10),
        ],
    },
    {
        "doc_id": "league_bundesliga", "name_zh": "德国足球甲级联赛（德甲）", "name_en": "Bundesliga", "target": 100, "buffer": 88,
        "commons_categories": ["Fußball-Bundesliga", "Bundesliga", "DFB-Pokal"],
        "commons_search": [("FC Bayern Munich", 12), ("Borussia Dortmund", 12)],
        "commons_team_categories": [
            ("league_bundesliga__bayern_munich", "FC Bayern Munich", 12),
            ("league_bundesliga__borussia_dortmund", "Borussia Dortmund", 12),
            ("league_bundesliga__bayer_04_leverkusen", "Bayer 04 Leverkusen", 12),
            ("league_bundesliga__rb_leipzig", "RB Leipzig", 12),
            ("league_bundesliga__eintracht_frankfurt", "Eintracht Frankfurt", 12),
            ("league_bundesliga__borussia_m_nchengladbach", "Borussia Mönchengladbach", 12),
            ("league_bundesliga__vfb_stuttgart", "VfB Stuttgart", 12),
            ("league_bundesliga__sc_freiburg", "SC Freiburg", 12),
            ("league_bundesliga__sv_werder_bremen", "SV Werder Bremen", 10),
            ("league_bundesliga__fc_schalke_04", "FC Schalke 04", 10),
            ("league_bundesliga__hamburger_sv", "Hamburger SV", 10),
            ("league_bundesliga__1fc_k_ln", "1. FC Köln", 10),
            ("league_bundesliga__1fc_union_berlin", "1. FC Union Berlin", 10),
            ("league_bundesliga__1fsv_mainz_05", "1. FSV Mainz 05", 10),
            ("league_bundesliga__fc_augsburg", "FC Augsburg", 10),
        ],
    },
    {
        "doc_id": "uefa_champions_league", "name_zh": "欧洲冠军联赛（欧冠）", "name_en": "UEFA Champions League", "target": 100, "buffer": 96,
        "commons_categories": ["UEFA Champions League", "UEFA Champions League trophy", "UEFA Champions League finals"],
        "commons_team_categories": [
            ("uefa_champions_league__afc_ajax", "AFC Ajax", 10),
            ("uefa_champions_league__sl_benfica", "S.L. Benfica", 10),
            ("uefa_champions_league__fc_porto", "FC Porto", 10),
            ("uefa_champions_league__sporting_cp", "Sporting CP", 10),
            ("uefa_champions_league__celtic_fc", "Celtic F.C.", 10),
            ("uefa_champions_league__rangers_fc", "Rangers F.C.", 10),
            ("uefa_champions_league__psv_eindhoven", "PSV Eindhoven", 10),
            ("uefa_champions_league__feyenoord", "Feyenoord", 10),
            ("uefa_champions_league__galatasaray_sk", "Galatasaray S.K.", 10),
            ("uefa_champions_league__fenerbah_e_sk", "Fenerbahçe S.K.", 10),
            ("uefa_champions_league__club_brugge_kv", "Club Brugge KV", 10),
            ("uefa_champions_league__rsc_anderlecht", "R.S.C. Anderlecht", 10),
            ("uefa_champions_league__fc_red_bull_salzburg", "FC Red Bull Salzburg", 10),
            ("uefa_champions_league__fc_shakhtar_donetsk", "FC Shakhtar Donetsk", 10),
            ("uefa_champions_league__olympiacos_fc", "Olympiacos F.C.", 10),
            ("uefa_champions_league__fc_basel", "FC Basel", 10),
            ("uefa_champions_league__gnk_dinamo_zagreb", "GNK Dinamo Zagreb", 10),
        ],
    },
    {
        "doc_id": "fifa_world_cup", "name_zh": "国际足联世界杯（FIFA World Cup）", "name_en": "FIFA World Cup", "target": 100, "buffer": 98,
        "commons_categories": [
            "FIFA World Cup", "FIFA World Cup Trophy",
            "2022 FIFA World Cup", "2018 FIFA World Cup", "2014 FIFA World Cup", "2010 FIFA World Cup",
        ],
        "commons_search": [("FIFA World Cup", 20)],
        "commons_team_categories": [
            ("fifa_world_cup__argentine_football_association", "Argentina national football team", 10),
            ("fifa_world_cup__french_football_federation", "France national football team", 10),
            ("fifa_world_cup__german_football_association", "Germany national football team", 10),
            ("fifa_world_cup__italian_football_federation", "Italy national football team", 10),
            ("fifa_world_cup__the_football_association_england", "England national football team", 10),
            ("fifa_world_cup__portuguese_football_federation", "Portugal national football team", 10),
            ("fifa_world_cup__royal_dutch_football_association", "Netherlands national football team", 10),
            ("fifa_world_cup__japan_football_association", "Japan national football team", 10),
            ("fifa_world_cup__korea_football_association", "South Korea national football team", 10),
            ("fifa_world_cup__croatian_football_federation", "Croatia national football team", 10),
            ("fifa_world_cup__colombian_football_federation", "Colombia national football team", 10),
            ("fifa_world_cup__mexican_football_federation", "Mexico national football team", 10),
            ("fifa_world_cup__united_states_soccer_federation", "United States men's national soccer team", 10),
            ("fifa_world_cup__uruguayan_football_association", "Uruguay national football team", 10),
            ("fifa_world_cup__swiss_football_association", "Switzerland national football team", 10),
            ("fifa_world_cup__royal_moroccan_football_federation", "Morocco national football team", 10),
        ],
    },
]


# ---------------------------------------------------------------------------
# Snapshot & Baseline Loaders
# ---------------------------------------------------------------------------
def _get_active_snapshot_dir() -> Path:
    cur = RUNTIME_DIR / "current.json"
    if cur.is_file():
        info = json.loads(cur.read_text(encoding="utf-8"))
        snap = RUNTIME_DIR / info["id"]
        if snap.is_dir():
            return snap
    raise FileNotFoundError(f"Cannot locate active snapshot in {RUNTIME_DIR}")


def _load_snapshot_state() -> tuple[dict[str, dict[str, Any]], set[str], set[str], dict[str, int], dict[str, dict[str, str]]]:
    snap = _get_active_snapshot_dir()
    docs: dict[str, dict[str, Any]] = {}
    with (snap / "docs.jsonl").open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                docs[d["doc_id"]] = d

    seen_shas: set[str] = set()
    existing_asset_ids: set[str] = set()
    uniq_match_by_root: dict[str, set[str]] = {}
    with (snap / "assets.jsonl").open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            a = json.loads(line)
            sha = a.get("sha256") or ""
            aid = a.get("asset_id") or ""
            if sha:
                seen_shas.add(sha)
            if aid:
                existing_asset_ids.add(aid)
                existing_asset_ids.add(aid[:26])  # guard ast_scope_<16>
            did = a.get("mounted_doc_id") or ""
            if did in docs and a.get("verify_status") == "match":
                root = docs[did].get("parent_doc_id") or did
                uniq_match_by_root.setdefault(root, set()).add(sha)

    by_parent: dict[str, dict[str, str]] = {}
    for did, d in docs.items():
        if d.get("doc_level") == "submodule":
            parent = d.get("parent_doc_id") or ""
            if parent:
                pmap = by_parent.setdefault(parent, {})
                for nm in [d.get("name_en") or "", d.get("name_zh") or "", *(d.get("aliases") or [])]:
                    k = _norm_key(nm)
                    if k:
                        pmap.setdefault(k, did)

    counts = {k: len(v) for k, v in uniq_match_by_root.items()}
    return docs, seen_shas, existing_asset_ids, counts, by_parent


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return s[:40] or "char"


def _norm_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def audit_targets() -> dict[str, Any]:
    docs, _, _, counts, _ = _load_snapshot_state()
    rows = []
    total_need = 0
    for t in TARGETS:
        pid = t["doc_id"]
        d = docs.get(pid)
        cur = counts.get(pid, 0)
        need = max(0, t["target"] - cur)
        total_need += need
        rows.append({
            "doc_id": pid,
            "exists": bool(d),
            "category_type": d.get("category_type") if d else None,
            "current_match": cur,
            "target": t["target"],
            "need": need,
        })
    return {"targets": len(TARGETS), "total_need": total_need, "rows": rows}


# ---------------------------------------------------------------------------
# HTTP & Image Validation Helpers
# ---------------------------------------------------------------------------
def _http_get_bytes(url: str, timeout: int = 10, data: bytes | None = None, headers: dict[str, str] | None = None) -> bytes:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs)
    with urllib.request.urlopen(req, timeout=min(timeout, 12)) as resp:
        return resp.read()


def _http_get_json(url: str, timeout: int = 10, data: bytes | None = None, headers: dict[str, str] | None = None) -> Any:
    return json.loads(_http_get_bytes(url, timeout=timeout, data=data, headers=headers).decode("utf-8", errors="replace"))


def _dhash(im: Image.Image) -> int:
    g = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(g.get_flattened_data() if hasattr(g, "get_flattened_data") else g.getdata())
    bits = 0
    for r in range(8):
        row = px[r * 9 : (r + 1) * 9]
        for c in range(8):
            if row[c] > row[c + 1]:
                bits |= 1 << (r * 8 + c)
    return bits


def _hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def _fetch_raw_and_validate(image_url: str, min_dim: int = 180) -> tuple[bytes, str, str, int, int, int] | None:
    try:
        raw = _http_get_bytes(image_url, timeout=10)
    except Exception:
        return None
    if len(raw) < 4096 or len(raw) > 1_500_000:
        return None
    try:
        im = Image.open(io.BytesIO(raw))
        im.verify()
        im = Image.open(io.BytesIO(raw))
        if getattr(im, "n_frames", 1) > 1:
            return None
        im.load()
        w, h = im.size
    except Exception:
        return None
    if w < min_dim or h < min_dim:
        return None
    ratio = w / max(1, h)
    if ratio < 0.22 or ratio > 4.5:
        return None
    ext_map = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
    ext = ext_map.get(im.format or "")
    if not ext:
        return None
    try:
        stat = ImageStat.Stat(im.convert("L").resize((64, 64)))
        if stat.stddev[0] < 6.0:
            return None
        dh = _dhash(im)
    except Exception:
        return None
    digest = hashlib.sha256(raw).hexdigest()
    return raw, digest, ext, int(w), int(h), dh


def _bind_char_id(ip_doc_id: str, cname: str, by_parent: dict[str, dict[str, str]], can_create_sub: bool) -> tuple[str, bool]:
    pmap = by_parent.get(ip_doc_id) or {}
    k = _norm_key(cname)
    if k and k in pmap:
        return pmap[k], True
    if not can_create_sub:
        return ip_doc_id, True
    return f"{ip_doc_id}__{_slugify(cname)}", False


# ---------------------------------------------------------------------------
# Fetchers
# ---------------------------------------------------------------------------
def _fetch_anilist_deep(ip_doc_id: str, title_zh: str, title_en: str, anilist_id: int, by_parent: dict[str, dict[str, str]], can_create_sub: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []
    query = """
    query ($id: Int, $page: Int) {
      Media(id: $id) {
        siteUrl
        coverImage { extraLarge large }
        bannerImage
        characters(page: $page, perPage: 25, sort: [ROLE, FAVOURITES_DESC]) {
          pageInfo { hasNextPage }
          edges {
            node {
              id
              name { full native }
              image { large }
              siteUrl
            }
          }
        }
      }
    }
    """
    for page in (1, 2):
        try:
            payload = json.dumps({"query": query, "variables": {"id": anilist_id, "page": page}}).encode("utf-8")
            res = _http_get_json(
                "https://graphql.anilist.co", timeout=18, data=payload,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
            )
            media = (res.get("data") or {}).get("Media") or {}
        except Exception:
            break
        if not media:
            break
        murl = media.get("siteUrl") or f"https://anilist.co/anime/{anilist_id}"
        if page == 1:
            cov = (media.get("coverImage") or {}).get("extraLarge") or (media.get("coverImage") or {}).get("large") or ""
            if cov.startswith("https://"):
                cands.append({
                    "doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方主视觉",
                    "label": f"{title_zh} · AniList Cover", "image_url": cov,
                    "source_url": murl, "source_name": "AniList",
                })
            ban = media.get("bannerImage") or ""
            if ban.startswith("https://"):
                cands.append({
                    "doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方横幅",
                    "label": f"{title_zh} · AniList Banner", "image_url": ban,
                    "source_url": murl, "source_name": "AniList",
                })
        ch_conn = media.get("characters") or {}
        for edge in ch_conn.get("edges") or []:
            node = edge.get("node") or {}
            cname = ((node.get("name") or {}).get("full") or "").strip()
            cimg = ((node.get("image") or {}).get("large") or "").strip()
            if not cname or not cimg.startswith("https://") or "default.jpg" in cimg:
                continue
            sub_id, is_existing = _bind_char_id(ip_doc_id, cname, by_parent, can_create_sub)
            if not is_existing and can_create_sub:
                native = ((node.get("name") or {}).get("native") or "").strip()
                aliases = [x for x in (cname, native) if x]
                chars.append({
                    "ip_doc_id": ip_doc_id, "doc_id": sub_id, "submodule_type": "character",
                    "name_zh": cname, "name_en": cname, "aliases": aliases,
                    "summary_text": f"《{title_zh}》（{title_en}）登场角色。",
                    "work": title_en, "source_url": node.get("siteUrl") or murl,
                    "source_identity": f"anilist-character:{node.get('id')}",
                })
            cands.append({
                "doc_id": sub_id, "kind": "character_portrait", "kind_label": "角色官方立绘",
                "label": f"{title_zh} · {cname}", "image_url": cimg,
                "source_url": node.get("siteUrl") or murl, "source_name": "AniList",
            })
        if not (ch_conn.get("pageInfo") or {}).get("hasNextPage"):
            break
        time.sleep(0.5)
    return cands, chars


def _fetch_jikan(ip_doc_id: str, title_zh: str, title_en: str, kind: str, mal_id: int, by_parent: dict[str, dict[str, str]], can_create_sub: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []
    try:
        pics = _http_get_json(f"https://api.jikan.moe/v4/{kind}/{mal_id}/pictures", timeout=15)
        for p in (pics.get("data") or [])[:12]:
            u = ((p.get("jpg") or {}).get("large_image_url")) or ((p.get("jpg") or {}).get("image_url")) or ""
            if u.startswith("https://"):
                cands.append({
                    "doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方视觉图",
                    "label": f"{title_zh} · MAL Picture", "image_url": u,
                    "source_url": f"https://myanimelist.net/{kind}/{mal_id}", "source_name": "MyAnimeList",
                })
    except Exception:
        pass
    time.sleep(0.45)
    try:
        ch_data = _http_get_json(f"https://api.jikan.moe/v4/{kind}/{mal_id}/characters", timeout=15)
        for row in (ch_data.get("data") or [])[:25]:
            ch = row.get("character") or {}
            cname = (ch.get("name") or "").strip()
            u = (((ch.get("images") or {}).get("jpg") or {}).get("image_url")) or ""
            if not cname or not u.startswith("https://") or "questionmark" in u:
                continue
            if "," in cname:
                parts = [x.strip() for x in cname.split(",", 1)]
                cname_clean = f"{parts[1]} {parts[0]}".strip()
            else:
                cname_clean = cname
            sub_id, is_existing = _bind_char_id(ip_doc_id, cname_clean, by_parent, can_create_sub)
            if not is_existing and can_create_sub:
                chars.append({
                    "ip_doc_id": ip_doc_id, "doc_id": sub_id, "submodule_type": "character",
                    "name_zh": cname_clean, "name_en": cname_clean, "aliases": [cname_clean],
                    "summary_text": f"《{title_zh}》（{title_en}）登场角色。",
                    "work": title_en, "source_url": ch.get("url") or f"https://myanimelist.net/{kind}/{mal_id}",
                    "source_identity": f"mal-character:{ch.get('mal_id')}",
                })
            cands.append({
                "doc_id": sub_id, "kind": "character_portrait", "kind_label": "角色官方立绘",
                "label": f"{title_zh} · {cname_clean}", "image_url": u,
                "source_url": ch.get("url") or f"https://myanimelist.net/{kind}/{mal_id}", "source_name": "MyAnimeList",
            })
    except Exception:
        pass
    time.sleep(0.45)
    return cands, chars


def _fetch_tvmaze_episodes(ip_doc_id: str, title_zh: str, title_en: str, query: str, max_shows: int, per_show_episodes: int, by_parent: dict[str, dict[str, str]], can_create_sub: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    try:
        shows = _http_get_json(f"https://api.tvmaze.com/search/shows?q={urllib.parse.quote_plus(query)}", timeout=16)
    except Exception:
        return [], []
    if not shows:
        return [], []
    q_tokens = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 3]
    matched_shows: list[dict[str, Any]] = []
    for row in shows[:6]:
        s = row.get("show") or {}
        sname = (s.get("name") or "").lower()
        if not q_tokens or all(t in sname for t in q_tokens[:2]):
            matched_shows.append(s)
            if len(matched_shows) >= max_shows:
                break
    if not matched_shows and shows:
        matched_shows = [shows[0].get("show") or {}]

    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []
    seen_c: set[str] = set()
    for show in matched_shows:
        sid = show.get("id")
        surl = show.get("url") or "https://www.tvmaze.com/"
        if not sid:
            continue
        try:
            imgs = _http_get_json(f"https://api.tvmaze.com/shows/{sid}/images", timeout=15)
            for im in imgs[:8]:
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
            for row in cast[:15]:
                ch = row.get("character") or {}
                cname = (ch.get("name") or "").strip()
                cimg = ((ch.get("image") or {}).get("medium")) or ((ch.get("image") or {}).get("original")) or ""
                if not cname or not cimg.startswith("https://") or cname in seen_c:
                    continue
                seen_c.add(cname)
                sub_id, is_existing = _bind_char_id(ip_doc_id, cname, by_parent, can_create_sub)
                if not is_existing and can_create_sub:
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
        try:
            eps = _http_get_json(f"https://api.tvmaze.com/shows/{sid}/episodes", timeout=18)
            ep_imgs = [ep for ep in eps if ((ep.get("image") or {}).get("original") or (ep.get("image") or {}).get("medium"))]
            if ep_imgs:
                step = max(1, len(ep_imgs) // max(1, per_show_episodes))
                for ep in ep_imgs[::step][:per_show_episodes]:
                    im = ep.get("image") or {}
                    u = im.get("original") or im.get("medium") or ""
                    if u.startswith("https://"):
                        cands.append({
                            "doc_id": ip_doc_id, "kind": "episode_still", "kind_label": "剧集官方剧照",
                            "label": f"{title_zh} · {(ep.get('name') or 'Episode')[:36]}", "image_url": u,
                            "source_url": ep.get("url") or surl, "source_name": "TVmaze Ep",
                        })
        except Exception:
            pass
        time.sleep(0.2)
    return cands, chars


def _fetch_itunes_media(ip_doc_id: str, title_zh: str, term: str, entities: tuple[str, ...], limit: int, artist_filter: str = "") -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    req_tok = [t for t in re.findall(r"[a-z0-9]+", term.lower()) if len(t) >= 3]
    for ent in entities:
        try:
            data = _http_get_json(
                f"https://itunes.apple.com/search?term={urllib.parse.quote_plus(term)}&entity={ent}&limit=25",
                timeout=16,
            )
        except Exception:
            continue
        for r in data.get("results") or []:
            tname = (r.get("trackName") or r.get("collectionName") or r.get("artistName") or "").lower()
            aname = (r.get("artistName") or "").lower()
            if artist_filter and ent in ("album", "musicVideo") and artist_filter.lower() not in aname:
                continue
            if req_tok and not all(t in tname for t in req_tok[:2]):
                continue
            urls: list[str] = []
            art = r.get("artworkUrl512") or r.get("artworkUrl100") or ""
            if art:
                art = re.sub(r"/\d+x\d+bb\.", "/600x600bb.", art)
                urls.append(art)
            if ent == "software":
                urls.extend(list(r.get("screenshotUrls") or [])[:5])
            for u in urls:
                if u and u.startswith("https://") and u not in seen_u:
                    seen_u.add(u)
                    out.append({
                        "doc_id": ip_doc_id, "kind": "official_media_cover", "kind_label": "Apple 官方封面/截图",
                        "label": f"{title_zh} · {(r.get('trackName') or r.get('collectionName') or term)[:38]}",
                        "image_url": u,
                        "source_url": r.get("trackViewUrl") or r.get("collectionViewUrl") or "https://www.apple.com/",
                        "source_name": f"iTunes ({ent})",
                    })
                    if len(out) >= limit:
                        return out
        time.sleep(0.15)
    return out[:limit]


def _fetch_steam(ip_doc_id: str, title_zh: str, appids: list[int], limit: int = 25) -> list[dict[str, Any]]:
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
                "doc_id": ip_doc_id, "kind": "game_key_visual", "kind_label": "Steam 官方封面",
                "label": f"{title_zh} · {info.get('name', 'Steam')[:32]}", "image_url": hdr,
                "source_url": store_url, "source_name": "Steam",
            })
        for sc in (info.get("screenshots") or [])[:12]:
            u = sc.get("path_full") or sc.get("path_thumbnail") or ""
            if u.startswith("https://"):
                cands.append({
                    "doc_id": ip_doc_id, "kind": "game_screenshot", "kind_label": "Steam 官方截图",
                    "label": f"{title_zh} · {info.get('name', 'Steam')[:30]}", "image_url": u,
                    "source_url": store_url, "source_name": "Steam",
                })
        time.sleep(0.2)
    return cands[:limit]


def _fetch_commons_category(ip_doc_id: str, title_zh: str, category: str, exclude_tokens: list[str], limit: int = 18, target_doc_id: str | None = None, allow_logos: bool = False) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    cat_title = category if category.startswith("Category:") else f"Category:{category}"
    url = (
        "https://commons.wikimedia.org/w/api.php?action=query&generator=categorymembers"
        f"&gcmtitle={urllib.parse.quote(cat_title)}&gcmtype=file&gcmlimit=40"
        "&prop=imageinfo&iiprop=url|mime&iiurlwidth=960&format=json"
    )
    try:
        data = _http_get_json(url, timeout=18)
    except Exception:
        return []
    bad_toks = tuple(t for t in COMMONS_BAD_TOKENS if not (allow_logos and t in ("logo", "wordmark")))
    pages = (data.get("query") or {}).get("pages") or {}
    for p in pages.values():
        title = p.get("title") or ""
        tlow = title.lower()
        if any(bt in tlow for bt in bad_toks) or any(et in tlow for et in exclude_tokens):
            continue
        ii = (p.get("imageinfo") or [{}])[0]
        u = ii.get("thumburl") or ii.get("url") or ""
        if not u.startswith("https://") or u.lower().endswith(".svg"):
            continue
        out.append({
            "doc_id": target_doc_id or ip_doc_id, "kind": "commons_reference", "kind_label": "Commons 参考",
            "label": f"{title_zh} · {title.replace('File:', '')[:36]}", "image_url": u,
            "source_url": f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}",
            "source_name": "Wikimedia Commons",
        })
        if len(out) >= limit:
            break
    return out


def _fetch_commons_search(ip_doc_id: str, title_zh: str, query: str, exclude_tokens: list[str], limit: int = 15, allow_logos: bool = False) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    url = (
        "https://commons.wikimedia.org/w/api.php?action=query&generator=search"
        f"&gsrsearch={urllib.parse.quote_plus(query)}&gsrnamespace=6&gsrlimit=30"
        "&prop=imageinfo&iiprop=url|mime&iiurlwidth=960&format=json"
    )
    try:
        data = _http_get_json(url, timeout=18)
    except Exception:
        return []
    bad_toks = tuple(t for t in COMMONS_BAD_TOKENS if not (allow_logos and t in ("logo", "wordmark")))
    pages = (data.get("query") or {}).get("pages") or {}
    for p in pages.values():
        title = p.get("title") or ""
        tlow = title.lower()
        if any(bt in tlow for bt in bad_toks) or any(et in tlow for et in exclude_tokens):
            continue
        ii = (p.get("imageinfo") or [{}])[0]
        u = ii.get("thumburl") or ii.get("url") or ""
        if not u.startswith("https://") or u.lower().endswith(".svg"):
            continue
        out.append({
            "doc_id": ip_doc_id, "kind": "commons_reference", "kind_label": "Commons 参考",
            "label": f"{title_zh} · {title.replace('File:', '')[:36]}", "image_url": u,
            "source_url": f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}",
            "source_name": "Wikimedia Commons",
        })
        if len(out) >= limit:
            break
    return out


def _fetch_mediawiki_wiki(ip_doc_id: str, title_zh: str, spec: dict[str, Any], limit: int = 35) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    api = spec["api"]
    base = spec["base"]
    sname = spec["name"]
    for cat in spec.get("categories", []):
        cat_title = cat if cat.startswith("Category:") else f"Category:{cat}"
        url = (
            f"{api}?action=query&generator=categorymembers"
            f"&gcmtitle={urllib.parse.quote(cat_title)}&gcmtype=page&gcmlimit=25"
            "&prop=pageimages&piprop=original&format=json"
        )
        try:
            data = _http_get_json(url, timeout=18)
        except Exception:
            continue
        pages = (data.get("query") or {}).get("pages") or {}
        for p in pages.values():
            orig = (p.get("original") or {}).get("source") or ""
            ptitle = p.get("title") or ""
            if orig.startswith("https://"):
                out.append({
                    "doc_id": ip_doc_id, "kind": "wiki_reference", "kind_label": f"{sname} 参考",
                    "label": f"{title_zh} · {ptitle[:34]}", "image_url": orig,
                    "source_url": f"{base}{urllib.parse.quote(ptitle.replace(' ', '_'))}",
                    "source_name": sname,
                })
                if len(out) >= limit:
                    return out
        time.sleep(0.2)
    return out[:limit]


def _fetch_vtex_products(ip_doc_id: str, title_zh: str, base_url: str, sname: str, limit: int = 50) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    for start in range(0, 100, 50):
        end = start + 49
        url = f"{base_url}/api/catalog_system/pub/products/search?_from={start}&_to={end}"
        try:
            items = _http_get_json(url, timeout=20)
        except Exception:
            break
        if not isinstance(items, list) or not items:
            break
        for prod in items:
            pname = (prod.get("productName") or "Oster").strip()
            purl = prod.get("link") or base_url
            if not purl.startswith("https://"):
                purl = f"{base_url}/{prod.get('linkText', '')}/p"
            for sku in (prod.get("items") or [])[:1]:
                for im in (sku.get("images") or [])[:1]:
                    u = im.get("imageUrl") or ""
                    if u.startswith("https://") and u not in seen_u:
                        seen_u.add(u)
                        out.append({
                            "doc_id": ip_doc_id, "kind": "product", "kind_label": "官方产品图",
                            "label": f"{title_zh} · {pname[:36]}", "image_url": u,
                            "source_url": purl, "source_name": sname,
                        })
                        if len(out) >= limit:
                            return out
        time.sleep(0.2)
    return out[:limit]


def _fetch_vocadb_albums(ip_doc_id: str, title_zh: str, artist_id: int, limit: int = 35) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    url = f"https://vocadb.net/api/albums?artistId[]={artist_id}&maxResults={limit}&fields=MainPicture&sort=RatingScore"
    try:
        data = _http_get_json(url, timeout=18)
    except Exception:
        return []
    for alb in data.get("items") or []:
        pic = (alb.get("mainPicture") or {}).get("urlOriginal") or (alb.get("mainPicture") or {}).get("urlThumb") or ""
        if pic.startswith("https://"):
            aid = alb.get("id")
            out.append({
                "doc_id": ip_doc_id, "kind": "official_media_cover", "kind_label": "VocaDB 专辑封面",
                "label": f"{title_zh} · {(alb.get('name') or 'Album')[:34]}", "image_url": pic,
                "source_url": f"https://vocadb.net/Al/{aid}" if aid else "https://vocadb.net/",
                "source_name": "VocaDB",
            })
    return out[:limit]


def _fetch_google_books(ip_doc_id: str, title_zh: str, query: str, req_tokens: list[str], limit: int = 25) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    url = f"https://www.googleapis.com/books/v1/volumes?q={urllib.parse.quote_plus(query)}&maxResults=40&printType=books"
    try:
        data = _http_get_json(url, timeout=18)
    except Exception:
        return []
    for item in data.get("items") or []:
        vi = item.get("volumeInfo") or {}
        btitle = (vi.get("title") or "").lower()
        if req_tokens and not any(t in btitle for t in req_tokens):
            continue
        links = vi.get("imageLinks") or {}
        u = links.get("thumbnail") or links.get("smallThumbnail") or ""
        if not u:
            continue
        u = u.replace("http://", "https://").replace("&edge=curl", "")
        u = re.sub(r"zoom=\d+", "zoom=2", u)
        out.append({
            "doc_id": ip_doc_id, "kind": "official_media_cover", "kind_label": "出版物封面",
            "label": f"{title_zh} · {(vi.get('title') or 'Book')[:34]}", "image_url": u,
            "source_url": (vi.get("infoLink") or "https://books.google.com/").replace("http://", "https://"),
            "source_name": "Google Books",
        })
        if len(out) >= limit:
            break
    return out


def _fetch_openverse(ip_doc_id: str, title_zh: str, query: str, req_tokens: list[str], limit: int = 18) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    url = f"https://api.openverse.org/v1/images/?q={urllib.parse.quote_plus(query)}&page_size=40"
    try:
        data = _http_get_json(url, timeout=18)
    except Exception:
        return []
    for r in data.get("results") or []:
        t = (r.get("title") or "").lower()
        if req_tokens and not any(tok in t for tok in req_tokens):
            continue
        u = r.get("url") or ""
        surl = r.get("foreign_landing_url") or u
        if u.startswith("https://") and surl.startswith("https://"):
            out.append({
                "doc_id": ip_doc_id, "kind": "openverse_reference", "kind_label": "Openverse 参考",
                "label": f"{title_zh} · {(r.get('title') or query)[:34]}", "image_url": u,
                "source_url": surl, "source_name": "Openverse",
            })
            if len(out) >= limit:
                break
    return out


def _fetch_archive_org(ip_doc_id: str, title_zh: str, query: str, req_tokens: list[str], limit: int = 20) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    url = (
        "https://archive.org/advancedsearch.php"
        f"?q={urllib.parse.quote_plus(query)}&fl[]=identifier,title&rows=35&output=json"
    )
    try:
        data = _http_get_json(url, timeout=18)
    except Exception:
        return []
    for doc in ((data.get("response") or {}).get("docs") or []):
        ident = doc.get("identifier") or ""
        title = (doc.get("title") or ident)
        if isinstance(title, list):
            title = title[0] if title else ident
        if not ident or (req_tokens and not any(t in str(title).lower() for t in req_tokens)):
            continue
        out.append({
            "doc_id": ip_doc_id, "kind": "archive_reference", "kind_label": "Archive 参考",
            "label": f"{title_zh} · {str(title)[:34]}",
            "image_url": f"https://archive.org/services/img/{urllib.parse.quote(ident)}",
            "source_url": f"https://archive.org/details/{urllib.parse.quote(ident)}",
            "source_name": "Internet Archive",
        })
        if len(out) >= limit:
            break
    return out


def _fetch_flickr_public(ip_doc_id: str, title_zh: str, tags: str, req_tokens: list[str], limit: int = 20) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    url = f"https://www.flickr.com/services/feeds/photos_public.gne?format=json&nojsoncallback=1&tags={urllib.parse.quote(tags)}"
    try:
        data = _http_get_json(url, timeout=18)
    except Exception:
        return []
    for item in data.get("items") or []:
        title = (item.get("title") or "")
        tlow = (title + " " + (item.get("tags") or "")).lower()
        if req_tokens and not any(t in tlow for t in req_tokens):
            continue
        m = ((item.get("media") or {}).get("m") or "").replace("_m.jpg", "_b.jpg")
        link = item.get("link") or ""
        if m.startswith("https://") and link.startswith("https://"):
            out.append({
                "doc_id": ip_doc_id, "kind": "flickr_reference", "kind_label": "Flickr 参考",
                "label": f"{title_zh} · {title[:34]}", "image_url": m,
                "source_url": link, "source_name": "Flickr",
            })
            if len(out) >= limit:
                break
    return out


def _fetch_html_images(ip_doc_id: str, title_zh: str, page_url: str, source_name: str, limit: int = 18) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        raw = _http_get_bytes(page_url, timeout=18).decode("utf-8", errors="replace")
    except Exception:
        return []
    seen_u: set[str] = set()
    for m in re.finditer(r'(?:src|data-src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)(?:\?[^"\']*)?)["\']', raw, re.I):
        u = html_lib.unescape(m.group(1))
        if u.startswith("//"):
            u = "https:" + u
        elif u.startswith("/"):
            u = urllib.parse.urljoin(page_url, u)
        if not u.startswith("https://") or u in seen_u:
            continue
        if any(x in u.lower() for x in ("icon", "logo_footer", "sprite", "spacer", "1x1")):
            continue
        seen_u.add(u)
        out.append({
            "doc_id": ip_doc_id, "kind": "official_html", "kind_label": "官网展示图",
            "label": f"{title_zh} · {source_name}", "image_url": u,
            "source_url": page_url, "source_name": source_name,
        })
        if len(out) >= limit:
            break
    return out


def _fetch_shopify_search(ip_doc_id: str, title_zh: str, base_url: str, query: str, sname: str, limit: int = 24) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    url = f"{base_url}/search/suggest.json?q={urllib.parse.quote_plus(query)}&resources[type]=product&resources[limit]=20"
    try:
        data = _http_get_json(url, timeout=10)
    except Exception:
        return []
    prods = (((data.get("resources") or {}).get("results") or {}).get("products")) or []
    qlow = query.lower()
    for p in prods:
        ptitle = (p.get("title") or "").strip()
        if qlow not in ptitle.lower():
            continue
        handle = p.get("handle") or ""
        link = p.get("url") or ""
        if link.startswith("/"):
            link = urllib.parse.urljoin(base_url, link)
        if not link.startswith("https://"):
            link = base_url
        imgs: list[str] = []
        if handle:
            try:
                pj = _http_get_json(f"{base_url}/products/{handle}.json", timeout=10)
                for im in ((pj.get("product") or {}).get("images") or [])[:8]:
                    src = im.get("src") or ""
                    if src:
                        imgs.append(src)
            except Exception:
                pass
        if not imgs and p.get("image"):
            imgs.append(p["image"])
        for u in imgs:
            if u.startswith("//"):
                u = "https:" + u
            if not u.startswith("https://") or u in seen_u:
                continue
            seen_u.add(u)
            out.append({
                "doc_id": ip_doc_id, "kind": "product", "kind_label": "官方授权周边",
                "label": f"{title_zh} · {ptitle[:36]}", "image_url": u,
                "source_url": link, "source_name": sname,
            })
            if len(out) >= limit:
                return out
    return out


# ---------------------------------------------------------------------------
# Gather & Contact Sheets
# ---------------------------------------------------------------------------
def _gather_target(spec: dict[str, Any], by_parent: dict[str, dict[str, str]], can_create_sub: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pid = spec["doc_id"]
    zh = spec["name_zh"]
    en = spec["name_en"]
    excl = [t.lower() for t in spec.get("exclude_tokens", [])]
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []

    for aid in spec.get("anilist_ids", []):
        ac, ach = _fetch_anilist_deep(pid, zh, en, aid, by_parent, can_create_sub)
        cands.extend(ac)
        chars.extend(ach)
    for jkind, jid in spec.get("jikan", []):
        jc, jch = _fetch_jikan(pid, zh, en, jkind, jid, by_parent, can_create_sub)
        cands.extend(jc)
        chars.extend(jch)
    for tq, max_s, per_ep in spec.get("tvmaze_queries", []):
        tc, tch = _fetch_tvmaze_episodes(pid, zh, en, tq, max_s, per_ep, by_parent, can_create_sub)
        cands.extend(tc)
        chars.extend(tch)
    if "steam_appids" in spec:
        cands.extend(_fetch_steam(pid, zh, spec["steam_appids"], limit=28))
    for term, ents, lim in spec.get("itunes_media", []):
        cands.extend(_fetch_itunes_media(pid, zh, term, ents, lim, artist_filter=spec.get("itunes_artist_filter", "")))
    for base_u, sq, sname in spec.get("shopify_stores", []):
        cands.extend(_fetch_shopify_search(pid, zh, base_u, sq, sname, limit=18))
    for mw in spec.get("mediawiki_wikis", []):
        cands.extend(_fetch_mediawiki_wiki(pid, zh, mw, limit=40))
    for base_u, sname, lim in spec.get("vtex_stores", []):
        cands.extend(_fetch_vtex_products(pid, zh, base_u, sname, limit=lim))
    if "vocadb_artist_id" in spec:
        cands.extend(_fetch_vocadb_albums(pid, zh, spec["vocadb_artist_id"], limit=35))
    for gq, gtoks, glim in spec.get("google_books", []):
        cands.extend(_fetch_google_books(pid, zh, gq, gtoks, limit=glim))
    allow_logos = bool(spec.get("allow_logos", False))
    for cat in spec.get("commons_categories", []):
        cands.extend(_fetch_commons_category(pid, zh, cat, excl, limit=18, allow_logos=allow_logos))
    for sub_id, cat, tlim in spec.get("commons_team_categories", []):
        cands.extend(_fetch_commons_category(pid, zh, cat, excl, limit=tlim, target_doc_id=sub_id, allow_logos=allow_logos))
    for cq, clim in spec.get("commons_search", []):
        cands.extend(_fetch_commons_search(pid, zh, cq, excl, limit=clim, allow_logos=allow_logos))
    for oq, otoks, olim in spec.get("openverse", []):
        cands.extend(_fetch_openverse(pid, zh, oq, otoks, limit=olim))
    for aq, atoks, alim in spec.get("archive_org", []):
        cands.extend(_fetch_archive_org(pid, zh, aq, atoks, limit=alim))
    for ftags, ftoks, flim in spec.get("flickr_tags", []):
        cands.extend(_fetch_flickr_public(pid, zh, ftags, ftoks, limit=flim))
    for purl, sname in spec.get("html_pages", []):
        cands.extend(_fetch_html_images(pid, zh, purl, sname, limit=18))
    return cands, chars


def _composite_white(im: Image.Image) -> Image.Image:
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.paste(im.convert("RGBA"), (0, 0), im.convert("RGBA"))
        return bg.convert("RGB")
    return im.convert("RGB")


def _render_contact_sheets(assets: list[dict[str, Any]], only: set[str] | None = None) -> list[str]:
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    by_ip: dict[str, list[dict[str, Any]]] = {}
    for a in assets:
        by_ip.setdefault(a["ip_doc_id"], []).append(a)
    cols, rows = 6, 8
    per_sheet = cols * rows
    cell_w, cell_h = 260, 240
    img_h = 186
    font = ImageFont.load_default()
    written: list[str] = []
    for pid, items in sorted(by_ip.items()):
        if only and pid not in only:
            continue
        for old in SHEETS_DIR.glob(f"sheet_{pid}_*.jpg"):
            old.unlink()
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
            out_path = SHEETS_DIR / f"sheet_{pid}_{s_idx + 1:02d}.jpg"
            canvas.save(out_path, format="JPEG", quality=88)
            written.append(str(out_path))
    return written


def fetch_all(only: set[str] | None = None, resume: bool = False) -> dict[str, Any]:
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    docs_all, seen_sha, existing_asset_ids, base_counts, by_parent = _load_snapshot_state()

    assets_out: list[dict[str, Any]] = []
    chars_by_id: dict[str, dict[str, Any]] = {}
    ip_counts: dict[str, int] = {}
    dhashes_by_ip: dict[str, list[int]] = {}

    if STAGING_PATH.is_file() and (resume or only):
        prev = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
        for r in prev.get("assets", []):
            p = PACK_DIR / r["pack_rel_path"]
            if p.is_file():
                assets_out.append(r)
                seen_sha.add(r["sha256"])
                existing_asset_ids.add(f"ast_scope_{r['sha256'][:16]}")
                ip_counts[r["ip_doc_id"]] = ip_counts.get(r["ip_doc_id"], 0) + 1
                try:
                    with Image.open(p) as im:
                        dhashes_by_ip.setdefault(r["ip_doc_id"], []).append(_dhash(im))
                except Exception:
                    pass
        for c in prev.get("characters", []):
            chars_by_id[c["doc_id"]] = c

    for spec in TARGETS:
        pid = spec["doc_id"]
        if only and pid not in only:
            continue
        cur_staged = ip_counts.get(pid, 0)
        goal = spec["buffer"]
        if cur_staged >= goal:
            continue
        can_create_sub = (docs_all.get(pid, {}).get("category_type") == "media_anime_game")
        cands, chars = _gather_target(spec, by_parent, can_create_sub)
        if can_create_sub:
            for ch in chars:
                if ch["doc_id"] not in docs_all and ch["doc_id"] not in chars_by_id:
                    chars_by_id[ch["doc_id"]] = ch
        ip_dh = dhashes_by_ip.setdefault(pid, [])
        print(f"[{pid}] gathered {len(cands)} candidates (cur={cur_staged}/{goal})", flush=True)
        uniq_cands: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        for c in cands:
            u = c["image_url"]
            if u not in seen_urls:
                seen_urls.add(u)
                uniq_cands.append(c)

        for i in range(0, len(uniq_cands), 16):
            if ip_counts.get(pid, 0) >= goal:
                break
            chunk = uniq_cands[i : i + 16]
            results: list[tuple[dict[str, Any], tuple[bytes, str, str, int, int, int] | None]] = []
            with ThreadPoolExecutor(max_workers=6) as pool:
                futs = {pool.submit(_fetch_raw_and_validate, c["image_url"]): c for c in chunk}
                for fut in as_completed(futs):
                    results.append((futs[fut], fut.result()))
            for cand, dl in results:
                if ip_counts.get(pid, 0) >= goal:
                    break
                if not dl:
                    continue
                raw, digest, ext, w, h, dh = dl
                aid_candidate = f"ast_scope_{digest[:16]}"
                if digest in seen_sha or aid_candidate in existing_asset_ids:
                    continue
                if any(_hamming(dh, prev) <= 6 for prev in ip_dh):
                    continue
                rel_path = f"images/{pid}/{digest[:20]}.{ext}"
                out_path = PACK_DIR / rel_path
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(raw)
                seen_sha.add(digest)
                existing_asset_ids.add(aid_candidate)
                ip_dh.append(dh)
                doc_id = cand["doc_id"]
                if doc_id != pid and doc_id not in docs_all and doc_id not in chars_by_id:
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
        print(f"[{pid}] done -> staged={ip_counts.get(pid, 0)} (base={base_counts.get(pid, 0)}, total={base_counts.get(pid, 0) + ip_counts.get(pid, 0)}/{spec['target']})", flush=True)
        for idx, r in enumerate(assets_out):
            r["cell_idx"] = idx
        STAGING_PATH.write_text(
            json.dumps({"assets": assets_out, "characters": list(chars_by_id.values())}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        time.sleep(0.1)

    for i, r in enumerate(assets_out):
        r["cell_idx"] = i

    STAGING_PATH.write_text(
        json.dumps({"assets": assets_out, "characters": list(chars_by_id.values())}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    sheets = _render_contact_sheets(assets_out, only=only)
    return {
        "total_staged": len(assets_out),
        "characters_staged": len(chars_by_id),
        "ip_counts": ip_counts,
        "sheets_written": len(sheets),
    }


def status_report() -> dict[str, Any]:
    _, _, _, base_counts, _ = _load_snapshot_state()
    staged_counts: dict[str, int] = {}
    if STAGING_PATH.is_file():
        prev = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
        for r in prev.get("assets", []):
            staged_counts[r["ip_doc_id"]] = staged_counts.get(r["ip_doc_id"], 0) + 1
    rows = []
    shortfalls = []
    for t in TARGETS:
        pid = t["doc_id"]
        b = base_counts.get(pid, 0)
        s = staged_counts.get(pid, 0)
        proj = b + s
        gap = max(0, t["target"] - proj)
        rows.append({"doc_id": pid, "base": b, "staged": s, "projected": proj, "target": t["target"], "gap": gap})
        if gap > 0:
            shortfalls.append(pid)
    return {"shortfalls": shortfalls, "rows": rows}


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def apply_pack(discard_indices: set[int]) -> dict[str, Any]:
    if not STAGING_PATH.is_file():
        raise FileNotFoundError(f"Missing staging file: {STAGING_PATH}")
    docs_all, _, _, base_counts, _ = _load_snapshot_state()
    staging = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
    kept_assets: list[dict[str, Any]] = []
    for row in staging.get("assets", []):
        if row["cell_idx"] in discard_indices:
            continue
        kept_assets.append({k: v for k, v in row.items() if k != "cell_idx"})

    kept_doc_ids = {r["doc_id"] for r in kept_assets}
    seen_c: set[str] = set()
    kept_chars: list[dict[str, Any]] = []
    for c in staging.get("characters", []):
        if docs_all.get(c["ip_doc_id"], {}).get("category_type") != "media_anime_game":
            continue
        if c["doc_id"] in kept_doc_ids and c["doc_id"] not in seen_c:
            seen_c.add(c["doc_id"])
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

    unmet = []
    for t in TARGETS:
        pid = t["doc_id"]
        proj = base_counts.get(pid, 0) + counts.get(pid, 0)
        if proj < t["target"]:
            unmet.append((pid, proj, t["target"]))
    if unmet:
        raise ValueError(f"Some IPs still below target after discard: {unmet}")

    PACK_DIR.mkdir(parents=True, exist_ok=True)
    (PACK_DIR / "scope.json").write_text(json.dumps({
        "pack_id": PACK_ID,
        "version": "1.7.3",
        "description": "Expand objective reference images for 51 eval templates (30 thin IPs brought to >=100 / >=64 unique match images).",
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
        "pack_id": PACK_ID,
        "characters_count": len(kept_chars),
        "assets_count": len(kept_assets),
        "counts_by_ip": counts,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        f"# Eval 51 Templates Objective Image Expansion (`{PACK_ID}`, v1.7.3)\n\n",
        "> **离线随包原图**：本包所有参考图均已随仓库直接附带在 `images/` 目录中（单文件 `< 1.5 MB`），无需联网下载。\n\n",
        f"针对线上 51 个评测模板对应的 44 个实体中的 30 个薄弱 IP 补厚客观参考图，新增 **{len(kept_chars)} 个**角色子条目，共挂载 **{len(kept_assets)} 张**经 `6×8` 拼图视觉审计的参考图（常规/动漫游戏/NHL 达 `>= 100` 张，品牌/人物/高校达 `>= 64` 张）。\n\n",
        "| `ip_doc_id` | 名称 | 原有 `match` | 新增参考图 | 合计 | 目标 |\n|---|---|---:|---:|---:|---:|\n",
    ]
    for s in TARGETS:
        pid = s["doc_id"]
        b = base_counts.get(pid, 0)
        add = counts.get(pid, 0)
        lines.append(f"| `{pid}` | {s['name_zh']} | {b} | {add} | {b + add} | {s['target']} |\n")
    (PACK_DIR / "README.md").write_text("".join(lines), encoding="utf-8")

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
    parser.add_argument("--only", default="", help="Comma-separated doc_ids")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--render-sheets", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--discard", default="", help="Comma-separated cell_idx to discard")
    parser.add_argument("--discard-file", type=Path, default=None)
    args = parser.parse_args()

    only_set = {x.strip() for x in args.only.split(",") if x.strip()} or None

    if args.audit_targets:
        print(json.dumps(audit_targets(), ensure_ascii=False, indent=2))
    elif args.fetch:
        print(json.dumps(fetch_all(only=only_set, resume=args.resume), ensure_ascii=False, indent=2))
    elif args.status:
        print(json.dumps(status_report(), ensure_ascii=False, indent=2))
    elif args.render_sheets:
        staging = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
        print(json.dumps({"sheets": _render_contact_sheets(staging.get("assets", []), only=only_set)}, ensure_ascii=False, indent=2))
    elif args.apply:
        discard_set: set[int] = set()
        if args.discard:
            discard_set |= {int(x.strip()) for x in args.discard.split(",") if x.strip()}
        if args.discard_file and args.discard_file.is_file():
            for tok in re.split(r"[\s,]+", args.discard_file.read_text(encoding="utf-8")):
                if tok.strip().isdigit():
                    discard_set.add(int(tok.strip()))
        print(json.dumps(apply_pack(discard_set), ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
