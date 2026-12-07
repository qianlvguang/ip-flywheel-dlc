#!/usr/bin/env python3
"""Build DLC 1.4 packs (`brand_visual_v1_4` and `media_anchors_v1_4`) with multi-source fetchers & visual audit.

Modes:
  --audit-targets   Verify all target doc_ids against store/docs.jsonl + server_docs_v1 and check submodule collisions.
  --probe           Test connectivity against V&A, The Met, Commons, WP blogs, Openverse, Shopify, iTunes, Kadokawa, Fandom, TVmaze.
  --fetch           Download multi-source candidates, verify raw bytes, and render 6x8 contact sheets.
  --apply           Filter out discarded sheet indices, purge orphan images, and emit final DLC 1.4 packs + READMEs.
"""
from __future__ import annotations

import argparse
import hashlib
import html as html_lib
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
CODING_ROOT = DLC_ROOT.parent
FLYWHEEL_ROOT = CODING_ROOT / "ip_flywheel"
STORE_DIR = FLYWHEEL_ROOT / "store"
SHEETS_DIR = STORE_DIR / "contact_sheets"

BRAND_PACK_DIR = DLC_ROOT / "packs" / "brand_visual_v1_4"
MEDIA_PACK_DIR = DLC_ROOT / "packs" / "media_anchors_v1_4"

STAGING_BRAND_PATH = DLC_ROOT / ".staging_brand_v1_4.json"
STAGING_MEDIA_PATH = DLC_ROOT / ".staging_media_v1_4.json"

USER_AGENT = "IPFlywheelDLC/1.4 (https://github.com/qianlvguang/ip-flywheel-dlc)"

# Round-1 bad brand SHA-256 prefixes to purge (storefronts, size charts, pure logos, wrong-brand items)
PURGE_BRAND_SHA_PREFIXES = {
    "84f4186c04292c56cd3b",  # generic loafers under gucci
    "dbd6f90faa6f4caddbc5",  # Chanel classic flap size guide infographic
    "9f889662bbd1a6a2cbff",  # Goyard 352 Rue Saint-Honore storefront
    "5339e6ba8895da8f6c58",  # Goyard 233 Rue Saint-Honore storefront
    "4894d84c7829515f64be",  # generic Scottish tartans under burberry
    "b67f538c19a7a736d8ce",  # Bottega Veneta store facade
    "c77068d6254f303f3a40",  # Dooney & Bourke bag under celine
    "4bf65db7e708489a88e5",  # Fendi pure SVG logo
    "76d33fdc5797d7c231ae",  # Fendi Seoul event lanyard pass
    "49e622dfefb50063047e",  # Cartier Paris storefront
    "1915cc5444705cfb7c63",  # Dior airport duty-free counter
}

# Round-1 polluted / off-topic media SHA-256 prefixes to purge
PURGE_MEDIA_SHA_PREFIXES = {
    "6948893434c7fb33f8fd",  # Minneapolis Rebel Loon
    "edfc426ee8fce26b3f69",  # Rebel Loon Stencil
    "2293c954469d101cc9e8",  # The Legend of Lord Ferraez
    "bc989014c1d9225154d7",  # webp saved as jpg
    "2699ffe986cbaf3e284a",  # webp saved as jpg
    "ed861737bece30c4a7d3",  # CounterStrike photo
    "4f23e1fe66a0cdea6c19",  # Manhattan protest photo
    "cc2ed82665eb0321f9a8",  # homemade cupcakes
    "f6433094dcefbac79e81",  # BilibiliWorld crowd booth
    "6c6de779f027a914dcec",  # BilibiliWorld crowd booth
    "4a3595bd619dcfe117bd",  # crowded expo booth
}

BAD_BRAND_TITLE_TOKENS = (
    "logo", "wordmark", "store", "boutique", "shop", "facade", "building",
    "street", "mall", "airport", "sign", "window", "flagship", "headquarters",
    "flag_of_", "map_of_", "location_map", "portrait", "crowd", "pass_",
    "lanyard", "size_guide", "sizes_and_dimensions", "chart", "infographic",
    "screenshot", "blank", "placeholder", "wikimedia", "wikipedia",
    "showroom", "interior", "exterior", "red_carpet", "runway_crowd",
)

BAD_MUSEUM_OBJECT_TYPES = (
    "print", "drawing", "photograph", "magazine", "poster", "fashion plate",
    "sketch", "watercolour", "watercolor", "illustration", "engraving",
    "lithograph", "catalogue", "book", "advertisement", "packaging box only",
)

