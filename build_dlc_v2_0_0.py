#!/usr/bin/env python3
"""Build DLC 2.0.0 (`packs/wave1_expand_v2_0_0`):

Wave 1 major expansion covering 80 thin active-template macros:
  - 31 celebrity_band_artist (<64 imgs; 26 mainstream -> >=64, 5 indie artists soft_target)
  - 25 sports_university (<64 imgs; 16 NCAA + 9 federations/clubs/Olympic -> >=64)
  - 24 media_anime_game (<48 imgs -> >=64; 5 ultra-niche soft_target)

Usage:
    python3 build_dlc_v2_0_0.py --audit-targets
    python3 build_dlc_v2_0_0.py --fetch [--only id1,id2] [--resume]
    python3 build_dlc_v2_0_0.py --status
    python3 build_dlc_v2_0_0.py --render-sheets [--only id1,id2]
    python3 build_dlc_v2_0_0.py --apply [--discard-shas-file path]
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
BASELINE_SNAP_DIR = FLYWHEEL_ROOT / "runtime" / "ca58ffe0fac1d4c3a466b8a1717b9cf85e41679da9a26e8c32b8dfe3975ca685"
PACK_ID = "wave1_expand_v2_0_0"
PACK_DIR = DLC_ROOT / "packs" / PACK_ID
IMAGES_DIR = PACK_DIR / "images"

SCRATCH_DIR = Path("/Users/nitro/.gemini/antigravity/brain/aebc6c71-7ac9-44bf-80db-1ab3f6e75c4d/scratch")
STAGING_PATH = SCRATCH_DIR / "staging_v2_0_0.json"
SHEETS_DIR = SCRATCH_DIR / "contact_sheets_v2_0_0"

USER_AGENT = "IPFlywheelDLC/2.0.0 (+https://github.com/qianlvguang/ip-flywheel-dlc)"

COMMONS_BAD_TOKENS = (
    "logo", "wordmark", "flag_of_", "map_of_", "location_map", "blank",
    "placeholder", "wikimedia", "wikipedia", "disambig", "icon_",
    "svg_icon", "signature", "autograph", "grave", "tomb", "cemetery",
    "bus_stop", "street_sign", "highway", "map_", "diagram", "chart",
    "table", "graph", "ranking", "performance", "position", "history.png",
    "balans", "chant", "park_and_ride", "bus_rally",
)

# ---------------------------------------------------------------------------
# 80 Wave-1 Targets
# ---------------------------------------------------------------------------
TARGETS: list[dict[str, Any]] = [
    # --- Batch A1: 14 Rock/Pop Bands & Singers (celebrity_band_artist -> >=64) ---
    {"doc_id": "acdcllm", "name_zh": "AC/DC 乐队", "name_en": "AC/DC", "target": 64, "buffer": 72,
     "itunes_artist_filter": "ac/dc",
     "commons_categories": ["AC/DC", "AC/DC in concert", "Angus Young"],
     "itunes_media": [("AC/DC", ("album", "musicVideo"), 35)]},
    {"doc_id": "bensonboone", "name_zh": "本森·布恩 Benson Boone", "name_en": "Benson Boone", "target": 64, "buffer": 72,
     "itunes_artist_filter": "benson boone",
     "commons_categories": ["Benson Boone"], "commons_search": [("Benson Boone", 20)],
     "itunes_media": [("Benson Boone", ("album", "musicVideo"), 30)],
     "flickr_tags": [("benson,boone", ["benson"], 25)],
     "openverse": [("Benson Boone", ["benson"], 25)]},
    {"doc_id": "beyonce", "name_zh": "碧昂丝", "name_en": "Beyonce", "target": 64, "buffer": 72,
     "itunes_artist_filter": "beyonc",
     "commons_categories": ["Beyoncé", "Beyoncé in concert", "Renaissance World Tour", "Formation World Tour"],
     "commons_search": [("Beyoncé", 25)],
     "flickr_tags": [("beyonce,concert", ["beyonce"], 25)],
     "itunes_media": [("Beyonce", ("album", "musicVideo"), 35)]},
    {"doc_id": "elvis", "name_zh": "猫王埃尔维斯·普雷斯利", "name_en": "Elvis Presley", "target": 64, "buffer": 72,
     "itunes_artist_filter": "elvis",
     "commons_categories": ["Elvis Presley", "Graceland", "Elvis Presley in concert"],
     "commons_search": [("Elvis Presley", 25)],
     "flickr_tags": [("elvis,presley", ["elvis"], 25)],
     "itunes_media": [("Elvis Presley", ("album", "movie"), 35)]},
    {"doc_id": "greenday", "name_zh": "绿日乐队", "name_en": "Green Day", "target": 64, "buffer": 72,
     "itunes_artist_filter": "green day",
     "commons_categories": ["Green Day", "Green Day in concert", "Billie Joe Armstrong"],
     "commons_search": [("Green Day", 25)],
     "flickr_tags": [("greenday,concert", ["green"], 25)],
     "itunes_media": [("Green Day", ("album", "musicVideo"), 35)]},
    {"doc_id": "gunsnroses", "name_zh": "枪炮与玫瑰乐队", "name_en": "Guns N' Roses", "target": 64, "buffer": 72,
     "itunes_artist_filter": "guns n",
     "commons_categories": ["Guns N' Roses", "Slash (musician)", "Axl Rose"],
     "commons_search": [("Guns N' Roses", 25)],
     "flickr_tags": [("guns,roses", ["guns"], 25)],
     "itunes_media": [("Guns N' Roses", ("album", "musicVideo"), 35)]},
    {"doc_id": "juicewrld", "name_zh": "Juice WRLD", "name_en": "Juice WRLD", "target": 64, "buffer": 72,
     "itunes_artist_filter": "juice wrld",
     "commons_categories": ["Juice Wrld"], "commons_search": [("Juice WRLD", 15)],
     "itunes_media": [("Juice WRLD", ("album", "musicVideo"), 35)],
     "flickr_tags": [("juice,wrld", ["juice"], 25)],
     "openverse": [("Juice WRLD", ["juice"], 20)]},
    {"doc_id": "ledzeppelin", "name_zh": "齐柏林飞艇乐队", "name_en": "Led Zeppelin", "target": 64, "buffer": 72,
     "itunes_artist_filter": "led zeppelin",
     "commons_categories": ["Led Zeppelin", "Jimmy Page", "Robert Plant"],
     "itunes_media": [("Led Zeppelin", ("album", "movie"), 35)]},
    {"doc_id": "metallica", "name_zh": "金属乐队", "name_en": "Metallica", "target": 64, "buffer": 72,
     "itunes_artist_filter": "metallica",
     "commons_categories": ["Metallica", "Metallica in concert", "James Hetfield", "Kirk Hammett"],
     "itunes_media": [("Metallica", ("album", "musicVideo"), 35)]},
    {"doc_id": "michael_jackson", "name_zh": "迈克尔·杰克逊", "name_en": "Michael Jackson", "target": 64, "buffer": 72,
     "itunes_artist_filter": "michael jackson",
     "commons_categories": ["Michael Jackson", "Michael Jackson in concert", "Michael Jackson wax figures"],
     "itunes_media": [("Michael Jackson", ("album", "musicVideo", "movie"), 35)]},
    {"doc_id": "nirvana", "name_zh": "涅槃乐队", "name_en": "Nirvana", "target": 64, "buffer": 72,
     "itunes_artist_filter": "nirvana",
     "commons_categories": ["Nirvana (musical group)", "Kurt Cobain", "Dave Grohl"],
     "itunes_media": [("Nirvana", ("album", "musicVideo"), 35)]},
    {"doc_id": "one_direction", "name_zh": "单向组合", "name_en": "One Direction", "target": 64, "buffer": 72,
     "itunes_artist_filter": "one direction",
     "commons_categories": ["One Direction", "One Direction in concert", "Harry Styles"],
     "itunes_media": [("One Direction", ("album", "musicVideo", "movie"), 35)]},
    {"doc_id": "pitbull", "name_zh": "皮普保罗 Pitbull", "name_en": "Pitbull", "target": 64, "buffer": 72,
     "itunes_artist_filter": "pitbull",
     "commons_categories": ["Pitbull (rapper)"],
     "itunes_media": [("Pitbull", ("album", "musicVideo"), 35)],
     "flickr_tags": [("pitbull,rapper", ["pitbull"], 25), ("pitbull,concert", ["pitbull"], 20)],
     "exclude_tokens": ["dog", "terrier", "puppy", "canine", "breed", "shelter", "bull_terrier", "american_pit"]},
    {"doc_id": "postyaustin", "name_zh": "波兹·马龙 Post Malone", "name_en": "Post Malone", "target": 64, "buffer": 72,
     "itunes_artist_filter": "post malone",
     "commons_categories": ["Post Malone", "Post Malone in concert"],
     "itunes_media": [("Post Malone", ("album", "musicVideo"), 35)]},

    # --- Batch A2: 12 Celebrities/Athletes + 5 Indie Artists (celebrity_band_artist) ---
    {"doc_id": "ratt", "name_zh": "Ratt 乐队", "name_en": "Ratt", "target": 64, "buffer": 72,
     "itunes_artist_filter": "ratt",
     "commons_categories": ["Ratt (band)", "Stephen Pearcy", "Warren DeMartini"],
     "itunes_media": [("Ratt", ("album", "musicVideo"), 30)],
     "flickr_tags": [("ratt,band", ["ratt"], 25), ("stephen,pearcy", ["pearcy", "ratt"], 20)],
     "exclude_tokens": ["rodent", "rattus", "mouse", "mammal", "rat_"]},
    {"doc_id": "rundmc", "name_zh": "Run-D.M.C. 组合", "name_en": "Run-D.M.C.", "target": 64, "buffer": 72,
     "itunes_artist_filter": "run",
     "commons_categories": ["Run-D.M.C.", "Joseph Simmons", "Darryl McDaniels"],
     "itunes_media": [("Run-D.M.C.", ("album", "musicVideo"), 35)],
     "flickr_tags": [("rundmc", ["run"], 20)]},
    {"doc_id": "twentyonepilots", "name_zh": "二十一号飞行员乐队", "name_en": "Twenty One Pilots", "target": 64, "buffer": 72,
     "itunes_artist_filter": "twenty one pilots",
     "commons_categories": ["Twenty One Pilots", "Tyler Joseph", "Josh Dun"],
     "itunes_media": [("Twenty One Pilots", ("album", "musicVideo"), 35)]},
    {"doc_id": "slayer", "name_zh": "杀手乐队", "name_en": "Slayer", "target": 64, "buffer": 72,
     "itunes_artist_filter": "slayer",
     "commons_categories": ["Slayer (band)", "Kerry King", "Tom Araya"],
     "itunes_media": [("Slayer", ("album", "musicVideo"), 35)],
     "exclude_tokens": ["demon_slayer", "goblin_slayer", "vampire_slayer", "buffy", "kimetsu"]},
    {"doc_id": "marilyn_monroe", "name_zh": "玛丽莲·梦露", "name_en": "Marilyn Monroe", "target": 64, "buffer": 72,
     "commons_categories": ["Marilyn Monroe", "Marilyn Monroe publicity photos", "Marilyn Monroe in films", "Marilyn Monroe statues"],
     "itunes_media": [("Marilyn Monroe", ("movie", "ebook"), 25)]},
    {"doc_id": "evelknievel", "name_zh": "埃维尔·克尼维尔", "name_en": "Evel Knievel", "target": 64, "buffer": 72,
     "commons_categories": ["Evel Knievel", "Evel Knievel Museum"], "commons_search": [("Evel Knievel", 20)],
     "flickr_tags": [("evel,knievel", ["knievel"], 25)],
     "openverse": [("Evel Knievel", ["knievel"], 20)],
     "itunes_media": [("Evel Knievel", ("movie", "ebook"), 15)]},
    {"doc_id": "lionel_messi", "name_zh": "利昂内尔·梅西", "name_en": "Lionel Messi", "target": 64, "buffer": 72,
     "commons_categories": ["Lionel Messi", "Lionel Messi at the 2022 FIFA World Cup", "Lionel Messi with FC Barcelona", "Lionel Messi with Inter Miami CF"],
     "commons_search": [("Lionel Messi", 30)],
     "flickr_tags": [("lionel,messi", ["messi"], 25)],
     "openverse": [("Lionel Messi", ["messi"], 25)]},
    {"doc_id": "maradona", "name_zh": "马拉多纳", "name_en": "Diego Maradona", "target": 64, "buffer": 72,
     "commons_categories": ["Diego Maradona", "Diego Maradona statues and monuments", "Diego Maradona murals"],
     "commons_search": [("Diego Maradona", 30)],
     "flickr_tags": [("diego,maradona", ["maradona"], 25)],
     "openverse": [("Diego Maradona", ["maradona"], 25)]},
    {"doc_id": "muhammad_ali", "name_zh": "穆罕默德·阿里", "name_en": "Muhammad Ali", "target": 64, "buffer": 72,
     "commons_categories": ["Muhammad Ali", "Muhammad Ali boxing", "Muhammad Ali Center"],
     "commons_search": [("Muhammad Ali", 30)],
     "flickr_tags": [("muhammad,ali", ["ali"], 25)]},
    {"doc_id": "neymar", "name_zh": "内马尔", "name_en": "Neymar", "target": 64, "buffer": 72,
     "commons_categories": ["Neymar", "Neymar at the 2018 FIFA World Cup", "Neymar with Paris Saint-Germain F.C.", "Neymar with Brazil national football team"],
     "commons_search": [("Neymar", 30)],
     "flickr_tags": [("neymar", ["neymar"], 25)],
     "openverse": [("Neymar", ["neymar"], 25)]},
    {"doc_id": "novak_djokovic", "name_zh": "诺瓦克·德约科维奇", "name_en": "Novak Djokovic", "target": 64, "buffer": 72,
     "commons_categories": ["Novak Djokovic", "Novak Djokovic at Wimbledon", "Novak Djokovic at the French Open", "Novak Djokovic at the US Open"],
     "commons_search": [("Novak Djokovic", 30)],
     "flickr_tags": [("novak,djokovic", ["djokovic"], 25)],
     "openverse": [("Novak Djokovic", ["djokovic"], 25)]},
    {"doc_id": "yamal", "name_zh": "拉明·亚马尔", "name_en": "Lamine Yamal", "target": 64, "buffer": 72,
     "commons_categories": ["Lamine Yamal"], "commons_search": [("Lamine Yamal", 25)],
     "flickr_tags": [("lamine,yamal", ["yamal"], 25)],
     "openverse": [("Lamine Yamal", ["yamal"], 20)]},
    # 5 indie illustrators (soft_target=True)
    {"doc_id": "higuchi_yuko", "name_zh": "樋口裕子", "name_en": "Higuchi Yuko", "target": 64, "buffer": 64, "soft_target": True,
     "html_pages": [("https://higuchiyuko.com/", "Higuchi Yuko"), ("https://boriszakkaten.com/", "Boris Zakkaten")],
     "google_books": [('"Higuchi Yuko"', ["higuchi"], 20), ('"ヒグチユウコ"', ["ヒグチ"], 20)],
     "flickr_tags": [("higuchi,yuko", ["higuchi"], 15)]},
    {"doc_id": "jenny_urquhart", "name_zh": "Jenny Urquhart（英国插画师）", "name_en": "Jenny Urquhart", "target": 64, "buffer": 64, "soft_target": True,
     "html_pages": [("https://jennyurquhart.com/", "Jenny Urquhart")],
     "openverse": [("Jenny Urquhart", ["urquhart"], 15)]},
    {"doc_id": "courtneymorgenstern", "name_zh": "Courtney Morgenstern（插画师）", "name_en": "Courtney Morgenstern", "target": 64, "buffer": 64, "soft_target": True,
     "openverse": [("Courtney Morgenstern", ["morgenstern"], 15)],
     "google_books": [('"Courtney Morgenstern"', ["morgenstern"], 10)]},
    {"doc_id": "glassangelofficial", "name_zh": "glassangelofficial", "name_en": "glassangelofficial", "target": 64, "buffer": 64, "soft_target": True,
     "openverse": [("glassangelofficial", ["glassangel"], 10)]},
    {"doc_id": "lindseyferrell", "name_zh": "Lindsey Ferrell（插画师）", "name_en": "Lindsey Ferrell", "target": 64, "buffer": 64, "soft_target": True,
     "openverse": [("Lindsey Ferrell", ["ferrell"], 10)]},

    # --- Batch B1: 16 NCAA Universities (sports_university -> >=64, allow_logos=True) ---
    {"doc_id": "oklahoma_university", "name_zh": "俄克拉荷马大学", "name_en": "University of Oklahoma", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Oklahoma Sooners", "Oklahoma Sooners football", "University of Oklahoma", "Gaylord Family Oklahoma Memorial Stadium"],
     "commons_search": [("Oklahoma Sooners logo", 12), ("University of Oklahoma seal", 10)]},
    {"doc_id": "alabama", "name_zh": "阿拉巴马大学红潮队", "name_en": "Alabama Crimson Tide", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Alabama Crimson Tide", "Alabama Crimson Tide football", "Bryant–Denny Stadium"],
     "commons_search": [("Alabama Crimson Tide logo", 12), ("Alabama Crimson Tide", 15)]},
    {"doc_id": "arizona_university", "name_zh": "亚利桑那大学", "name_en": "University of Arizona", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Arizona Wildcats", "Arizona Wildcats football", "University of Arizona", "Arizona Stadium"],
     "commons_search": [("Arizona Wildcats logo", 12), ("University of Arizona seal", 10)]},
    {"doc_id": "duke_university", "name_zh": "杜克大学", "name_en": "Duke University", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Duke Blue Devils", "Duke Blue Devils men's basketball", "Duke University", "Cameron Indoor Stadium"],
     "commons_search": [("Duke Blue Devils logo", 12), ("Duke University seal", 10)]},
    {"doc_id": "florida", "name_zh": "佛罗里达大学短吻鳄队", "name_en": "Florida Gators", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Florida Gators", "Florida Gators football", "Ben Hill Griffin Stadium"],
     "commons_search": [("Florida Gators logo", 12), ("Florida Gators", 15)]},
    {"doc_id": "libertyuniversity", "name_zh": "自由大学火焰队", "name_en": "Liberty University", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Liberty Flames", "Liberty Flames football", "Liberty University", "Williams Stadium (Lynchburg)"],
     "commons_search": [("Liberty Flames", 15), ("Liberty University", 15)]},
    {"doc_id": "maryland", "name_zh": "马里兰大学龟鳖队", "name_en": "Maryland Terrapins", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Maryland Terrapins", "Maryland Terrapins football", "SECU Stadium"],
     "commons_search": [("Maryland Terrapins logo", 12), ("Maryland Terrapins", 15)]},
    {"doc_id": "michigan_state", "name_zh": "密歇根州立大学斯巴达人队", "name_en": "Michigan State", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Michigan State Spartans", "Michigan State Spartans football", "Michigan State University", "Spartan Stadium"],
     "commons_search": [("Michigan State Spartans logo", 12)]},
    {"doc_id": "nebraska", "name_zh": "内布拉斯加大学", "name_en": "Nebraska Cornhuskers", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Nebraska Cornhuskers", "Nebraska Cornhuskers football", "Memorial Stadium (Lincoln)"],
     "commons_search": [("Nebraska Cornhuskers logo", 12)]},
    {"doc_id": "oregon", "name_zh": "俄勒冈大学鸭队", "name_en": "Oregon Ducks", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Oregon Ducks", "Oregon Ducks football", "Autzen Stadium"],
     "commons_search": [("Oregon Ducks logo", 12), ("Oregon Ducks", 15)]},
    {"doc_id": "uga", "name_zh": "佐治亚大学斗牛犬队", "name_en": "UGA", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Georgia Bulldogs", "Georgia Bulldogs football", "Sanford Stadium"],
     "commons_search": [("Georgia Bulldogs logo", 12)]},
    {"doc_id": "university_of_michigan", "name_zh": "密歇根大学", "name_en": "University of Michigan", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Michigan Wolverines", "Michigan Wolverines football", "University of Michigan", "Michigan Stadium"],
     "commons_search": [("Michigan Wolverines logo", 12)]},
    {"doc_id": "university_of_utah", "name_zh": "犹他大学", "name_en": "University of Utah", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Utah Utes", "Utah Utes football", "University of Utah", "Rice-Eccles Stadium"],
     "commons_search": [("Utah Utes logo", 12)]},
    {"doc_id": "universityofkentucky", "name_zh": "肯塔基大学", "name_en": "University of Kentucky", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Kentucky Wildcats", "Kentucky Wildcats men's basketball", "University of Kentucky", "Kroger Field"],
     "commons_search": [("Kentucky Wildcats logo", 12)]},
    {"doc_id": "wku", "name_zh": "西肯塔基大学山顶人队", "name_en": "Western Kentucky University", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Western Kentucky Hilltoppers", "Western Kentucky University", "Houchens Industries–L. T. Smith Stadium"],
     "commons_search": [("Western Kentucky Hilltoppers", 15), ("WKU Hilltoppers", 15)]},
    {"doc_id": "ohio", "name_zh": "俄亥俄州立大学七叶树队", "name_en": "Ohio State Buckeyes", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Ohio State Buckeyes", "Ohio State Buckeyes football", "Ohio Stadium"],
     "commons_search": [("Ohio State Buckeyes logo", 12)]},

    # --- Batch B2: 9 Federations / Clubs / Olympic / Rugby / Motorsports (sports_university -> >=64, allow_logos=True) ---
    {"doc_id": "alemannia_aachen", "name_zh": "亚琛阿勒曼尼亚足球俱乐部", "name_en": "Alemannia Aachen", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Alemannia Aachen", "Tivoli (Aachen)", "Players of Alemannia Aachen"],
     "commons_search": [("Alemannia Aachen", 25)]},
    {"doc_id": "all_blacks", "name_zh": "新西兰全黑队", "name_en": "All Blacks", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["New Zealand national rugby union team", "All Blacks", "Haka (All Blacks)"]},
    {"doc_id": "apf", "name_zh": "巴拉圭足球协会", "name_en": "APF Paraguay", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Paraguay national football team", "Paraguayan Football Association", "Estadio Defensores del Chaco"]},
    {"doc_id": "cbf", "name_zh": "巴西足球协会", "name_en": "CBF Brazil", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Brazil national football team", "Brazilian Football Confederation", "Brazil at the 2022 FIFA World Cup"]},
    {"doc_id": "hendrickmotorsports", "name_zh": "亨德里克赛车队", "name_en": "Hendrick Motorsports", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Hendrick Motorsports", "Jimmie Johnson", "Jeff Gordon", "Chase Elliott", "Kyle Larson"]},
    {"doc_id": "olympic", "name_zh": "奥林匹克运动会", "name_en": "Olympic Games", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Olympic Games", "Olympic rings", "Olympic medals", "Olympic torch"]},
    {"doc_id": "rbfa", "name_zh": "比利时皇家足球协会", "name_en": "RBFA Belgium", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Belgium national football team", "Royal Belgian Football Association", "King Baudouin Stadium"]},
    {"doc_id": "rfef", "name_zh": "西班牙皇家足协", "name_en": "RFEF", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Spain national football team", "Royal Spanish Football Federation", "Spain at the 2022 FIFA World Cup"]},
    {"doc_id": "sharks_rugby", "name_zh": "鲨鱼橄榄球队", "name_en": "Sharks Rugby", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Sharks (rugby union)", "Kings Park Stadium"],
     "commons_search": [("Sharks rugby", 25), ("Cell C Sharks", 15)],
     "flickr_tags": [("sharks,rugby", ["sharks"], 20)],
     "exclude_tokens": ["great_white", "whale_shark", "hammerhead", "aquarium", "ocean", "reef", "san_jose_sharks", "cronulla"]},

    # --- Batch C1: 14 Very Thin media_anime_game (<=15 imgs -> >=64) ---
    {"doc_id": "et", "name_zh": "E.T. 外星人", "name_en": "E.T. the Extra-Terrestrial", "target": 64, "buffer": 72,
     "commons_categories": ["E.T. the Extra-Terrestrial"], "commons_search": [("E.T. the Extra-Terrestrial", 20)],
     "itunes_media": [("E.T. the Extra-Terrestrial", ("movie", "album", "ebook"), 20)],
     "flickr_tags": [("et,extraterrestrial", ["e.t."], 20), ("et,spielberg", ["e.t."], 15)],
     "shopify_stores": [("https://trickortreatstudios.com", "e.t.", "Trick or Treat Studios"), ("https://store.necaonline.com", "e.t.", "NECA Store")]},
    {"doc_id": "sandmaennchen", "name_zh": "沙人", "name_en": "Unser Sandmännchen", "target": 64, "buffer": 72,
     "commons_categories": ["Sandmännchen"], "commons_search": [("Sandmännchen", 25)],
     "tvmaze_queries": [("Unser Sandmännchen", 1, 25)],
     "itunes_media": [("Sandmännchen", ("tvSeason", "ebook", "album"), 20)]},
    {"doc_id": "spotit", "name_zh": "spot_it", "name_en": "spot_it", "target": 64, "buffer": 64, "soft_target": True,
     "commons_categories": ["Dobble"], "commons_search": [("Dobble", 15)],
     "itunes_media": [("Dobble", ("software", "ebook"), 15), ("Spot It", ("software", "ebook"), 15)],
     "openverse": [("Dobble game", ["dobble"], 15)]},
    {"doc_id": "hotstuff", "name_zh": "小恶魔霍特斯塔夫", "name_en": "Hot Stuff the Little Devil", "target": 64, "buffer": 64, "soft_target": True,
     "google_books": [('"Hot Stuff" "Harvey"', ["hot stuff"], 20)],
     "archive_org": [('"Hot Stuff" AND "Harvey"', ["hot stuff"], 20)],
     "flickr_tags": [("hot,stuff,harvey", ["hot stuff"], 15)]},
    {"doc_id": "mr_men_little_miss", "name_zh": "奇先生妙小姐", "name_en": "Mr. Men Little Miss", "target": 64, "buffer": 72,
     "tvmaze_queries": [("The Mr. Men Show", 1, 25)],
     "itunes_media": [("Mr. Men", ("ebook", "tvSeason", "software"), 25), ("Little Miss", ("ebook",), 20)],
     "google_books": [('"Mr. Men" "Roger Hargreaves"', ["mr."], 25)],
     "commons_categories": ["Mr. Men"]},
    {"doc_id": "rockybalboa", "name_zh": "洛奇", "name_en": "Rocky Balboa", "target": 64, "buffer": 72,
     "commons_categories": ["Rocky (franchise)", "Rocky Statue"], "commons_search": [("Rocky Balboa", 20)],
     "itunes_media": [("Rocky", ("movie", "album"), 25)],
     "flickr_tags": [("rocky,balboa", ["rocky"], 20)],
     "openverse": [("Rocky Balboa", ["rocky"], 15)]},
    {"doc_id": "ohayou_spank", "name_zh": "早上好！斯潘克", "name_en": "Ohayou! Spank", "target": 64, "buffer": 64, "soft_target": True,
     "anilist_ids": [2912], "jikan": [("anime", 2912), ("manga", 12582)],
     "google_books": [('"おはよう!スパンク"', ["スパンク"], 15)]},
    {"doc_id": "pikmin", "name_zh": "皮克敏", "name_en": "Pikmin", "target": 64, "buffer": 72,
     "mediawiki_wikis": [{"api": "https://www.pikminwiki.com/api.php", "base": "https://www.pikminwiki.com/", "name": "Pikipedia",
                          "categories": ["Pikmin_family", "Enemies", "Characters", "Treasures"]}],
     "commons_categories": ["Pikmin"], "itunes_media": [("Pikmin", ("ebook", "album"), 15)]},
    {"doc_id": "atari", "name_zh": "雅达利", "name_en": "Atari", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Atari", "Atari 2600", "Atari logos", "Atari arcade games"],
     "steam_appids": [1919470, 400020],
     "itunes_media": [("Atari", ("software", "ebook"), 15)]},
    {"doc_id": "badcutebunny", "name_zh": "Bad Cute Bunny（兔耳潮玩角色）", "name_en": "Bad Cute Bunny", "target": 64, "buffer": 64, "soft_target": True,
     "openverse": [("Bad Cute Bunny", ["bunny"], 10)]},
    {"doc_id": "monopoly", "name_zh": "大富翁", "name_en": "Monopoly", "target": 64, "buffer": 72, "allow_logos": True,
     "commons_categories": ["Monopoly (game)", "Monopoly boards"],
     "steam_appids": [562810, 2062430],
     "itunes_media": [("Monopoly", ("software", "ebook"), 25)]},
    {"doc_id": "pandorobo", "name_zh": "面包小偷", "name_en": "Pan Dorobo", "target": 64, "buffer": 64, "soft_target": True,
     "html_pages": [("https://ehon.kadokawa.co.jp/pandorobo/", "Kadokawa Pandorobo")],
     "google_books": [('"パンどろぼう"', ["パンどろぼう"], 20)],
     "itunes_media": [("パンどろぼう", ("ebook",), 15)],
     "flickr_tags": [("pandorobo", ["pandorobo"], 15)]},
    {"doc_id": "underdog", "name_zh": "超狗任务 / 弱者超人", "name_en": "Underdog", "target": 64, "buffer": 72,
     "tvmaze_queries": [("Underdog", 1, 25)],
     "itunes_media": [("Underdog", ("movie", "tvSeason", "ebook"), 20)],
     "commons_categories": ["Underdog (TV series)"],
     "flickr_tags": [("underdog,cartoon", ["underdog"], 15)]},
    {"doc_id": "cobra", "name_zh": "眼镜蛇 / 哥布拉", "name_en": "Cobra", "target": 64, "buffer": 72,
     "anilist_ids": [2451, 2452, 5032], "jikan": [("anime", 2451), ("manga", 1062)],
     "tvmaze_queries": [("Space Adventure Cobra", 1, 20)],
     "exclude_tokens": ["snake", "reptile", "shelby", "ford", "helicopter"]},

    # --- Batch C2: 10 Medium-Thin media_anime_game (21-47 imgs -> >=64) ---
    {"doc_id": "forza", "name_zh": "极限竞速", "name_en": "Forza", "target": 64, "buffer": 35,
     "steam_appids": [1551360, 1293830, 2440510],
     "commons_categories": ["Forza (series)"]},
    {"doc_id": "itmovie", "name_zh": "小丑回魂 It", "name_en": "It", "target": 64, "buffer": 48,
     "itunes_media": [("It", ("movie",), 15), ("It Chapter Two", ("movie",), 10)],
     "commons_categories": ["Pennywise"],
     "shopify_stores": [("https://trickortreatstudios.com", "pennywise", "Trick or Treat Studios"), ("https://store.necaonline.com", "pennywise", "NECA Store")],
     "flickr_tags": [("pennywise,it", ["pennywise"], 25)]},
    {"doc_id": "pinkpanther", "name_zh": "粉红豹", "name_en": "Pink Panther", "target": 64, "buffer": 48,
     "tvmaze_queries": [("The Pink Panther Show", 1, 20), ("Pink Panther and Pals", 1, 20)],
     "commons_categories": ["Pink Panther"],
     "itunes_media": [("Pink Panther", ("movie", "tvSeason", "ebook"), 20)]},
    {"doc_id": "monchhichi", "name_zh": "蒙奇奇", "name_en": "Monchhichi", "target": 64, "buffer": 42,
     "html_pages": [("https://www.monchhichi.co.jp/goods/", "Monchhichi Goods"), ("https://www.monchhichi.co.jp/goods/?p=2", "Monchhichi Goods P2")],
     "tvmaze_queries": [("Monchhichi Tribe", 1, 20)],
     "commons_categories": ["Monchhichi"], "commons_search": [("Monchhichi", 15)],
     "itunes_media": [("Monchhichi", ("tvSeason", "ebook", "software"), 15)]},
    {"doc_id": "legorelated", "name_zh": "乐高", "name_en": "LEGO", "target": 64, "buffer": 40, "allow_logos": True,
     "commons_categories": ["Lego", "Lego minifigures", "Lego sets"],
     "steam_appids": [920210, 32440]},
    {"doc_id": "stealabrainrot", "name_zh": "Steal a Brainrot", "name_en": "Steal a Brainrot", "target": 64, "buffer": 35, "soft_target": True,
     "itunes_media": [("Brainrot", ("software", "ebook"), 20)],
     "openverse": [("Italian brainrot", ["brainrot"], 15)]},
    {"doc_id": "dune", "name_zh": "沙丘", "name_en": "Dune", "target": 64, "buffer": 35,
     "steam_appids": [1605220, 1172710],
     "itunes_media": [("Dune", ("movie", "ebook", "album"), 25)],
     "commons_categories": ["Dune (franchise)", "Dune (2021 film)"],
     "exclude_tokens": ["sand_dune", "sahara", "beach", "geology", "desert_sand"]},
    {"doc_id": "angry_birds", "name_zh": "愤怒的小鸟", "name_en": "Angry Birds", "target": 64, "buffer": 25,
     "commons_categories": ["Angry Birds"],
     "tvmaze_queries": [("Angry Birds Toons", 1, 15)],
     "itunes_media": [("Angry Birds", ("software", "movie", "ebook"), 20)]},
    {"doc_id": "dandys_world", "name_zh": "丹迪的世界", "name_en": "Dandy's World", "target": 64, "buffer": 25, "soft_target": True,
     "openverse": [("Dandy's World", ["dandy"], 15)],
     "flickr_tags": [("dandys,world", ["dandy"], 15)]},
    {"doc_id": "paw_patrol", "name_zh": "汪汪队立大功", "name_en": "PAW Patrol", "target": 64, "buffer": 25,
     "tvmaze_queries": [("PAW Patrol", 1, 25)],
     "steam_appids": [1167630, 1430420],
     "itunes_media": [("PAW Patrol", ("tvSeason", "ebook", "software"), 15)]},
]


# ---------------------------------------------------------------------------
# Baseline Snapshot Loader
# ---------------------------------------------------------------------------
def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return s[:40] or "char"


def _norm_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def _load_snapshot_state() -> tuple[dict[str, dict[str, Any]], set[str], set[str], dict[str, int], dict[str, dict[str, str]]]:
    snap = BASELINE_SNAP_DIR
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
                existing_asset_ids.add(aid[:26])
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


def audit_targets() -> dict[str, Any]:
    docs, _, _, counts, _ = _load_snapshot_state()
    rows = []
    missing = []
    total_need = 0
    for t in TARGETS:
        pid = t["doc_id"]
        d = docs.get(pid)
        if not d:
            missing.append(pid)
        cur = counts.get(pid, 0)
        need = max(0, t["target"] - cur)
        total_need += need
        rows.append({
            "doc_id": pid, "exists": bool(d), "category_type": d.get("category_type") if d else None,
            "current_match": cur, "target": t["target"], "need": need, "soft": bool(t.get("soft_target")),
        })
    return {"targets": len(TARGETS), "missing": missing, "total_need": total_need, "rows": rows}


# ---------------------------------------------------------------------------
# HTTP & Image Validation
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
          edges { node { id name { full native } image { large } siteUrl } }
        }
      }
    }"""
    for page in (1, 2):
        try:
            payload = json.dumps({"query": query, "variables": {"id": anilist_id, "page": page}}).encode("utf-8")
            res = _http_get_json("https://graphql.anilist.co", timeout=12, data=payload,
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
            media = (res.get("data") or {}).get("Media") or {}
        except Exception:
            break
        if not media:
            break
        murl = media.get("siteUrl") or f"https://anilist.co/anime/{anilist_id}"
        if page == 1:
            cov = (media.get("coverImage") or {}).get("extraLarge") or (media.get("coverImage") or {}).get("large") or ""
            if cov.startswith("https://"):
                cands.append({"doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方主视觉",
                              "label": f"{title_zh} · AniList Cover", "image_url": cov, "source_url": murl, "source_name": "AniList"})
            ban = media.get("bannerImage") or ""
            if ban.startswith("https://"):
                cands.append({"doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方横幅",
                              "label": f"{title_zh} · AniList Banner", "image_url": ban, "source_url": murl, "source_name": "AniList"})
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
                chars.append({
                    "ip_doc_id": ip_doc_id, "doc_id": sub_id, "submodule_type": "character",
                    "name_zh": cname, "name_en": cname, "aliases": [x for x in (cname, native) if x],
                    "summary_text": f"《{title_zh}》（{title_en}）登场角色。",
                    "work": title_en, "source_url": node.get("siteUrl") or murl,
                    "source_identity": f"anilist-character:{node.get('id')}",
                })
            cands.append({"doc_id": sub_id, "kind": "character_portrait", "kind_label": "角色官方立绘",
                          "label": f"{title_zh} · {cname}", "image_url": cimg, "source_url": node.get("siteUrl") or murl, "source_name": "AniList"})
        if not (ch_conn.get("pageInfo") or {}).get("hasNextPage"):
            break
        time.sleep(0.4)
    return cands, chars


def _fetch_jikan(ip_doc_id: str, title_zh: str, title_en: str, kind: str, mal_id: int, by_parent: dict[str, dict[str, str]], can_create_sub: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []
    try:
        pics = _http_get_json(f"https://api.jikan.moe/v4/{kind}/{mal_id}/pictures", timeout=10)
        for p in (pics.get("data") or [])[:12]:
            u = ((p.get("jpg") or {}).get("large_image_url")) or ((p.get("jpg") or {}).get("image_url")) or ""
            if u.startswith("https://"):
                cands.append({"doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方视觉图",
                              "label": f"{title_zh} · MAL Picture", "image_url": u,
                              "source_url": f"https://myanimelist.net/{kind}/{mal_id}", "source_name": "MyAnimeList"})
    except Exception:
        pass
    time.sleep(0.4)
    try:
        ch_data = _http_get_json(f"https://api.jikan.moe/v4/{kind}/{mal_id}/characters", timeout=10)
        for row in (ch_data.get("data") or [])[:25]:
            ch = row.get("character") or {}
            cname = (ch.get("name") or "").strip()
            u = (((ch.get("images") or {}).get("jpg") or {}).get("image_url")) or ""
            if not cname or not u.startswith("https://") or "questionmark" in u:
                continue
            cname_clean = f"{cname.split(',', 1)[1].strip()} {cname.split(',', 1)[0].strip()}" if "," in cname else cname
            sub_id, is_existing = _bind_char_id(ip_doc_id, cname_clean, by_parent, can_create_sub)
            if not is_existing and can_create_sub:
                chars.append({
                    "ip_doc_id": ip_doc_id, "doc_id": sub_id, "submodule_type": "character",
                    "name_zh": cname_clean, "name_en": cname_clean, "aliases": [cname_clean],
                    "summary_text": f"《{title_zh}》（{title_en}）登场角色。",
                    "work": title_en, "source_url": ch.get("url") or f"https://myanimelist.net/{kind}/{mal_id}",
                    "source_identity": f"mal-character:{ch.get('mal_id')}",
                })
            cands.append({"doc_id": sub_id, "kind": "character_portrait", "kind_label": "角色官方立绘",
                          "label": f"{title_zh} · {cname_clean}", "image_url": u,
                          "source_url": ch.get("url") or f"https://myanimelist.net/{kind}/{mal_id}", "source_name": "MyAnimeList"})
    except Exception:
        pass
    time.sleep(0.4)
    return cands, chars


def _fetch_tvmaze_episodes(ip_doc_id: str, title_zh: str, title_en: str, query: str, max_shows: int, per_show_episodes: int, by_parent: dict[str, dict[str, str]], can_create_sub: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    try:
        shows = _http_get_json(f"https://api.tvmaze.com/search/shows?q={urllib.parse.quote_plus(query)}", timeout=10)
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
            imgs = _http_get_json(f"https://api.tvmaze.com/shows/{sid}/images", timeout=10)
            for im in imgs[:8]:
                res_map = im.get("resolutions") or {}
                u = ((res_map.get("original") or {}).get("url")) or ((res_map.get("medium") or {}).get("url")) or ""
                if u.startswith("https://"):
                    cands.append({"doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方海报与剧照",
                                  "label": f"{title_zh} · TVmaze ({im.get('type', 'poster')})", "image_url": u, "source_url": surl, "source_name": "TVmaze"})
        except Exception:
            pass
        try:
            cast = _http_get_json(f"https://api.tvmaze.com/shows/{sid}/cast", timeout=10)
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
                        "work": title_en, "source_url": ch.get("url") or surl, "source_identity": f"tvmaze-character:{ch.get('id')}",
                    })
                cands.append({"doc_id": sub_id, "kind": "character_portrait", "kind_label": "角色剧照",
                              "label": f"{title_zh} · {cname}", "image_url": cimg, "source_url": ch.get("url") or surl, "source_name": "TVmaze"})
        except Exception:
            pass
        try:
            eps = _http_get_json(f"https://api.tvmaze.com/shows/{sid}/episodes", timeout=12)
            ep_imgs = [ep for ep in eps if ((ep.get("image") or {}).get("original") or (ep.get("image") or {}).get("medium"))]
            if ep_imgs:
                step = max(1, len(ep_imgs) // max(1, per_show_episodes))
                for ep in ep_imgs[::step][:per_show_episodes]:
                    im = ep.get("image") or {}
                    u = im.get("original") or im.get("medium") or ""
                    if u.startswith("https://"):
                        cands.append({"doc_id": ip_doc_id, "kind": "episode_still", "kind_label": "剧集官方剧照",
                                      "label": f"{title_zh} · {(ep.get('name') or 'Episode')[:36]}", "image_url": u,
                                      "source_url": ep.get("url") or surl, "source_name": "TVmaze Ep"})
        except Exception:
            pass
        time.sleep(0.15)
    return cands, chars


def _fetch_itunes_media(ip_doc_id: str, title_zh: str, term: str, entities: tuple[str, ...], limit: int, artist_filter: str = "") -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    req_tok = [t for t in re.findall(r"[a-z0-9]+", term.lower()) if len(t) >= 3]
    for ent in entities:
        try:
            data = _http_get_json(f"https://itunes.apple.com/search?term={urllib.parse.quote_plus(term)}&entity={ent}&limit=25", timeout=10)
        except Exception:
            continue
        for r in data.get("results") or []:
            tname = (r.get("trackName") or r.get("collectionName") or r.get("artistName") or "").lower()
            aname = (r.get("artistName") or "").lower()
            if artist_filter and ent in ("album", "musicVideo") and artist_filter.lower() not in aname:
                continue
            if not artist_filter and req_tok and not all(t in tname for t in req_tok[:2]):
                continue
            urls: list[str] = []
            art = r.get("artworkUrl512") or r.get("artworkUrl100") or ""
            if art:
                urls.append(re.sub(r"/\d+x\d+bb\.", "/600x600bb.", art))
            if ent == "software":
                urls.extend(list(r.get("screenshotUrls") or [])[:5])
            for u in urls:
                if u and u.startswith("https://") and u not in seen_u:
                    seen_u.add(u)
                    out.append({
                        "doc_id": ip_doc_id, "kind": "official_media_cover", "kind_label": "Apple 官方封面/截图",
                        "label": f"{title_zh} · {(r.get('trackName') or r.get('collectionName') or term)[:38]}",
                        "image_url": u, "source_url": r.get("trackViewUrl") or r.get("collectionViewUrl") or "https://www.apple.com/",
                        "source_name": f"iTunes ({ent})",
                    })
                    if len(out) >= limit:
                        return out
        time.sleep(0.1)
    return out[:limit]


def _fetch_steam(ip_doc_id: str, title_zh: str, appids: list[int], limit: int = 25) -> list[dict[str, Any]]:
    cands: list[dict[str, Any]] = []
    for aid in appids:
        try:
            data = _http_get_json(f"https://store.steampowered.com/api/appdetails?appids={aid}&l=schinese", timeout=10)
        except Exception:
            continue
        entry = data.get(str(aid)) or {}
        if not entry.get("success"):
            continue
        info = entry.get("data") or {}
        store_url = f"https://store.steampowered.com/app/{aid}"
        hdr = info.get("header_image")
        if hdr and hdr.startswith("https://"):
            cands.append({"doc_id": ip_doc_id, "kind": "game_key_visual", "kind_label": "Steam 官方封面",
                          "label": f"{title_zh} · {info.get('name', 'Steam')[:32]}", "image_url": hdr, "source_url": store_url, "source_name": "Steam"})
        for sc in (info.get("screenshots") or [])[:12]:
            u = sc.get("path_full") or sc.get("path_thumbnail") or ""
            if u.startswith("https://"):
                cands.append({"doc_id": ip_doc_id, "kind": "game_screenshot", "kind_label": "Steam 官方截图",
                              "label": f"{title_zh} · {info.get('name', 'Steam')[:30]}", "image_url": u, "source_url": store_url, "source_name": "Steam"})
        time.sleep(0.15)
    return cands[:limit]


def _fetch_commons_category(ip_doc_id: str, title_zh: str, category: str, exclude_tokens: list[str], limit: int = 22, allow_logos: bool = False) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    cat_title = category if category.startswith("Category:") else f"Category:{category}"
    url = (
        "https://commons.wikimedia.org/w/api.php?action=query&generator=categorymembers"
        f"&gcmtitle={urllib.parse.quote(cat_title)}&gcmtype=file&gcmlimit=45"
        "&prop=imageinfo&iiprop=url|mime&iiurlwidth=800&format=json"
    )
    try:
        data = _http_get_json(url, timeout=12)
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


def _fetch_commons_search(ip_doc_id: str, title_zh: str, query: str, exclude_tokens: list[str], limit: int = 15, allow_logos: bool = False) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    url = (
        "https://commons.wikimedia.org/w/api.php?action=query&generator=search"
        f"&gsrsearch={urllib.parse.quote_plus(query)}&gsrnamespace=6&gsrlimit=30"
        "&prop=imageinfo&iiprop=url|mime&iiurlwidth=800&format=json"
    )
    try:
        data = _http_get_json(url, timeout=12)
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


def _fetch_mediawiki_wiki(ip_doc_id: str, title_zh: str, spec: dict[str, Any], limit: int = 40) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    api, base, sname = spec["api"], spec["base"], spec["name"]
    for cat in spec.get("categories", []):
        cat_title = cat if cat.startswith("Category:") else f"Category:{cat}"
        url = f"{api}?action=query&generator=categorymembers&gcmtitle={urllib.parse.quote(cat_title)}&gcmtype=page&gcmlimit=25&prop=pageimages&piprop=original&format=json"
        try:
            data = _http_get_json(url, timeout=12)
        except Exception:
            continue
        for p in ((data.get("query") or {}).get("pages") or {}).values():
            orig = (p.get("original") or {}).get("source") or ""
            ptitle = p.get("title") or ""
            if orig.startswith("https://"):
                out.append({"doc_id": ip_doc_id, "kind": "wiki_reference", "kind_label": f"{sname} 参考",
                            "label": f"{title_zh} · {ptitle[:34]}", "image_url": orig,
                            "source_url": f"{base}{urllib.parse.quote(ptitle.replace(' ', '_'))}", "source_name": sname})
                if len(out) >= limit:
                    return out
        time.sleep(0.15)
    return out[:limit]


def _fetch_google_books(ip_doc_id: str, title_zh: str, query: str, req_tokens: list[str], limit: int = 25) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        data = _http_get_json(f"https://www.googleapis.com/books/v1/volumes?q={urllib.parse.quote_plus(query)}&maxResults=40&printType=books", timeout=10)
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
        u = re.sub(r"zoom=\d+", "zoom=2", u.replace("http://", "https://").replace("&edge=curl", ""))
        out.append({"doc_id": ip_doc_id, "kind": "official_media_cover", "kind_label": "出版物封面",
                    "label": f"{title_zh} · {(vi.get('title') or 'Book')[:34]}", "image_url": u,
                    "source_url": (vi.get("infoLink") or "https://books.google.com/").replace("http://", "https://"), "source_name": "Google Books"})
        if len(out) >= limit:
            break
    return out


def _fetch_openverse(ip_doc_id: str, title_zh: str, query: str, req_tokens: list[str], exclude_tokens: list[str], limit: int = 18) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        data = _http_get_json(f"https://api.openverse.org/v1/images/?q={urllib.parse.quote_plus(query)}&page_size=40", timeout=10)
    except Exception:
        return []
    for r in data.get("results") or []:
        t = (r.get("title") or "").lower()
        if (req_tokens and not any(tok in t for tok in req_tokens)) or any(et in t for et in exclude_tokens):
            continue
        u, surl = r.get("url") or "", r.get("foreign_landing_url") or ""
        if u.startswith("https://") and surl.startswith("https://"):
            out.append({"doc_id": ip_doc_id, "kind": "openverse_reference", "kind_label": "Openverse 参考",
                        "label": f"{title_zh} · {(r.get('title') or query)[:34]}", "image_url": u, "source_url": surl, "source_name": "Openverse"})
            if len(out) >= limit:
                break
    return out


def _fetch_archive_org(ip_doc_id: str, title_zh: str, query: str, req_tokens: list[str], limit: int = 20) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        data = _http_get_json(f"https://archive.org/advancedsearch.php?q={urllib.parse.quote_plus(query)}&fl[]=identifier,title&rows=35&output=json", timeout=10)
    except Exception:
        return []
    for doc in ((data.get("response") or {}).get("docs") or []):
        ident = doc.get("identifier") or ""
        title = doc.get("title") or ident
        if isinstance(title, list):
            title = title[0] if title else ident
        if not ident or (req_tokens and not any(t in str(title).lower() for t in req_tokens)):
            continue
        out.append({"doc_id": ip_doc_id, "kind": "archive_reference", "kind_label": "Archive 参考",
                    "label": f"{title_zh} · {str(title)[:34]}", "image_url": f"https://archive.org/services/img/{urllib.parse.quote(ident)}",
                    "source_url": f"https://archive.org/details/{urllib.parse.quote(ident)}", "source_name": "Internet Archive"})
        if len(out) >= limit:
            break
    return out


def _fetch_flickr_public(ip_doc_id: str, title_zh: str, tags: str, req_tokens: list[str], exclude_tokens: list[str], limit: int = 20) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        data = _http_get_json(f"https://www.flickr.com/services/feeds/photos_public.gne?format=json&nojsoncallback=1&tags={urllib.parse.quote(tags)}", timeout=10)
    except Exception:
        return []
    for item in data.get("items") or []:
        title = item.get("title") or ""
        tlow = (title + " " + (item.get("tags") or "")).lower()
        if (req_tokens and not any(t in tlow for t in req_tokens)) or any(et in tlow for et in exclude_tokens):
            continue
        m = ((item.get("media") or {}).get("m") or "").replace("_m.jpg", "_b.jpg")
        link = item.get("link") or ""
        if m.startswith("https://") and link.startswith("https://"):
            out.append({"doc_id": ip_doc_id, "kind": "flickr_reference", "kind_label": "Flickr 参考",
                        "label": f"{title_zh} · {title[:34]}", "image_url": m, "source_url": link, "source_name": "Flickr"})
            if len(out) >= limit:
                break
    return out


def _fetch_shopify_search(ip_doc_id: str, title_zh: str, base_url: str, query: str, sname: str, limit: int = 24) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    try:
        data = _http_get_json(f"{base_url}/search/suggest.json?q={urllib.parse.quote_plus(query)}&resources[type]=product&resources[limit]=20", timeout=10)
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
                    if im.get("src"):
                        imgs.append(im["src"])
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
            out.append({"doc_id": ip_doc_id, "kind": "product", "kind_label": "官方授权周边",
                        "label": f"{title_zh} · {ptitle[:36]}", "image_url": u, "source_url": link, "source_name": sname})
            if len(out) >= limit:
                return out
    return out


def _fetch_html_images(ip_doc_id: str, title_zh: str, page_url: str, source_name: str, limit: int = 18) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        raw = _http_get_bytes(page_url, timeout=10).decode("utf-8", errors="replace")
    except Exception:
        return []
    seen_u: set[str] = set()
    for m in re.finditer(r'(?:src|data-src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)(?:\?[^"\']*)?)["\']', raw, re.I):
        u = html_lib.unescape(m.group(1))
        if u.startswith("//"):
            u = "https:" + u
        elif u.startswith("/"):
            u = urllib.parse.urljoin(page_url, u)
        if not u.startswith("https://") or u in seen_u or any(x in u.lower() for x in ("icon", "logo_footer", "sprite", "spacer", "1x1")):
            continue
        seen_u.add(u)
        out.append({"doc_id": ip_doc_id, "kind": "official_html", "kind_label": "官网展示图",
                    "label": f"{title_zh} · {source_name}", "image_url": u, "source_url": page_url, "source_name": source_name})
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------------------
# Gather & Contact Sheets
# ---------------------------------------------------------------------------
def _gather_target(spec: dict[str, Any], by_parent: dict[str, dict[str, str]], can_create_sub: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pid, zh, en = spec["doc_id"], spec["name_zh"], spec["name_en"]
    excl = [t.lower() for t in spec.get("exclude_tokens", [])]
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []

    for aid in spec.get("anilist_ids", []):
        ac, ach = _fetch_anilist_deep(pid, zh, en, aid, by_parent, can_create_sub)
        cands.extend(ac); chars.extend(ach)
    for jkind, jid in spec.get("jikan", []):
        jc, jch = _fetch_jikan(pid, zh, en, jkind, jid, by_parent, can_create_sub)
        cands.extend(jc); chars.extend(jch)
    for tq, max_s, per_ep in spec.get("tvmaze_queries", []):
        tc, tch = _fetch_tvmaze_episodes(pid, zh, en, tq, max_s, per_ep, by_parent, can_create_sub)
        cands.extend(tc); chars.extend(tch)
    if "steam_appids" in spec:
        cands.extend(_fetch_steam(pid, zh, spec["steam_appids"], limit=28))
    for term, ents, lim in spec.get("itunes_media", []):
        cands.extend(_fetch_itunes_media(pid, zh, term, ents, lim, artist_filter=spec.get("itunes_artist_filter", "")))
    for base_u, sq, sname in spec.get("shopify_stores", []):
        cands.extend(_fetch_shopify_search(pid, zh, base_u, sq, sname, limit=24))
    for mw in spec.get("mediawiki_wikis", []):
        cands.extend(_fetch_mediawiki_wiki(pid, zh, mw, limit=40))
    for gq, gtoks, glim in spec.get("google_books", []):
        cands.extend(_fetch_google_books(pid, zh, gq, gtoks, limit=glim))
    allow_logos = bool(spec.get("allow_logos", False))
    for cat in spec.get("commons_categories", []):
        cands.extend(_fetch_commons_category(pid, zh, cat, excl, limit=24, allow_logos=allow_logos))
    for cq, clim in spec.get("commons_search", []):
        cands.extend(_fetch_commons_search(pid, zh, cq, excl, limit=clim, allow_logos=allow_logos))
    for oq, otoks, olim in spec.get("openverse", []):
        cands.extend(_fetch_openverse(pid, zh, oq, otoks, excl, limit=olim))
    for aq, atoks, alim in spec.get("archive_org", []):
        cands.extend(_fetch_archive_org(pid, zh, aq, atoks, limit=alim))
    for ftags, ftoks, flim in spec.get("flickr_tags", []):
        cands.extend(_fetch_flickr_public(pid, zh, ftags, ftoks, excl, limit=flim))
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
    cell_w, cell_h, img_h = 260, 240, 186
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
                draw.text((x0 + 8, y0 + img_h + 1), f"[{item['cell_idx']}] {item['sha256'][:8]} {pid}"[:34], fill=(20, 20, 20), font=font)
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
            with ThreadPoolExecutor(max_workers=8) as pool:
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
                    "ip_doc_id": pid, "doc_id": doc_id, "kind": cand["kind"], "kind_label": cand["kind_label"],
                    "label": cand["label"], "work": spec["name_en"], "source_url": cand["source_url"],
                    "image_url": cand["image_url"], "source_name": cand["source_name"],
                    "width": w, "height": h, "sha256": digest, "pack_rel_path": rel_path,
                    "verification": "visual_match", "rights": "reference_only_unverified_reuse",
                })
                ip_counts[pid] = ip_counts.get(pid, 0) + 1
        print(f"[{pid}] done -> staged={ip_counts.get(pid, 0)} (base={base_counts.get(pid, 0)}, total={base_counts.get(pid, 0) + ip_counts.get(pid, 0)}/{spec['target']})", flush=True)
        for idx, r in enumerate(assets_out):
            r["cell_idx"] = idx
        STAGING_PATH.write_text(json.dumps({"assets": assets_out, "characters": list(chars_by_id.values())}, ensure_ascii=False, indent=2), encoding="utf-8")
        time.sleep(0.05)

    sheets = _render_contact_sheets(assets_out, only=only)
    return {"total_staged": len(assets_out), "characters_staged": len(chars_by_id), "ip_counts": ip_counts, "sheets_written": len(sheets)}


def status_report() -> dict[str, Any]:
    _, _, _, base_counts, _ = _load_snapshot_state()
    staged_counts: dict[str, int] = {}
    if STAGING_PATH.is_file():
        prev = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
        for r in prev.get("assets", []):
            staged_counts[r["ip_doc_id"]] = staged_counts.get(r["ip_doc_id"], 0) + 1
    rows, shortfalls, soft_shortfalls = [], [], []
    for t in TARGETS:
        pid = t["doc_id"]
        b, s = base_counts.get(pid, 0), staged_counts.get(pid, 0)
        proj = b + s
        gap = max(0, t["target"] - proj)
        rows.append({"doc_id": pid, "base": b, "staged": s, "projected": proj, "target": t["target"], "gap": gap, "soft": bool(t.get("soft_target"))})
        if gap > 0:
            (soft_shortfalls if t.get("soft_target") else shortfalls).append(pid)
    return {"hard_shortfalls": shortfalls, "soft_shortfalls": soft_shortfalls, "rows": rows}


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def apply_pack(discard_shas: list[str]) -> dict[str, Any]:
    if not STAGING_PATH.is_file():
        raise FileNotFoundError(f"Missing staging file: {STAGING_PATH}")
    docs_all, _, _, base_counts, _ = _load_snapshot_state()
    staging = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
    kept_assets: list[dict[str, Any]] = []
    for row in staging.get("assets", []):
        sha = row["sha256"]
        if any(sha.startswith(p) for p in discard_shas):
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

    PACK_DIR.mkdir(parents=True, exist_ok=True)
    (PACK_DIR / "scope.json").write_text(json.dumps({
        "pack_id": PACK_ID, "version": "2.0.0",
        "description": "Wave 1 major expansion: 31 celebrity/band/artist + 25 NCAA/sports/federation + 24 thin media_anime_game macros.",
        "entities": [{"doc_id": pid} for pid in counts],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for fn in ("macros.jsonl", "names.jsonl", "identity_aliases.jsonl", "asset_reassignments.jsonl", "asset_exclusions.jsonl"):
        _write_jsonl(PACK_DIR / fn, [])
    _write_jsonl(PACK_DIR / "characters.jsonl", kept_chars)
    _write_jsonl(PACK_DIR / "assets.jsonl", kept_assets)

    (PACK_DIR / "coverage.json").write_text(json.dumps({
        "pack_id": PACK_ID, "characters_count": len(kept_chars), "assets_count": len(kept_assets), "counts_by_ip": counts,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        f"# Wave 1 Major Expansion (`{PACK_ID}`, v2.0.0)\n\n",
        "> **离线随包原图**：本包所有参考图均已随仓库直接附带在 `images/` 目录中（单文件 `< 1.5 MB`），无需联网下载。\n\n",
        f"第一波扩充覆盖 80 个模板主档（31 名人/乐队/艺术家 + 25 NCAA 校队/足协 + 24 薄弱影视动漫游戏），新增 **{len(kept_chars)} 个**角色子条目，共挂载 **{len(kept_assets)} 张**参考图。\n\n",
        "| `ip_doc_id` | 名称 | 原有 `match` | 新增参考图 | 合计 | 目标 |\n|---|---|---:|---:|---:|---:|\n",
    ]
    for s in TARGETS:
        pid = s["doc_id"]
        b, add = base_counts.get(pid, 0), counts.get(pid, 0)
        lines.append(f"| `{pid}` | {s['name_zh']} | {b} | {add} | {b + add} | {s['target']} |\n")
    (PACK_DIR / "README.md").write_text("".join(lines), encoding="utf-8")

    return {"characters_kept": len(kept_chars), "assets_kept": len(kept_assets), "orphans_removed": removed_files, "counts": counts}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit-targets", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--only", default="", help="Comma-separated doc_ids")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--render-sheets", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--discard-shas-file", type=Path, default=None)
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
        shas: list[str] = []
        if args.discard_shas_file and args.discard_shas_file.is_file():
            shas = [tok.strip() for tok in re.split(r"[\s,]+", args.discard_shas_file.read_text(encoding="utf-8")) if len(tok.strip()) >= 8]
        print(json.dumps(apply_pack(shas), ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