# ---------------------------------------------------------------------------
# 18 Flagship Luxury / Fashion / Watch / Jewelry Brands (distinct from v1.3)
# ---------------------------------------------------------------------------
BRAND_TARGETS: list[dict[str, Any]] = [
    {
        "doc_id": "louisvuitton",
        "title_zh": "路易威登 Louis Vuitton",
        "title_en": "Louis Vuitton",
        "match_tokens": ["louis vuitton", "vuitton"],
        "commons_categories": ["Louis Vuitton bags", "Louis Vuitton luggage", "Louis Vuitton"],
        "commons_queries": ["Louis Vuitton bag", "Louis Vuitton trunk", "Louis Vuitton Speedy"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"],
        "wp_query": "Louis Vuitton",
        "openverse_query": "Louis Vuitton handbag bag",
    },
    {
        "doc_id": "gucci",
        "title_zh": "古驰 Gucci",
        "title_en": "Gucci",
        "match_tokens": ["gucci"],
        "commons_categories": ["Gucci bags", "Gucci clothing", "Gucci"],
        "commons_queries": ["Gucci handbag", "Gucci bag", "Gucci shoes"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"],
        "wp_query": "Gucci",
        "openverse_query": "Gucci handbag bag",
    },
    {
        "doc_id": "chanel",
        "title_zh": "香奈儿 Chanel",
        "title_en": "Chanel",
        "match_tokens": ["chanel", "coco chanel", "gabrielle chanel"],
        "commons_categories": ["Chanel handbags", "Chanel clothing", "Chanel No. 5"],
        "commons_queries": ["Chanel handbag", "Chanel suit", "Chanel perfume"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"],
        "wp_query": "Chanel",
        "openverse_query": "Chanel bag handbag",
    },
    {
        "doc_id": "hermes",
        "title_zh": "爱马仕 Hermès",
        "title_en": "Hermès",
        "match_tokens": ["hermes", "hermès"],
        "commons_categories": ["Hermès bags", "Hermès scarves", "Hermès"],
        "commons_queries": ["Hermes Birkin", "Hermes Kelly bag", "Hermes silk scarf"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"],
        "wp_query": "Hermes",
        "openverse_query": "Hermes Birkin Kelly bag",
    },
    {
        "doc_id": "prada",
        "title_zh": "普拉达 Prada",
        "title_en": "Prada",
        "match_tokens": ["prada"],
        "commons_categories": ["Prada", "Prada bags", "Prada clothing"],
        "commons_queries": ["Prada bag", "Prada handbag", "Prada shoes"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"],
        "wp_query": "Prada",
        "openverse_query": "Prada handbag bag",
    },
    {
        "doc_id": "dior",
        "title_zh": "迪奥 Dior",
        "title_en": "Dior",
        "match_tokens": ["dior", "christian dior"],
        "commons_categories": ["Christian Dior clothing", "Christian Dior bags", "Dior"],
        "commons_queries": ["Christian Dior dress", "Lady Dior bag", "Dior handbag"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"],
        "wp_query": "Dior",
        "openverse_query": "Christian Dior bag dress",
    },
    {
        "doc_id": "goyard",
        "title_zh": "高雅德 Goyard",
        "title_en": "Goyard",
        "match_tokens": ["goyard"],
        "commons_categories": ["Goyard"],
        "commons_queries": ["Goyard bag", "Goyard trunk"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"],
        "wp_query": "Goyard",
        "openverse_query": "Goyard tote bag",
    },
    {
        "doc_id": "balenciaga",
        "title_zh": "巴黎世家 Balenciaga",
        "title_en": "Balenciaga",
        "match_tokens": ["balenciaga", "cristobal balenciaga", "cristóbal balenciaga"],
        "commons_categories": ["Balenciaga", "Cristóbal Balenciaga"],
        "commons_queries": ["Balenciaga dress", "Balenciaga shoes", "Balenciaga bag"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"],
        "wp_query": "Balenciaga",
        "openverse_query": "Balenciaga bag dress",
    },
    {
        "doc_id": "burberry",
        "title_zh": "博柏利 Burberry",
        "title_en": "Burberry",
        "match_tokens": ["burberry"],
        "commons_categories": ["Burberry", "Burberry clothing"],
        "commons_queries": ["Burberry trench coat", "Burberry bag", "Burberry scarf"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com"],
        "wp_query": "Burberry",
        "openverse_query": "Burberry trench coat bag",
    },
    {
        "doc_id": "bottega_veneta",
        "title_zh": "葆蝶家 Bottega Veneta",
        "title_en": "Bottega Veneta",
        "match_tokens": ["bottega veneta", "bottega"],
        "commons_categories": ["Bottega Veneta"],
        "commons_queries": ["Bottega Veneta bag", "Bottega Veneta"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"],
        "wp_query": "Bottega Veneta",
        "openverse_query": "Bottega Veneta bag",
    },
    {
        "doc_id": "celine",
        "title_zh": "思琳 Celine",
        "title_en": "Celine",
        "match_tokens": ["celine", "céline"],
        "commons_categories": ["Celine (brand)"],
        "commons_queries": ["Celine handbag", "Celine bag"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"],
        "wp_query": "Celine bag",
        "openverse_query": "Celine handbag bag",
    },
    {
        "doc_id": "fendi",
        "title_zh": "芬迪 Fendi",
        "title_en": "Fendi",
        "match_tokens": ["fendi"],
        "commons_categories": ["Fendi"],
        "commons_queries": ["Fendi bag", "Fendi Baguette"],
        "wp_sites": ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"],
        "wp_query": "Fendi",
        "openverse_query": "Fendi handbag bag",
    },
    {
        "doc_id": "rolex",
        "title_zh": "劳力士 Rolex",
        "title_en": "Rolex",
        "match_tokens": ["rolex"],
        "commons_categories": ["Rolex watches", "Rolex Submariner", "Rolex Datejust", "Rolex Daytona", "Rolex GMT-Master"],
        "commons_queries": ["Rolex Submariner", "Rolex Datejust", "Rolex Daytona"],
        "wp_sites": ["monochrome-watches.com", "www.fratellowatches.com", "watchesbysjx.com", "deployant.com"],
        "wp_query": "Rolex",
        "openverse_query": "Rolex wristwatch",
    },
    {
        "doc_id": "omega",
        "title_zh": "欧米茄 Omega",
        "title_en": "Omega",
        "match_tokens": ["omega"],
        "commons_categories": ["Omega watches", "Omega Speedmaster", "Omega Seamaster"],
        "commons_queries": ["Omega Speedmaster", "Omega Seamaster", "Omega wristwatch"],
        "wp_sites": ["monochrome-watches.com", "www.fratellowatches.com", "watchesbysjx.com", "deployant.com"],
        "wp_query": "Omega watch",
        "openverse_query": "Omega Speedmaster watch",
    },
    {
        "doc_id": "patek_philippe",
        "title_zh": "百达翡丽 Patek Philippe",
        "title_en": "Patek Philippe",
        "match_tokens": ["patek philippe", "patek"],
        "commons_categories": ["Patek Philippe watches", "Patek Philippe"],
        "commons_queries": ["Patek Philippe watch", "Patek Philippe Nautilus", "Patek Philippe Calatrava"],
        "wp_sites": ["monochrome-watches.com", "www.fratellowatches.com", "watchesbysjx.com", "deployant.com"],
        "wp_query": "Patek Philippe",
        "openverse_query": "Patek Philippe watch",
    },
    {
        "doc_id": "audemars_piguet",
        "title_zh": "爱彼 Audemars Piguet",
        "title_en": "Audemars Piguet",
        "match_tokens": ["audemars piguet", "royal oak"],
        "commons_categories": ["Audemars Piguet"],
        "commons_queries": ["Audemars Piguet Royal Oak", "Audemars Piguet watch"],
        "wp_sites": ["monochrome-watches.com", "www.fratellowatches.com", "watchesbysjx.com", "deployant.com"],
        "wp_query": "Audemars Piguet",
        "openverse_query": "Audemars Piguet watch",
    },
    {
        "doc_id": "cartier",
        "title_zh": "卡地亚 Cartier",
        "title_en": "Cartier",
        "match_tokens": ["cartier"],
        "commons_categories": ["Cartier watches", "Cartier jewelry", "Cartier"],
        "commons_queries": ["Cartier watch", "Cartier bracelet", "Cartier ring"],
        "wp_sites": ["monochrome-watches.com", "www.fratellowatches.com", "watchesbysjx.com", "deployant.com"],
        "wp_query": "Cartier watch",
        "openverse_query": "Cartier watch jewelry",
    },
    {
        "doc_id": "tiffany_co",
        "title_zh": "蒂芙尼 Tiffany & Co.",
        "title_en": "Tiffany & Co.",
        "match_tokens": ["tiffany"],
        "commons_categories": ["Tiffany & Co. jewelry", "Tiffany & Co. silver", "Tiffany & Co. objects"],
        "commons_queries": ["Tiffany ring", "Tiffany necklace", "Tiffany blue box"],
        "wp_sites": ["www.fratellowatches.com", "monochrome-watches.com", "www.purseblog.com"],
        "wp_query": "Tiffany",
        "openverse_query": "Tiffany jewelry ring",
    },
]

# ---------------------------------------------------------------------------
# Media Anchors v1.4:
#   A) Zero-image cleanup + 5-11 gap IPs (target >= 6 each, min >= 4)
#   B) 28 Structured faction / symbol_element submodules (0 at zero)
# ---------------------------------------------------------------------------
MEDIA_CLEANUP_TARGETS: list[dict[str, Any]] = [
    {"ip_doc_id": "line_friends", "title_zh": "Line Friends（布朗熊）", "title_en": "Line Friends"},
    {"ip_doc_id": "gloomy_bear", "title_zh": "暴力熊 Gloomy Bear", "title_en": "Gloomy Bear"},
    {"ip_doc_id": "badcutebunny", "title_zh": "Bad Cute Bunny（兔耳/Bad Bunny 心形标识）", "title_en": "Bad Cute Bunny"},
    {"ip_doc_id": "pandorobo", "title_zh": "面包小偷 Pan Dorobo", "title_en": "Pan Dorobo"},
    {"ip_doc_id": "tears_of_themis", "title_zh": "未定事件簿", "title_en": "Tears of Themis"},
    {"ip_doc_id": "spirit", "title_zh": "小马王", "title_en": "Spirit: Stallion of the Cimarron"},
    {"ip_doc_id": "legorelated", "title_zh": "乐高 LEGO", "title_en": "LEGO"},
]

MEDIA_ANCHOR_SUBMODULES: list[dict[str, Any]] = [
    {
        "ip_doc_id": "naruto", "doc_id": "naruto__konoha_emblem", "submodule_type": "symbol_element",
        "name_zh": "木叶隐村徽章", "name_en": "Konohagakure Leaf Emblem",
        "aliases": ["木叶村护额标志", "Konoha symbol", "Hidden Leaf emblem"],
        "summary_text": "《火影忍者》木叶隐村标志性螺旋叶片纹章，常见于忍者护额、村旗与建筑浮雕。",
        "work": "Naruto", "source_url": "https://commons.wikimedia.org/wiki/Category:Naruto",
        "commons_queries": ["Konohagakure symbol"],
    },
    {
        "ip_doc_id": "naruto", "doc_id": "naruto__akatsuki_cloud", "submodule_type": "faction",
        "name_zh": "晓组织（红云纹样）", "name_en": "Akatsuki Red Cloud",
        "aliases": ["晓组织", "Akatsuki", "红云黑袍"],
        "summary_text": "《火影忍者》叛忍组织“晓”及其标志性黑底红云纹样与护额划痕元素。",
        "work": "Naruto", "source_url": "https://commons.wikimedia.org/wiki/Category:Naruto",
        "commons_queries": ["Akatsuki cloud symbol"],
        "fandom": ("https://naruto.fandom.com/api.php", ["Akatsuki", "Akatsuki cloak"]),
    },
    {
        "ip_doc_id": "naruto", "doc_id": "naruto__uchiha_crest", "submodule_type": "symbol_element",
        "name_zh": "宇智波一族团扇徽章", "name_en": "Uchiha Clan Crest",
        "aliases": ["宇智波团扇", "Uchiha fan symbol"],
        "summary_text": "《火影忍者》宇智波一族红白团扇族徽，象征操控火焰之力。",
        "work": "Naruto", "source_url": "https://commons.wikimedia.org/wiki/Category:Naruto",
        "commons_queries": ["Uchiha clan symbol"],
    },
    {
        "ip_doc_id": "one_piece", "doc_id": "one_piece__straw_hat_jolly_roger", "submodule_type": "faction",
        "name_zh": "草帽海贼团（骷髅旗）", "name_en": "Straw Hat Pirates Jolly Roger",
        "aliases": ["草帽一伙", "草帽海贼旗", "Straw Hat Jolly Roger"],
        "summary_text": "《航海王》草帽海贼团标志性海贼旗，佩戴草帽与交叉骨头的骷髅纹章。",
        "work": "One Piece", "source_url": "https://onepiece.fandom.com/wiki/Jolly_Roger",
        "commons_queries": ["Straw Hat Pirates Jolly Roger"],
        "fandom": ("https://onepiece.fandom.com/api.php", ["Straw Hat Pirates Jolly Roger"]),
    },
    {
        "ip_doc_id": "one_piece", "doc_id": "one_piece__marine_emblem", "submodule_type": "faction",
        "name_zh": "海军本部（正义海鸥徽章）", "name_en": "Marines Seagull Emblem",
        "aliases": ["海军本部", "Marine emblem One Piece"],
        "summary_text": "《航海王》世界政府海军本部海鸥翅膀徽章与“正义”披风视觉元素。",
        "work": "One Piece", "source_url": "https://onepiece.fandom.com/wiki/Marines",
        "fandom": ("https://onepiece.fandom.com/api.php", ["Marines Infobox", "Marine symbol", "Marines Flag"]),
    },
    {
        "ip_doc_id": "attack_on_titan", "doc_id": "attack_on_titan__survey_corps", "submodule_type": "faction",
        "name_zh": "调查兵团（自由之翼）", "name_en": "Survey Corps Wings of Freedom",
        "aliases": ["自由之翼", "调查兵团纹章", "Wings of Freedom"],
        "summary_text": "《进击的巨人》调查兵团徽章，蓝白交叠羽翼构成“自由之翼”盾徽。",
        "work": "Attack on Titan", "source_url": "https://attackontitan.fandom.com/wiki/Scout_Regiment",
        "commons_queries": ["Wings of Freedom Attack on Titan"],
        "fandom": ("https://attackontitan.fandom.com/api.php", ["Scout Regiment emblem", "Wings of Freedom"]),
    },
    {
        "ip_doc_id": "attack_on_titan", "doc_id": "attack_on_titan__garrison_regiment", "submodule_type": "faction",
        "name_zh": "驻屯兵团（双玫瑰徽章）", "name_en": "Garrison Regiment Rose Crest",
        "aliases": ["驻屯兵团", "驻扎兵团"],
        "summary_text": "《进击的巨人》驻屯兵团盾徽，以红白交织的双玫瑰为核心意象。",
        "work": "Attack on Titan", "source_url": "https://attackontitan.fandom.com/wiki/Garrison",
        "fandom": ("https://attackontitan.fandom.com/api.php", ["Garrison emblem", "Garrison Regiment", "Stationary Guard"]),
    },
    {
        "ip_doc_id": "harrypotter", "doc_id": "harrypotter__hogwarts_crest", "submodule_type": "faction",
        "name_zh": "霍格沃茨四学院校徽", "name_en": "Hogwarts School Crest",
        "aliases": ["霍格沃茨校徽", "四学院徽章", "Gryffindor Slytherin"],
        "summary_text": "《哈利·波特》霍格沃茨魔法学校盾形校徽，汇聚格兰芬多狮、斯莱特林蛇、拉文克劳鹰与赫奇帕奇獾。",
        "work": "Harry Potter", "source_url": "https://commons.wikimedia.org/wiki/Category:Harry_Potter",
        "commons_queries": ["Hogwarts crest"],
    },
    {
        "ip_doc_id": "harrypotter", "doc_id": "harrypotter__deathly_hallows", "submodule_type": "symbol_element",
        "name_zh": "死亡圣器符号", "name_en": "Deathly Hallows Symbol",
        "aliases": ["死亡圣器", "Deathly Hallows"],
        "summary_text": "《哈利·波特》死亡圣器几何符号：三角形（隐形衣）、内切圆（复活石）与中垂线（老魔杖）。",
        "work": "Harry Potter", "source_url": "https://commons.wikimedia.org/wiki/Category:Harry_Potter",
        "commons_queries": ["Deathly Hallows symbol"],
    },
    {
        "ip_doc_id": "star_wars", "doc_id": "star_wars__rebel_alliance", "submodule_type": "faction",
        "name_zh": "义军同盟（星鸟徽章）", "name_en": "Rebel Alliance Starbird",
        "aliases": ["义军同盟", "反抗军徽章", "Rebel Starbird"],
        "summary_text": "《星球大战》义军同盟标志性三叉星鸟徽章，常见于飞行员头盔与战机涂装。",
        "work": "Star Wars", "source_url": "https://starwars.fandom.com/wiki/Alliance_Starbird",
        "commons_queries": ["Rebel Alliance logo", "Alliance Starbird"],
        "fandom": ("https://starwars.fandom.com/api.php", ["Alliance Starbird", "Rebel Alliance emblem"]),
    },
    {
        "ip_doc_id": "star_wars", "doc_id": "star_wars__galactic_empire", "submodule_type": "faction",
        "name_zh": "银河帝国（六辐齿轮徽章）", "name_en": "Galactic Empire Crest",
        "aliases": ["银河帝国", "帝国徽章", "Imperial Crest"],
        "summary_text": "《星球大战》银河帝国六辐对称几何齿轮徽章。",
        "work": "Star Wars", "source_url": "https://commons.wikimedia.org/wiki/Category:Star_Wars_symbols",
        "commons_queries": ["Galactic Empire symbol"],
    },
    {
        "ip_doc_id": "star_wars", "doc_id": "star_wars__jedi_order", "submodule_type": "faction",
        "name_zh": "绝地武士团徽章", "name_en": "Jedi Order Emblem",
        "aliases": ["绝地武士团", "Jedi crest"],
        "summary_text": "《星球大战》绝地武士团展翼与光束几何徽章。",
        "work": "Star Wars", "source_url": "https://starwars.fandom.com/wiki/Jedi_Order",
        "commons_queries": ["Jedi Order symbol"],
        "fandom": ("https://starwars.fandom.com/api.php", ["Jedi Order symbol", "Jedi crest"]),
    },
    {
        "ip_doc_id": "zelda", "doc_id": "zelda__triforce_royal_crest", "submodule_type": "symbol_element",
        "name_zh": "三角力量与海拉鲁王室徽章", "name_en": "Triforce & Hylian Royal Crest",
        "aliases": ["三角力量", "Triforce", "Hylian Crest"],
        "summary_text": "《塞尔达传说》核心圣物金色三角力量（力量/智慧/勇气）及海拉鲁王室飞翼纹章。",
        "work": "The Legend of Zelda", "source_url": "https://commons.wikimedia.org/wiki/Category:The_Legend_of_Zelda",
        "commons_queries": ["Triforce Zelda"],
    },
    {
        "ip_doc_id": "zelda", "doc_id": "zelda__master_sword_hylian_shield", "submodule_type": "symbol_element",
        "name_zh": "大师之剑与海利亚盾", "name_en": "Master Sword & Hylian Shield",
        "aliases": ["大师之剑", "海利亚盾", "Master Sword"],
        "summary_text": "《塞尔达传说》林克标志性武器大师之剑（蓝紫翼形剑格）与海利亚盾。",
        "work": "The Legend of Zelda", "source_url": "https://commons.wikimedia.org/wiki/Category:The_Legend_of_Zelda",
        "commons_queries": ["Master Sword Zelda"],
    },
    {
        "ip_doc_id": "evangelion", "doc_id": "evangelion__nerv_emblem", "submodule_type": "faction",
        "name_zh": "NERV 组织（半叶徽章）", "name_en": "NERV Emblem",
        "aliases": ["NERV", "特务机关NERV"],
        "summary_text": "《新世纪福音战士》特务机关 NERV 标志性半片无花果叶与标语徽章。",
        "work": "Neon Genesis Evangelion", "source_url": "https://commons.wikimedia.org/wiki/Category:Neon_Genesis_Evangelion",
        "commons_queries": ["NERV logo Evangelion"],
    },
    {
        "ip_doc_id": "evangelion", "doc_id": "evangelion__seele_emblem", "submodule_type": "faction",
        "name_zh": "SEELE（七目之蛇徽章）", "name_en": "SEELE Seven-Eyed Emblem",
        "aliases": ["SEELE", "七只眼徽章"],
        "summary_text": "《新世纪福音战士》秘密结社 SEELE 七只眼睛倒三角纹章。",
        "work": "Neon Genesis Evangelion", "source_url": "https://evangelion.fandom.com/wiki/Seele",
        "fandom": ("https://evangelion.fandom.com/api.php", ["Seele logo", "Seele emblem", "Seele monolith"]),
    },
    {
        "ip_doc_id": "dragonball", "doc_id": "dragonball__four_star_ball", "submodule_type": "symbol_element",
        "name_zh": "四星龙珠与龟仙流徽记", "name_en": "Four-Star Dragon Ball & Kame Kanji",
        "aliases": ["四星龙珠", "龟字徽记", "Dragon Ball"],
        "summary_text": "《七龙珠》标志性橙色透明四星龙珠及孙悟空道服上的“龟”字圆形徽记。",
        "work": "Dragon Ball", "source_url": "https://dragonball.fandom.com/wiki/Dragon_Ball_(object)",
        "fandom": ("https://dragonball.fandom.com/api.php", ["Four-Star Dragon Ball", "Kame symbol", "Dragon Ball"]),
    },
    {
        "ip_doc_id": "pokemon", "doc_id": "pokemon__pokeball_system", "submodule_type": "symbol_element",
        "name_zh": "精灵球与属性徽章体系", "name_en": "Poké Ball & Type Badges",
        "aliases": ["精灵球", "宝贝球", "Poké Ball"],
        "summary_text": "《宝可梦》上红下白中黑环按钮精灵球及大师球、道馆徽章视觉体系。",
        "work": "Pokémon", "source_url": "https://commons.wikimedia.org/wiki/Category:Pok%C3%A9_Balls",
        "commons_queries": ["Pokeball"],
    },
    {
        "ip_doc_id": "super_mario", "doc_id": "super_mario__powerup_icons", "submodule_type": "symbol_element",
        "name_zh": "超级蘑菇、问号砖与无敌星", "name_en": "Super Mushroom, Question Block & Star",
        "aliases": ["超级蘑菇", "问号砖块", "Super Star"],
        "summary_text": "《超级马力欧》核心道具视觉元素：红白圆点超级蘑菇、金色问号砖块与无敌星。",
        "work": "Super Mario", "source_url": "https://www.mariowiki.com/Super_Mushroom",
        "commons_queries": ["Novosel mushroom"],
        "fandom": ("https://www.mariowiki.com/api.php", ["Super Mushroom", "Question Block", "Super Star"]),
    },
    {
        "ip_doc_id": "batman", "doc_id": "batman__bat_signal_emblem", "submodule_type": "symbol_element",
        "name_zh": "蝙蝠徽章与蝙蝠灯", "name_en": "Bat Emblem & Bat-Signal",
        "aliases": ["蝙蝠标志", "蝙蝠灯", "Bat-Signal"],
        "summary_text": "《蝙蝠侠》黑色剪影蝙蝠徽章与高谭市夜空蝙蝠探照灯视觉元素。",
        "work": "Batman", "source_url": "https://commons.wikimedia.org/wiki/Category:Batman",
        "commons_queries": ["Batman emblem symbol"],
    },
    {
        "ip_doc_id": "superman", "doc_id": "superman__s_shield", "submodule_type": "symbol_element",
        "name_zh": "超人 S 盾形徽章", "name_en": "Superman S-Shield",
        "aliases": ["超人S标志", "House of El crest"],
        "summary_text": "《超人》红黄钻石五边形“S”胸徽（艾尔家族希望之徽）。",
        "work": "Superman", "source_url": "https://commons.wikimedia.org/wiki/Category:Superman",
        "commons_queries": ["Superman S shield symbol"],
    },
    {
        "ip_doc_id": "avengers", "doc_id": "avengers__a_emblem", "submodule_type": "faction",
        "name_zh": "复仇者联盟 A 字徽章", "name_en": "Avengers A-Emblem",
        "aliases": ["复仇者联盟标志", "Avengers A"],
        "summary_text": "《复仇者联盟》带斜向箭头与圆环的金属质感“A”字组织徽章。",
        "work": "Avengers", "source_url": "https://commons.wikimedia.org/wiki/Category:The_Avengers_(2012_film)",
        "commons_queries": ["Avengers A logo"],
    },
    {
        "ip_doc_id": "marvel", "doc_id": "marvel__shield_hydra", "submodule_type": "faction",
        "name_zh": "神盾局与九头蛇徽章", "name_en": "S.H.I.E.L.D. & Hydra Emblems",
        "aliases": ["神盾局", "九头蛇", "SHIELD eagle"],
        "summary_text": "《漫威》神盾局银鹰圆徽与九头蛇骷髅触手徽章。",
        "work": "Marvel", "source_url": "https://marvel.fandom.com/wiki/S.H.I.E.L.D.",
        "fandom": ("https://marvel.fandom.com/api.php", ["S.H.I.E.L.D. emblem", "Hydra logo"]),
    },
    {
        "ip_doc_id": "gundam", "doc_id": "gundam__efsf_zeon_emblems", "submodule_type": "faction",
        "name_zh": "地球联邦与吉翁公国徽章", "name_en": "Earth Federation & Zeon Emblems",
        "aliases": ["地球联邦", "吉翁公国", "Zeon emblem", "V-Fin"],
        "summary_text": "《机动战士高达》宇宙世纪两大阵营徽章（地球联邦十字星盾与吉翁公国狮鹫纹章）及高达 V 字天线特征。",
        "work": "Mobile Suit Gundam", "source_url": "https://commons.wikimedia.org/wiki/Category:Gundam",
        "commons_queries": ["Gundam statue Odaiba"],
        "fandom": ("https://gundam.fandom.com/api.php", ["Principality of Zeon emblem", "Earth Federation emblem"]),
    },
    {
        "ip_doc_id": "genshin_impact", "doc_id": "genshin_impact__seven_elements", "submodule_type": "symbol_element",
        "name_zh": "七大元素神之眼徽记", "name_en": "Seven Elements & Vision Symbols",
        "aliases": ["神之眼", "七元素标志", "Genshin elements"],
        "summary_text": "《原神》提瓦特七大元素（风、岩、雷、草、水、火、冰）对称几何图腾与神之眼金属镶框。",
        "work": "Genshin Impact", "source_url": "https://genshin-impact.fandom.com/wiki/Elements",
        "fandom": ("https://genshin-impact.fandom.com/api.php", ["Element Anemo", "Element Geo", "Element Electro", "Element Pyro", "Element Hydro"]),
    },
    {
        "ip_doc_id": "lord_of_the_rings", "doc_id": "lord_of_the_rings__one_ring", "submodule_type": "symbol_element",
        "name_zh": "至尊魔戒与白树徽章", "name_en": "The One Ring & White Tree of Gondor",
        "aliases": ["至尊魔戒", "刚铎白树", "One Ring"],
        "summary_text": "《指环王》刻有黑语铭文的金色至尊魔戒，以及刚铎七星白树王徽。",
        "work": "The Lord of the Rings", "source_url": "https://commons.wikimedia.org/wiki/Category:The_Lord_of_the_Rings",
        "commons_queries": ["One Ring inscription"],
    },
    {
        "ip_doc_id": "game_of_thrones", "doc_id": "game_of_thrones__great_houses", "submodule_type": "faction",
        "name_zh": "维斯特洛大家族家徽与铁王座", "name_en": "Great Houses Sigils & Iron Throne",
        "aliases": ["史塔克冰原狼", "坦格利安三头龙", "铁王座"],
        "summary_text": "《权力的游戏》史塔克奔狼、坦格利安三头火龙、兰尼斯特金狮家徽及千剑铸就的铁王座。",
        "work": "Game of Thrones", "source_url": "https://commons.wikimedia.org/wiki/Category:Game_of_Thrones",
        "commons_queries": ["Game of Thrones Iron Throne"],
    },
    {
        "ip_doc_id": "warhammer", "doc_id": "warhammer__aquila_chaos_star", "submodule_type": "faction",
        "name_zh": "帝国双头鹰与混沌八芒星", "name_en": "Imperial Aquila & Chaos Star",
        "aliases": ["双头鹰", "混沌八芒星", "Warhammer 40K"],
        "summary_text": "《战锤》人类帝国双头鹰 Aquila 纹章与混沌势力八向箭头星徽。",
        "work": "Warhammer", "source_url": "https://commons.wikimedia.org/wiki/Category:Warhammer",
        "commons_queries": ["Warhammer 40000 miniature", "Chaos Star symbol"],
    },
]


def _load_all_docs() -> dict[str, dict[str, Any]]:
    docs: dict[str, dict[str, Any]] = {}
    for p in (STORE_DIR / "docs.jsonl", DLC_ROOT / "packs" / "server_docs_v1" / "dlc_docs.jsonl"):
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            docs[row["doc_id"]] = row
    return docs


def _load_existing_submodule_ids() -> set[str]:
    ids: set[str] = set()
    for p in (
        STORE_DIR / "docs.jsonl",
        DLC_ROOT / "packs" / "scoped_ips_v1_2" / "characters.jsonl",
        DLC_ROOT / "packs" / "media_depth_v1_3" / "characters.jsonl",
    ):
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                ids.add(json.loads(line)["doc_id"])
    return ids


def audit_targets() -> dict[str, Any]:
    docs = _load_all_docs()
    existing_sub_ids = _load_existing_submodule_ids()

    v13_brands = set()
    v13_assets_path = DLC_ROOT / "packs" / "brand_visual_v1_3" / "assets.jsonl"
    if v13_assets_path.is_file():
        for line in v13_assets_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                v13_brands.add(json.loads(line)["ip_doc_id"])

    missing_parents: list[str] = []
    category_mismatches: list[str] = []
    brand_overlaps: list[str] = []
    doc_id_collisions: list[str] = []

    for b in BRAND_TARGETS:
        did = b["doc_id"]
        d = docs.get(did)
        if not d:
            missing_parents.append(did)
        elif d.get("doc_level") != "macro" or d.get("category_type") != "brand_trademark":
            category_mismatches.append(f"{did}:{d.get('doc_level')}/{d.get('category_type')}")
        if did in v13_brands:
            brand_overlaps.append(did)

    for m in MEDIA_CLEANUP_TARGETS:
        did = m["ip_doc_id"]
        d = docs.get(did)
        if not d:
            missing_parents.append(did)
        elif d.get("doc_level") != "macro" or d.get("category_type") != "media_anime_game":
            category_mismatches.append(f"{did}:{d.get('doc_level')}/{d.get('category_type')}")

    for s in MEDIA_ANCHOR_SUBMODULES:
        pid = s["ip_doc_id"]
        sid = s["doc_id"]
        d = docs.get(pid)
        if not d:
            missing_parents.append(pid)
        elif d.get("doc_level") != "macro" or d.get("category_type") != "media_anime_game":
            category_mismatches.append(f"{pid}:{d.get('doc_level')}/{d.get('category_type')}")
        if not sid.startswith(f"{pid}__"):
            category_mismatches.append(f"bad_prefix:{sid}")
        if sid in existing_sub_ids:
            doc_id_collisions.append(sid)

    return {
        "brand_targets_count": len(BRAND_TARGETS),
        "media_cleanup_targets_count": len(MEDIA_CLEANUP_TARGETS),
        "media_anchor_submodules_count": len(MEDIA_ANCHOR_SUBMODULES),
        "missing_parents": sorted(set(missing_parents)),
        "missing_parents_count": len(set(missing_parents)),
        "category_mismatches": category_mismatches,
        "brand_overlaps_v13": brand_overlaps,
        "doc_id_collisions": doc_id_collisions,
        "doc_id_collisions_count": len(doc_id_collisions),
    }


# ---------------------------------------------------------------------------
# HTTP & Image Helpers
# ---------------------------------------------------------------------------
def _http_get_bytes(url: str, timeout: int = 20, headers: dict[str, str] | None = None) -> bytes:
    hdrs = {"User-Agent": USER_AGENT, **(headers or {})}
    for attempt in range(3):
        req = urllib.request.Request(url, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
    raise RuntimeError(f"Failed to fetch {url}")


def _http_get_json(url: str, timeout: int = 20, headers: dict[str, str] | None = None) -> Any:
    return json.loads(_http_get_bytes(url, timeout=timeout, headers=headers).decode("utf-8", errors="replace"))


def _download_to_pack(
    image_url: str,
    pack_dir: Path,
    ip_doc_id: str,
    min_dim: int = 240,
    min_ratio: float = 0.42,
    max_ratio: float = 2.4,
) -> tuple[str, str, int, int] | None:
    try:
        raw = _http_get_bytes(image_url, timeout=22)
    except Exception:
        return None
    if len(raw) < 4096:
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
    ratio = w / max(h, 1)
    if ratio < min_ratio or ratio > max_ratio:
        return None
    ext_map = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
    ext = ext_map.get(im.format or "")
    if not ext:
        return None

    digest = hashlib.sha256(raw).hexdigest()
    rel_path = f"images/{ip_doc_id}/{digest[:20]}.{ext}"
    out_path = pack_dir / rel_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(raw)
    return digest, rel_path, int(w), int(h)


# ---------------------------------------------------------------------------
# Brand 4-Tier Multi-Source Candidate Generators
# ---------------------------------------------------------------------------
def _search_vam(brand: dict[str, Any], limit: int = 18) -> list[dict[str, Any]]:
    q = urllib.parse.quote_plus(brand["title_en"].replace("Hermès", "Hermes"))
    url = f"https://api.vam.ac.uk/v2/objects/search?q={q}&images_exist=1&page_size=45"
    try:
        data = _http_get_json(url)
    except Exception:
        return []
    tokens = brand["match_tokens"]
    out: list[dict[str, Any]] = []
    for rec in data.get("records") or []:
        img_id = rec.get("_primaryImageId")
        sys_no = rec.get("systemNumber")
        if not img_id or not sys_no:
            continue
        title = (rec.get("_primaryTitle") or "").strip()
        maker = ((rec.get("_primaryMaker") or {}).get("name") or "").strip()
        obj_type = (rec.get("objectType") or "").strip()
        hay = f"{title} {maker}".lower()
        if not any(t in hay for t in tokens):
            continue
        if any(bad in obj_type.lower() for bad in BAD_MUSEUM_OBJECT_TYPES):
            continue
        out.append({
            "title": title or obj_type or brand["title_en"],
            "image_url": f"https://framemark.vam.ac.uk/collections/{img_id}/full/!1000,1000/0/default.jpg",
            "source_url": f"https://collections.vam.ac.uk/item/{sys_no}/",
            "source_name": "V&A Museum",
            "kind": "product",
            "kind_label": "博物馆实体馆藏",
        })
        if len(out) >= limit:
            break
    return out


def _search_met(brand: dict[str, Any], limit: int = 16) -> list[dict[str, Any]]:
    q = urllib.parse.quote_plus(brand["title_en"].replace("Hermès", "Hermes"))
    url = f"https://collectionapi.metmuseum.org/public/collection/v1/search?hasImages=true&q={q}"
    try:
        data = _http_get_json(url)
    except Exception:
        return []
    oids = (data.get("objectIDs") or [])[:28]
    tokens = brand["match_tokens"]
    out: list[dict[str, Any]] = []
    for oid in oids:
        try:
            obj = _http_get_json(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}", timeout=12)
        except Exception:
            continue
        img = obj.get("primaryImageSmall") or obj.get("primaryImage") or ""
        if not img.startswith("https://"):
            continue
        title = (obj.get("title") or "").strip()
        artist = (obj.get("artistDisplayName") or "").strip()
        obj_name = (obj.get("objectName") or "").strip()
        hay = f"{title} {artist} {obj.get('creditLine', '')}".lower()
        if not any(t in hay for t in tokens):
            continue
        if any(bad in obj_name.lower() for bad in BAD_MUSEUM_OBJECT_TYPES):
            continue
        out.append({
            "title": title or obj_name or brand["title_en"],
            "image_url": img,
            "source_url": obj.get("objectURL") or f"https://www.metmuseum.org/art/collection/search/{oid}",
            "source_name": "The Met Museum",
            "kind": "archive",
            "kind_label": "大都会馆藏实体",
        })
        if len(out) >= limit:
            break
        time.sleep(0.05)
    return out


def _parse_commons_pages(pages: dict[str, Any], bad_tokens: tuple[str, ...]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for p in sorted(pages.values(), key=lambda x: x.get("index", 999)):
        title = p.get("title", "")
        low = title.lower().replace(" ", "_")
        if low.endswith(".svg") or any(tok in low for tok in bad_tokens):
            continue
        infos = p.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        thumb_url = info.get("thumburl") or info.get("url")
        orig_url = info.get("url") or thumb_url
        if not thumb_url or not thumb_url.startswith("https://"):
            continue
        w = info.get("thumbwidth") or info.get("width") or 0
        h = info.get("thumbheight") or info.get("height") or 0
        if w < 240 or h < 240:
            continue
        ratio = w / max(h, 1)
        if ratio < 0.42 or ratio > 2.4:
            continue
        results.append({
            "title": title.replace("File:", ""),
            "image_url": thumb_url,
            "source_url": info.get("descriptionurl") or orig_url,
            "source_name": "Wikimedia Commons",
        })
    return results


def _search_commons_category(category: str, limit: int = 24, bad_tokens: tuple[str, ...] = BAD_BRAND_TITLE_TOKENS) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "generator": "categorymembers",
        "gcmtitle": f"Category:{category}",
        "gcmtype": "file",
        "gcmlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime",
        "iiurlwidth": "960",
    })
    try:
        data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{params}")
    except Exception:
        return []
    return _parse_commons_pages((data.get("query") or {}).get("pages") or {}, bad_tokens)


def _search_commons_query(query: str, limit: int = 12, allow_svg: bool = False, bad_tokens: tuple[str, ...] = BAD_BRAND_TITLE_TOKENS) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": f"{query} filetype:bitmap|drawing" if allow_svg else f"{query} filetype:bitmap",
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime",
        "iiurlwidth": "960",
    })
    try:
        data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{params}")
    except Exception:
        return []
    pages = (data.get("query") or {}).get("pages") or {}
    if allow_svg:
        # allow svg-rendered pngs for media emblems
        out = []
        for p in sorted(pages.values(), key=lambda x: x.get("index", 999)):
            title = p.get("title", "")
            low = title.lower().replace(" ", "_")
            if any(tok in low for tok in ("flag_of_", "map_of_", "signature", "commons-logo", "wikipedia")):
                continue
            infos = p.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            thumb_url = info.get("thumburl") or info.get("url")
            if not thumb_url or not thumb_url.startswith("https://"):
                continue
            w = info.get("thumbwidth") or info.get("width") or 0
            h = info.get("thumbheight") or info.get("height") or 0
            if w < 220 or h < 220:
                continue
            out.append({
                "title": title.replace("File:", ""),
                "image_url": thumb_url,
                "source_url": info.get("descriptionurl") or thumb_url,
                "source_name": "Wikimedia Commons",
            })
        return out
    return _parse_commons_pages(pages, bad_tokens)


def _search_wp_rest(brand: dict[str, Any], limit_per_site: int = 10) -> list[dict[str, Any]]:
    q = urllib.parse.quote_plus(brand["wp_query"])
    tokens = brand["match_tokens"]
    out: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for host in brand.get("wp_sites", []):
        url = f"https://{host}/wp-json/wp/v2/posts?search={q}&_embed&per_page=20"
        try:
            posts = _http_get_json(url, timeout=16)
        except Exception:
            continue
        if not isinstance(posts, list):
            continue
        site_count = 0
        for post in posts:
            post_title = html_lib.unescape(re.sub(r"<[^>]+>", "", (post.get("title") or {}).get("rendered", ""))).strip()
            post_url = post.get("link") or f"https://{host}/"
            if not any(t in post_title.lower() for t in tokens):
                continue
            cand_urls: list[str] = []
            emb = (post.get("_embedded") or {}).get("wp:featuredmedia") or []
            if emb and isinstance(emb[0], dict):
                su = emb[0].get("source_url")
                if su and su.startswith("https://"):
                    cand_urls.append(su)
            body = (post.get("content") or {}).get("rendered", "")
            for m in re.findall(r'<img[^>]+src=["\'](https://[^"\']+\.(?:jpg|jpeg|png|webp))(?:\?[^"\']*)?["\']', body, flags=re.I):
                low = m.lower()
                if any(b in low for b in ("avatar", "gravatar", "logo", "icon", "banner", "ad-", "-150x150", "-100x100", "street-style", "celebrity", "runway", "store", "boutique", "flagship")):
                    continue
                cand_urls.append(m)
            for cu in cand_urls[:5]:
                if cu in seen_urls:
                    continue
                seen_urls.add(cu)
                out.append({
                    "title": post_title[:80],
                    "image_url": cu,
                    "source_url": post_url,
                    "source_name": host.replace("www.", ""),
                    "kind": "product",
                    "kind_label": "垂类实物测评图",
                })
                site_count += 1
                if site_count >= limit_per_site:
                    break
            if site_count >= limit_per_site:
                break
        time.sleep(0.1)
    return out


def _search_openverse(query: str, match_tokens: list[str], limit: int = 12) -> list[dict[str, Any]]:
    q = urllib.parse.quote_plus(query)
    url = f"https://api.openverse.org/v1/images/?q={q}&page_size=25"
    try:
        data = _http_get_json(url, timeout=16)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for rec in data.get("results") or []:
        img = rec.get("url") or ""
        title = (rec.get("title") or "").strip()
        if not img.startswith("https://"):
            continue
        low = f"{title} {img}".lower()
        if any(b in low for b in BAD_BRAND_TITLE_TOKENS) or low.endswith(".svg"):
            continue
        if not any(t in low for t in match_tokens):
            continue
        out.append({
            "title": title[:80] or query,
            "image_url": img,
            "source_url": rec.get("foreign_landing_url") or img,
            "source_name": "Openverse",
            "kind": "product",
            "kind_label": "开放图库实物图",
        })
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------------------
# Media Cleanup & Fandom / Official Portal Fetchers
# ---------------------------------------------------------------------------
def _search_shopify_products(store_host: str, filter_tokens: list[str] | None = None, limit: int = 12) -> list[dict[str, Any]]:
    url = f"https://{store_host}/products.json?limit=60"
    try:
        data = _http_get_json(url, timeout=18)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for prod in data.get("products") or []:
        title = (prod.get("title") or "").strip()
        handle = prod.get("handle") or ""
        if filter_tokens and not any(t in title.lower() for t in filter_tokens):
            continue
        imgs = prod.get("images") or []
        if not imgs:
            continue
        src = imgs[0].get("src") or ""
        if not src.startswith("https://"):
            continue
        out.append({
            "title": title,
            "image_url": src,
            "source_url": f"https://{store_host}/products/{handle}" if handle else f"https://{store_host}/",
            "source_name": store_host,
        })
        if len(out) >= limit:
            break
    return out


def _search_itunes_albums(term: str, artist_filter: str, limit: int = 10) -> list[dict[str, Any]]:
    q = urllib.parse.quote_plus(term)
    url = f"https://itunes.apple.com/search?term={q}&entity=album&limit=20"
    try:
        data = _http_get_json(url, timeout=16)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for rec in data.get("results") or []:
        if artist_filter.lower() not in (rec.get("artistName") or "").lower():
            continue
        art = rec.get("artworkUrl100") or ""
        if not art.startswith("https://"):
            continue
        hi_art = re.sub(r"\d+x\d+bb", "1000x1000bb", art)
        out.append({
            "title": f"{rec.get('artistName')} - {rec.get('collectionName')}",
            "image_url": hi_art,
            "source_url": rec.get("collectionViewUrl") or hi_art,
            "source_name": "Apple Music / iTunes",
        })
        if len(out) >= limit:
            break
    return out


def _scrape_html_images(page_url: str, source_name: str, limit: int = 12) -> list[dict[str, Any]]:
    try:
        html = _http_get_bytes(page_url, timeout=18).decode("utf-8", errors="replace")
    except Exception:
        return []
    urls: list[str] = []
    for m in re.findall(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html, flags=re.I):
        urls.append(urllib.parse.urljoin(page_url, m))
    for m in re.findall(r'<img[^>]+src=["\']([^"\']+\.(?:jpg|jpeg|png|webp))(?:\?[^"\']*)?["\']', html, flags=re.I):
        full = urllib.parse.urljoin(page_url, m)
        low = full.lower()
        if any(b in low for b in ("icon", "favicon", "btn_", "button", "arrow", "loading", "sns_", "share", "logo_footer", "header")):
            continue
        urls.append(full)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for u in urls:
        if not u.startswith("https://") or u in seen:
            continue
        seen.add(u)
        fname = u.rsplit("/", 1)[-1].split("?")[0]
        out.append({
            "title": fname or source_name,
            "image_url": u,
            "source_url": page_url,
            "source_name": source_name,
        })
        if len(out) >= limit:
            break
    return out


def _search_mediawiki_files(api_url: str, queries: list[str], source_name: str, limit: int = 8) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for q in queries:
        params = urllib.parse.urlencode({
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": q,
            "gsrnamespace": "6",
            "gsrlimit": "8",
            "prop": "imageinfo",
            "iiprop": "url|size|mime",
        })
        try:
            data = _http_get_json(f"{api_url}?{params}", timeout=16)
        except Exception:
            continue
        pages = (data.get("query") or {}).get("pages") or {}
        for p in sorted(pages.values(), key=lambda x: x.get("index", 999)):
            title = p.get("title", "")
            low = title.lower()
            if low.endswith(".svg") or "placeholder" in low:
                continue
            infos = p.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            img = info.get("url") or ""
            if not img.startswith("https://") or img in seen:
                continue
            w = info.get("width") or 0
            h = info.get("height") or 0
            if w < 180 or h < 180:
                continue
            seen.add(img)
            out.append({
                "title": title.replace("File:", ""),
                "image_url": img,
                "source_url": info.get("descriptionurl") or img,
                "source_name": source_name,
            })
            if len(out) >= limit:
                return out
    return out


def _search_tvmaze_show(query: str, limit: int = 8) -> list[dict[str, Any]]:
    q = urllib.parse.quote_plus(query)
    try:
        shows = _http_get_json(f"https://api.tvmaze.com/search/shows?q={q}", timeout=15)
    except Exception:
        return []
    if not shows:
        return []
    show = shows[0].get("show") or {}
    sid = show.get("id")
    sname = show.get("name") or query
    surl = show.get("url") or "https://www.tvmaze.com/"
    if not sid:
        return []
    try:
        imgs = _http_get_json(f"https://api.tvmaze.com/shows/{sid}/images", timeout=15)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for im in imgs:
        res = im.get("resolutions") or {}
        orig = (res.get("original") or {}).get("url") or ""
        if orig.startswith("https://"):
            out.append({
                "title": f"{sname} ({im.get('type', 'poster')})",
                "image_url": orig,
                "source_url": surl,
                "source_name": "TVmaze",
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


def _render_contact_sheets(
    items: list[dict[str, Any]],
    pack_dir: Path,
    prefix: str,
    cols: int = 6,
    rows: int = 8,
) -> list[str]:
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    for old in SHEETS_DIR.glob(f"{prefix}_*.jpg"):
        old.unlink()
    per_sheet = cols * rows
    cell_w, cell_h = 260, 240
    img_h = 186
    written: list[str] = []
    font = ImageFont.load_default()

    total_sheets = max(1, math.ceil(len(items) / per_sheet))
    for s_idx in range(total_sheets):
        chunk = items[s_idx * per_sheet : (s_idx + 1) * per_sheet]
        canvas = Image.new("RGB", (cols * cell_w, rows * cell_h), (245, 245, 242))
        draw = ImageDraw.Draw(canvas)
        for local_i, item in enumerate(chunk):
            r = local_i // cols
            c = local_i % cols
            x0, y0 = c * cell_w, r * cell_h
            img_path = pack_dir / item["pack_rel_path"]
            try:
                im = _composite_white(Image.open(img_path))
                im.thumbnail((cell_w - 16, img_h - 10))
                px = x0 + (cell_w - im.width) // 2
                py = y0 + 5 + (img_h - 10 - im.height) // 2
                canvas.paste(im, (px, py))
            except Exception:
                draw.rectangle([x0 + 8, y0 + 8, x0 + cell_w - 8, y0 + img_h - 8], outline=(200, 60, 60))
            draw.rectangle([x0 + 2, y0 + 2, x0 + cell_w - 3, y0 + cell_h - 3], outline=(210, 210, 205))
            idx = item["cell_idx"]
            label1 = f"[{idx}] {item['ip_doc_id']}"
            label2 = f"{item['source_name'][:18]} | {item['width']}x{item['height']}"
            label3 = item.get("label", "").split("·", 1)[-1].strip()
            draw.text((x0 + 8, y0 + img_h + 1), label1[:34], fill=(20, 20, 20), font=font)
            draw.text((x0 + 8, y0 + img_h + 16), label2[:34], fill=(80, 80, 80), font=font)
            draw.text((x0 + 8, y0 + img_h + 31), label3[:34], fill=(110, 110, 110), font=font)
        out_name = f"{prefix}_{s_idx + 1:02d}.jpg"
        out_path = SHEETS_DIR / out_name
        canvas.save(out_path, format="JPEG", quality=88)
        written.append(str(out_path))
    return written


# ---------------------------------------------------------------------------
# Staging Loaders & Fetch Orchestration
# ---------------------------------------------------------------------------
def _load_valid_rows(path: Path, pack_dir: Path, purge_prefixes: set[str]) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    raw_rows = json.loads(text) if path.suffix == ".json" else [json.loads(l) for l in text.splitlines() if l.strip()]
    kept: list[dict[str, Any]] = []
    seen_sha: set[str] = set()
    ext_fmt = {"png": "PNG", "jpg": "JPEG", "webp": "WEBP"}
    for row in raw_rows:
        sha = row.get("sha256", "")
        if sha[:20] in purge_prefixes or sha in seen_sha:
            continue
        rel = row.get("pack_rel_path", "")
        p = pack_dir / rel
        if not p.is_file():
            continue
        raw = p.read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            continue
        try:
            im = Image.open(io.BytesIO(raw))
            if ext_fmt.get(p.suffix.lstrip(".").lower()) != im.format:
                continue
        except Exception:
            continue
        seen_sha.add(sha)
        kept.append(row)
    return kept


def _search_itunes_software(term: str, limit: int = 8) -> list[dict[str, Any]]:
    q = urllib.parse.quote_plus(term)
    url = f"https://itunes.apple.com/search?term={q}&entity=software&limit=5"
    try:
        data = _http_get_json(url, timeout=16)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for rec in data.get("results") or []:
        tname = rec.get("trackName") or term
        turl = rec.get("trackViewUrl") or "https://apps.apple.com/"
        urls = list(rec.get("screenshotUrls") or []) + list(rec.get("ipadScreenshotUrls") or [])
        art = rec.get("artworkUrl512") or ""
        if art.startswith("https://"):
            urls.append(art)
        for u in urls:
            if u.startswith("https://"):
                out.append({"title": tname, "image_url": u, "source_url": turl, "source_name": "Apple App Store"})
                if len(out) >= limit:
                    return out
    return out


def _search_vndb_images(title_q: str, limit: int = 8) -> list[dict[str, Any]]:
    req = urllib.request.Request(
        "https://api.vndb.org/kana/vn",
        data=json.dumps({"filters": ["search", "=", title_q], "fields": "title,image.url,screenshots.url"}).encode("utf-8"),
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=16) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for rec in data.get("results") or []:
        vtitle = rec.get("title") or title_q
        vid = rec.get("id") or ""
        vurl = f"https://vndb.org/{vid}" if vid else "https://vndb.org/"
        img = (rec.get("image") or {}).get("url")
        if img and img.startswith("https://"):
            out.append({"title": vtitle, "image_url": img, "source_url": vurl, "source_name": "VNDB"})
        for sc in rec.get("screenshots") or []:
            su = sc.get("url")
            if su and su.startswith("https://"):
                out.append({"title": f"{vtitle} screenshot", "image_url": su, "source_url": vurl, "source_name": "VNDB"})
                if len(out) >= limit:
                    return out
    return out


def _search_commons_titles(titles: list[str]) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "titles": "|".join(titles),
        "prop": "imageinfo",
        "iiprop": "url|size|mime",
        "iiurlwidth": "960",
    })
    try:
        data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{params}")
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for p in ((data.get("query") or {}).get("pages") or {}).values():
        infos = p.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        is_svg = p.get("title", "").lower().endswith(".svg")
        u = info.get("thumburl") if is_svg else (info.get("url") or info.get("thumburl"))
        if u and u.startswith("https://"):
            out.append({
                "title": p.get("title", "").replace("File:", ""),
                "image_url": u,
                "source_url": info.get("descriptionurl") or u,
                "source_name": "Wikimedia Commons",
            })
    return out


def _collect_brand_candidates(b: dict[str, Any]) -> list[dict[str, Any]]:
    did = b["doc_id"]
    wp_first = {"goyard", "bottega_veneta", "fendi", "omega", "audemars_piguet", "rolex", "hermes", "celine"}
    skip_commons = {"goyard", "bottega_veneta", "fendi", "celine"}
    cands: list[dict[str, Any]] = []
    if did in wp_first:
        cands.extend(_search_wp_rest(b, limit_per_site=16))
        if did != "omega":
            cands.extend(_search_vam(b, limit=18))
        if did not in skip_commons:
            for cat in b.get("commons_categories", []):
                cands.extend({**c, "kind": "product", "kind_label": "实体产品摄影"} for c in _search_commons_category(cat, limit=20))
            for q in b.get("commons_queries", []):
                cands.extend({**c, "kind": "product", "kind_label": "实体产品摄影"} for c in _search_commons_query(q, limit=10))
        cands.extend(_search_openverse(b["openverse_query"], b["match_tokens"], limit=12))
        return cands

    cands.extend(_search_vam(b, limit=18))
    for cat in b.get("commons_categories", []):
        cands.extend(
            {**c, "kind": "product", "kind_label": "实体产品摄影"}
            for c in _search_commons_category(cat, limit=20)
        )
    for q in b.get("commons_queries", []):
        cands.extend(
            {**c, "kind": "product", "kind_label": "实体产品摄影"}
            for c in _search_commons_query(q, limit=10)
        )
    cands.extend(_search_wp_rest(b, limit_per_site=12))
    cands.extend(_search_openverse(b["openverse_query"], b["match_tokens"], limit=10))
    return cands


def _collect_cleanup_candidates(pid: str) -> list[dict[str, Any]]:
    if pid == "line_friends":
        return (
            [{**c, "kind": "character_group", "kind_label": "Line Friends 官方应用与角色"} for c in _search_itunes_software("LINE FRIENDS", limit=6)]
            + [{**c, "kind": "character_group", "kind_label": "Line Friends 角色与周边"} for c in _search_commons_query("LINE FRIENDS Brown", limit=8, allow_svg=False)]
            + _search_openverse("Line Friends plush", ["line", "brown", "cony", "friends"], limit=8)
        )
    if pid == "gloomy_bear":
        return (
            [{**c, "kind": "merchandise", "kind_label": "Gloomy Bear 官方商品"} for c in _scrape_html_images("https://gloomybearstore.com/collections/all", "gloomybearstore.com", limit=10)]
            + _search_openverse("Gloomy Bear", ["gloomy"], limit=8)
        )
    if pid == "badcutebunny":
        return (
            [{**c, "kind": "key_visual", "kind_label": "Bad Bunny Un Verano Sin Ti 心形标识"} for c in _search_itunes_albums("Un Verano Sin Ti", "Bad Bunny", limit=4)]
            + [{**c, "kind": "key_visual", "kind_label": "Bad Bunny 官方专辑与心形标识"} for c in _search_itunes_albums("Bad Bunny", "Bad Bunny", limit=8)]
            + [{**c, "kind": "character_visual", "kind_label": "Bad Bunny 现场与周边视觉"} for c in _search_commons_category("Bad Bunny", limit=8)]
        )
    if pid == "pandorobo":
        return (
            [{**c, "kind": "key_visual", "kind_label": "KADOKAWA 面包小偷绘本官网"} for c in _scrape_html_images("https://ehon.kadokawa.co.jp/pandorobo/", "KADOKAWA パンどろぼう公式", limit=10)]
            + [{**c, "kind": "key_visual", "kind_label": "面包小偷 TV 动画官网"} for c in _scrape_html_images("https://pandorobo-anime.com/", "パンどろぼう アニメ公式", limit=10)]
        )
    if pid == "tears_of_themis":
        return (
            [{**c, "kind": "key_visual", "kind_label": "未定事件簿官方应用截图与视觉"} for c in _search_itunes_software("Tears of Themis", limit=8)]
            + [{**c, "kind": "key_visual", "kind_label": "未定事件簿 VNDB 官方卡面"} for c in _search_vndb_images("Tears of Themis", limit=8)]
        )
    if pid == "spirit":
        return (
            [{**c, "kind": "key_visual", "kind_label": "小马王剧集官方海报与剧照"} for c in _search_tvmaze_show("Spirit Riding Free", limit=8)]
            + [{**c, "kind": "character_visual", "kind_label": "小马王 Fandom 角色参考"} for c in _search_mediawiki_files("https://spirit.fandom.com/api.php", ["Spirit Stallion of the Cimarron", "Spirit Rain"], "Spirit Wiki", limit=8)]
        )
    if pid == "legorelated":
        return (
            [{**c, "kind": "product", "kind_label": "乐高人仔实体"} for c in _search_commons_category("Lego minifigures", limit=10)]
            + [{**c, "kind": "product", "kind_label": "乐高积木颗粒实体"} for c in _search_commons_category("Lego bricks", limit=8)]
        )
    return []


def fetch_all(
    target_brand_count: int = 18,
    target_cleanup_count: int = 8,
    only_brands: set[str] | None = None,
    only_media: set[str] | None = None,
) -> dict[str, Any]:
    # 1. Brands: seed from staging or existing assets.jsonl, drop bad round-1 SHA-256s
    brand_seed_path = STAGING_BRAND_PATH if STAGING_BRAND_PATH.is_file() else BRAND_PACK_DIR / "assets.jsonl"
    brand_items = _load_valid_rows(brand_seed_path, BRAND_PACK_DIR, PURGE_BRAND_SHA_PREFIXES)
    # Also merge any valid items from assets.jsonl not in staging
    if brand_seed_path == STAGING_BRAND_PATH and (BRAND_PACK_DIR / "assets.jsonl").is_file():
        existing_shas = {r["sha256"] for r in brand_items}
        for r in _load_valid_rows(BRAND_PACK_DIR / "assets.jsonl", BRAND_PACK_DIR, PURGE_BRAND_SHA_PREFIXES):
            if r["sha256"] not in existing_shas:
                brand_items.append(r)
                existing_shas.add(r["sha256"])

    seen_brand_sha = {r["sha256"] for r in brand_items}
    brand_counts: dict[str, int] = {}
    for r in brand_items:
        brand_counts[r["ip_doc_id"]] = brand_counts.get(r["ip_doc_id"], 0) + 1

    for b in BRAND_TARGETS:
        did = b["doc_id"]
        if only_brands and did not in only_brands:
            continue
        cur = brand_counts.get(did, 0)
        if cur >= target_brand_count:
            continue
        cands = _collect_brand_candidates(b)
        for cand in cands:
            if cur >= target_brand_count:
                break
            dl = _download_to_pack(cand["image_url"], BRAND_PACK_DIR, did)
            if not dl:
                continue
            digest, rel_path, w, h = dl
            if digest in seen_brand_sha:
                continue
            seen_brand_sha.add(digest)
            brand_items.append({
                "ip_doc_id": did,
                "doc_id": did,
                "kind": cand.get("kind", "product"),
                "kind_label": cand.get("kind_label", "实体产品摄影"),
                "label": f"{b['title_zh']} · {cand['title'][:64]}",
                "work": b["title_en"],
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
            cur += 1
        brand_counts[did] = cur

    # 2. Media: seed from staging or assets.jsonl, purge polluted/wrong-ext items
    media_seed_path = STAGING_MEDIA_PATH if STAGING_MEDIA_PATH.is_file() else MEDIA_PACK_DIR / "assets.jsonl"
    media_items = _load_valid_rows(media_seed_path, MEDIA_PACK_DIR, PURGE_MEDIA_SHA_PREFIXES)
    if media_seed_path == STAGING_MEDIA_PATH and (MEDIA_PACK_DIR / "assets.jsonl").is_file():
        existing_shas = {r["sha256"] for r in media_items}
        for r in _load_valid_rows(MEDIA_PACK_DIR / "assets.jsonl", MEDIA_PACK_DIR, PURGE_MEDIA_SHA_PREFIXES):
            if r["sha256"] not in existing_shas:
                media_items.append(r)
                existing_shas.add(r["sha256"])

    seen_media_sha = {r["sha256"] for r in media_items}
    media_doc_counts: dict[str, int] = {}
    for r in media_items:
        media_doc_counts[r["doc_id"]] = media_doc_counts.get(r["doc_id"], 0) + 1

    for m in MEDIA_CLEANUP_TARGETS:
        pid = m["ip_doc_id"]
        if only_media and pid not in only_media:
            continue
        cur = media_doc_counts.get(pid, 0)
        if cur >= target_cleanup_count:
            continue
        for cand in _collect_cleanup_candidates(pid):
            if cur >= target_cleanup_count:
                break
            dl = _download_to_pack(cand["image_url"], MEDIA_PACK_DIR, pid, min_dim=200, min_ratio=0.35, max_ratio=2.8)
            if not dl:
                continue
            digest, rel_path, w, h = dl
            if digest in seen_media_sha:
                continue
            seen_media_sha.add(digest)
            media_items.append({
                "ip_doc_id": pid,
                "doc_id": pid,
                "kind": cand.get("kind", "key_visual"),
                "kind_label": cand.get("kind_label", "视觉参考"),
                "label": f"{m['title_zh']} · {cand['title'][:60]}",
                "work": m["title_en"],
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
            cur += 1
        media_doc_counts[pid] = cur

    for sub in MEDIA_ANCHOR_SUBMODULES:
        pid = sub["ip_doc_id"]
        sid = sub["doc_id"]
        if only_media and sid not in only_media and pid not in only_media:
            continue
        cur = media_doc_counts.get(sid, 0)
        target_sub = 3
        if cur >= target_sub:
            continue
        kind = "faction_emblem" if sub["submodule_type"] == "faction" else "symbol_anchor"
        kind_label = "阵营徽章" if sub["submodule_type"] == "faction" else "符号/道具锚点"
        cands: list[dict[str, Any]] = []
        if sid == "marvel__shield_hydra":
            cands.extend(_search_commons_titles(["File:S.H.I.E.L.D._logo.svg", "File:Shield_logo.png", "File:Hydra_logo.svg"]))
        elif sid == "one_piece__marine_emblem":
            cands.extend(_search_commons_query("One Piece Marine", limit=5, allow_svg=True))
            cands.extend(_search_openverse("One Piece Marines", ["one piece", "marine"], limit=4))
        elif sid == "attack_on_titan__garrison_regiment":
            cands.extend(_search_commons_query("Attack on Titan emblem", limit=5, allow_svg=True))
            cands.extend(_search_openverse("Attack on Titan Garrison", ["attack on titan", "garrison"], limit=4))
        elif sid == "evangelion__seele_emblem":
            cands.extend(_search_commons_query("SEELE Evangelion", limit=5, allow_svg=True))
            cands.extend(_search_openverse("SEELE Evangelion", ["seele", "evangelion"], limit=4))
        elif sid == "dragonball__four_star_ball":
            cands.extend(_search_commons_query("Dragon Ball star", limit=5, allow_svg=True))
            cands.extend(_search_openverse("Dragon Ball", ["dragon ball", "dragonball"], limit=4))
        if "fandom" in sub:
            api_url, f_queries = sub["fandom"]
            cands.extend(_search_mediawiki_files(api_url, f_queries, urllib.parse.urlparse(api_url).netloc, limit=6))
        for q in sub.get("commons_queries", []):
            cands.extend(_search_commons_query(q, limit=5, allow_svg=True))
        for cand in cands:
            if cur >= target_sub:
                break
            dl = _download_to_pack(cand["image_url"], MEDIA_PACK_DIR, pid, min_dim=180, min_ratio=0.35, max_ratio=2.85)
            if not dl:
                continue
            digest, rel_path, w, h = dl
            if digest in seen_media_sha:
                continue
            seen_media_sha.add(digest)
            media_items.append({
                "ip_doc_id": pid,
                "doc_id": sid,
                "kind": kind,
                "kind_label": kind_label,
                "label": f"{sub['name_zh']} · {cand['title'][:60]}",
                "work": sub["work"],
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
            cur += 1
        media_doc_counts[sid] = cur

    # Sort brand_items by BRAND_TARGETS order so each brand is grouped nicely on contact sheets
    brand_order = {b["doc_id"]: i for i, b in enumerate(BRAND_TARGETS)}
    brand_items.sort(key=lambda r: (brand_order.get(r["ip_doc_id"], 999), r["sha256"]))
    for i, r in enumerate(brand_items):
        r["cell_idx"] = i
    for i, r in enumerate(media_items):
        r["cell_idx"] = i

    STAGING_BRAND_PATH.write_text(json.dumps(brand_items, ensure_ascii=False, indent=2), encoding="utf-8")
    STAGING_MEDIA_PATH.write_text(json.dumps(media_items, ensure_ascii=False, indent=2), encoding="utf-8")

    brand_sheets = _render_contact_sheets(brand_items, BRAND_PACK_DIR, "dlc_v14_brands")
    media_sheets = _render_contact_sheets(media_items, MEDIA_PACK_DIR, "dlc_v14_anchors")

    return {
        "brand_fetched": len(brand_items),
        "brand_counts": brand_counts,
        "media_fetched": len(media_items),
        "cleanup_counts": {m["ip_doc_id"]: media_doc_counts.get(m["ip_doc_id"], 0) for m in MEDIA_CLEANUP_TARGETS},
        "zero_submodules": [s["doc_id"] for s in MEDIA_ANCHOR_SUBMODULES if media_doc_counts.get(s["doc_id"], 0) == 0],
        "brand_sheets": brand_sheets,
        "media_sheets": media_sheets,
    }


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    path.write_text(text, encoding="utf-8")


def _purge_orphans(pack_dir: Path, kept_rows: list[dict[str, Any]]) -> int:
    images_dir = pack_dir / "images"
    if not images_dir.is_dir():
        return 0
    keep_rel = {r["pack_rel_path"] for r in kept_rows}
    removed = 0
    for f in images_dir.rglob("*"):
        if f.is_file():
            rel = str(f.relative_to(pack_dir))
            if rel not in keep_rel:
                f.unlink()
                removed += 1
    return removed


def apply_packs(discard_brand: set[int], discard_media: set[int]) -> dict[str, Any]:
    brand_raw = json.loads(STAGING_BRAND_PATH.read_text(encoding="utf-8"))
    media_raw = json.loads(STAGING_MEDIA_PATH.read_text(encoding="utf-8"))

    brand_kept = [
        {k: v for k, v in row.items() if k != "cell_idx"}
        for row in brand_raw
        if row["cell_idx"] not in discard_brand
    ]
    media_kept = [
        {k: v for k, v in row.items() if k != "cell_idx"}
        for row in media_raw
        if row["cell_idx"] not in discard_media
    ]

    brand_orphans_removed = _purge_orphans(BRAND_PACK_DIR, brand_kept)
    media_orphans_removed = _purge_orphans(MEDIA_PACK_DIR, media_kept)

    # 1. Write brand_visual_v1_4
    BRAND_PACK_DIR.mkdir(parents=True, exist_ok=True)
    (BRAND_PACK_DIR / "scope.json").write_text(
        json.dumps({
            "version": "1.4.0",
            "schema": "ip_flywheel_scoped_release_v1",
            "entities": [
                {"doc_id": b["doc_id"], "title_zh": b["title_zh"], "title_en": b["title_en"]}
                for b in BRAND_TARGETS
            ],
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    _write_jsonl(BRAND_PACK_DIR / "assets.jsonl", brand_kept)
    brand_counts: dict[str, int] = {}
    for r in brand_kept:
        brand_counts[r["ip_doc_id"]] = brand_counts.get(r["ip_doc_id"], 0) + 1
    (BRAND_PACK_DIR / "coverage.json").write_text(
        json.dumps({"version": "1.4.0", "brands": brand_counts, "total_assets": len(brand_kept)}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    brand_readme = [
        "# Brand Visual Pack v1.4 (`brand_visual_v1_4`)",
        "",
        f"为 **{len(BRAND_TARGETS)} 个旗舰奢侈品/时尚/腕表品牌**（与 `brand_visual_v1_3` 无重叠）补充 **{len(brand_kept)} 张**实体产品、包袋/表壳廓形、馆藏实物与工艺细节参考图（全部经 `6×8` 拼图逐格视觉审计，已剔除纯 Logo、门店外观及网页示意图）。",
        "",
        "| `doc_id` | 品牌 | 新增视觉参考图 |",
        "|---|---|---:|",
    ]
    for b in BRAND_TARGETS:
        brand_readme.append(f"| `{b['doc_id']}` | {b['title_zh']} | {brand_counts.get(b['doc_id'], 0)} |")
    (BRAND_PACK_DIR / "README.md").write_text("\n".join(brand_readme) + "\n", encoding="utf-8")

    # 2. Write media_anchors_v1_4
    MEDIA_PACK_DIR.mkdir(parents=True, exist_ok=True)
    parent_entities: dict[str, dict[str, Any]] = {}
    for m in MEDIA_CLEANUP_TARGETS:
        parent_entities[m["ip_doc_id"]] = {"doc_id": m["ip_doc_id"], "title_zh": m["title_zh"], "title_en": m["title_en"]}
    docs_all = _load_all_docs()
    for s in MEDIA_ANCHOR_SUBMODULES:
        pid = s["ip_doc_id"]
        if pid not in parent_entities:
            pd = docs_all[pid]
            parent_entities[pid] = {
                "doc_id": pid,
                "title_zh": pd.get("name_zh", pid),
                "title_en": pd.get("name_en", ""),
            }

    (MEDIA_PACK_DIR / "scope.json").write_text(
        json.dumps({
            "version": "1.4.0",
            "schema": "ip_flywheel_scoped_release_v1",
            "entities": list(parent_entities.values()),
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    char_rows = [
        {
            "ip_doc_id": s["ip_doc_id"],
            "doc_id": s["doc_id"],
            "submodule_type": s["submodule_type"],
            "name_zh": s["name_zh"],
            "name_en": s["name_en"],
            "aliases": s["aliases"],
            "summary_text": s["summary_text"],
            "work": s["work"],
            "source_url": s["source_url"],
            "source_identity": f"dlc-v1.4:{s['doc_id']}",
        }
        for s in MEDIA_ANCHOR_SUBMODULES
    ]
    _write_jsonl(MEDIA_PACK_DIR / "characters.jsonl", char_rows)
    _write_jsonl(MEDIA_PACK_DIR / "names.jsonl", [])
    _write_jsonl(MEDIA_PACK_DIR / "asset_reassignments.jsonl", [])
    _write_jsonl(MEDIA_PACK_DIR / "identity_aliases.jsonl", [])
    _write_jsonl(MEDIA_PACK_DIR / "assets.jsonl", media_kept)

    media_counts: dict[str, int] = {}
    for r in media_kept:
        media_counts[r["ip_doc_id"]] = media_counts.get(r["ip_doc_id"], 0) + 1
    (MEDIA_PACK_DIR / "coverage.json").write_text(
        json.dumps({
            "version": "1.4.0",
            "parent_ips": len(parent_entities),
            "submodules_added": len(char_rows),
            "assets_by_ip": media_counts,
            "total_assets": len(media_kept),
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    media_readme = [
        "# Media Anchors Pack v1.4 (`media_anchors_v1_4`)",
        "",
        f"包含零图清理与长尾缺口补齐（{len(MEDIA_CLEANUP_TARGETS)} 个 IP），以及 **{len(char_rows)} 个** `faction` / `symbol_element` 结构化视觉锚点子条目，共挂载 **{len(media_kept)} 张**高区分度徽章/道具/视觉参考图（全部经 `6×8` 拼图逐格视觉审计）。",
        "",
        "| `ip_doc_id` | IP | 新增视觉参考图 |",
        "|---|---|---:|",
    ]
    for pid, ent in parent_entities.items():
        media_readme.append(f"| `{pid}` | {ent['title_zh']} | {media_counts.get(pid, 0)} |")
    (MEDIA_PACK_DIR / "README.md").write_text("\n".join(media_readme) + "\n", encoding="utf-8")

    return {
        "brand_assets_kept": len(brand_kept),
        "brand_counts": brand_counts,
        "brand_orphans_removed": brand_orphans_removed,
        "media_assets_kept": len(media_kept),
        "media_submodules": len(char_rows),
        "media_orphans_removed": media_orphans_removed,
    }


def probe_sources() -> dict[str, Any]:
    endpoints = {
        "vam": "https://api.vam.ac.uk/v2/objects/search?q=Rolex&images_exist=1&page_size=2",
        "met": "https://collectionapi.metmuseum.org/public/collection/v1/search?hasImages=true&q=Chanel",
        "commons": "https://commons.wikimedia.org/w/api.php?action=query&format=json&list=search&srsearch=Rolex&srlimit=1",
        "monochrome": "https://monochrome-watches.com/wp-json/wp/v2/posts?search=Patek&per_page=1",
        "purseblog": "https://www.purseblog.com/wp-json/wp/v2/posts?search=Goyard&per_page=1",
        "openverse": "https://api.openverse.org/v1/images/?q=Rolex&page_size=1",
        "linefriends": "https://linefriendssquare.com/products.json?limit=2",
        "gloomybear": "https://gloomybearstore.com/products.json?limit=2",
        "itunes": "https://itunes.apple.com/search?term=Bad+Bunny&entity=album&limit=1",
        "kadokawa": "https://ehon.kadokawa.co.jp/pandorobo/",
        "onepiece_fandom": "https://onepiece.fandom.com/api.php?action=query&format=json&meta=siteinfo",
        "tvmaze": "https://api.tvmaze.com/search/shows?q=Spirit+Riding+Free",
    }
    res: dict[str, Any] = {}
    for name, url in endpoints.items():
        try:
            raw = _http_get_bytes(url, timeout=10)
            res[name] = f"OK ({len(raw)} bytes)"
        except Exception as exc:
            res[name] = f"ERR ({exc})"
    return res


def _parse_indices(spec: str) -> set[int]:
    out: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Build DLC 1.4 packs and visual audit contact sheets.")
    parser.add_argument("--audit-targets", action="store_true")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--target-brands", type=int, default=18)
    parser.add_argument("--target-cleanup", type=int, default=8)
    parser.add_argument("--only-brands", default="", help="Comma-separated brand doc_ids to fetch.")
    parser.add_argument("--only-media", default="", help="Comma-separated media doc_ids to fetch.")
    parser.add_argument("--discard-brand", default="", help="Comma-separated indices or ranges to discard from brand sheets.")
    parser.add_argument("--discard-media", default="", help="Comma-separated indices or ranges to discard from media sheets.")
    args = parser.parse_args()

    if args.audit_targets:
        res = audit_targets()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        if res["missing_parents_count"] or res["category_mismatches"] or res["brand_overlaps_v13"] or res["doc_id_collisions_count"]:
            raise SystemExit(1)
    elif args.probe:
        print(json.dumps(probe_sources(), ensure_ascii=False, indent=2))
    elif args.fetch:
        ob = {x.strip() for x in args.only_brands.split(",") if x.strip()} or None
        om = {x.strip() for x in args.only_media.split(",") if x.strip()} or None
        print(json.dumps(fetch_all(args.target_brands, args.target_cleanup, ob, om), ensure_ascii=False, indent=2))
    elif args.apply:
        print(json.dumps(apply_packs(_parse_indices(args.discard_brand), _parse_indices(args.discard_media)), ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
