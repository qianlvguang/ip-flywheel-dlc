#!/usr/bin/env python3
"""Build DLC 2.0.1 (`packs/brand_expand_v2_0_1`):

Wave 2 major expansion: all 138 thin active-template `brand_trademark` macros (<64 imgs),
using multi-track brand fetchers (Shopify /products.json, VTEX, V&A & Met Museums,
Fashion/Sneaker WP REST APIs, Wikimedia Commons dual-bucket, Flickr, iTunes, Openverse).

Usage:
    python3 build_dlc_v2_0_1.py --audit-targets
    python3 build_dlc_v2_0_1.py --fetch [--only id1,id2] [--resume]
    python3 build_dlc_v2_0_1.py --status
    python3 build_dlc_v2_0_1.py --render-sheets [--only id1,id2]
    python3 build_dlc_v2_0_1.py --apply [--discard-shas-file path]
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
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageStat

DLC_ROOT = Path(__file__).resolve().parent
CODING_ROOT = DLC_ROOT.parent
FLYWHEEL_ROOT = CODING_ROOT / "ip_flywheel"
BASELINE_SNAP_DIR = FLYWHEEL_ROOT / "runtime" / "0f44e21b7be634ffc07a55f6191c7e3a902db02cd1499423459c55d31d36ec41"
PACK_ID = "brand_expand_v2_0_1"
PACK_DIR = DLC_ROOT / "packs" / PACK_ID
IMAGES_DIR = PACK_DIR / "images"

SCRATCH_DIR = Path("/Users/nitro/.gemini/antigravity/brain/aebc6c71-7ac9-44bf-80db-1ab3f6e75c4d/scratch")
STAGING_PATH = SCRATCH_DIR / "staging_v2_0_1.json"
SHEETS_DIR = SCRATCH_DIR / "contact_sheets_v2_0_1"

USER_AGENT = "IPFlywheelDLC/2.0.1 (+https://github.com/qianlvguang/ip-flywheel-dlc)"

COMMONS_BAD_TOKENS = (
    "flag_of_", "map_of_", "location_map", "blank", "placeholder", "wikimedia", "wikipedia",
    "disambig", "icon_", "svg_icon", "signature", "autograph", "grave", "tomb", "cemetery",
    "bus_stop", "street_sign", "highway", "map_", "diagram", "chart", "table", "graph",
    "ranking", "performance", "position", "history.png", "storefront", "facade", "headquarters",
    "building", "showroom", "mall", "airport", "protest", "strike",
)

WP_LUXURY_SITES = ["www.purseblog.com", "www.bragmybag.com", "www.spottedfashion.com", "www.pursebop.com"]
WP_SNEAKER_SITES = ["sneakernews.com"]

# ---------------------------------------------------------------------------
# 138 Brand Targets (5 Batches)
# ---------------------------------------------------------------------------
TARGETS: list[dict[str, Any]] = [
    # --- Batch 1: DTC / Streetwear / Gear / Shopify-VTEX Track (32 brands) ---
    {"doc_id": "adanola", "name_zh": "Adanola 运动服饰", "name_en": "Adanola",
     "shopify_catalogs": [("https://www.adanola.com", "Adanola"), ("https://adanola.com", "Adanola")]},
    {"doc_id": "amiri", "name_zh": "AMIRI", "name_en": "AMIRI",
     "shopify_catalogs": [("https://amiri.com", "AMIRI")],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "AMIRI", "wp_tokens": ["amiri"],
     "commons_search": [("AMIRI fashion", 15)], "flickr_tags": [("amiri,fashion", ["amiri"], 15)]},
    {"doc_id": "whitefox", "name_zh": "White Fox 女装潮牌", "name_en": "White Fox",
     "shopify_catalogs": [("https://whitefoxboutique.com", "White Fox"), ("https://www.whitefoxboutique.com.au", "White Fox AU")],
     "exclude_tokens": ["arctic_fox", "vulpes", "animal", "wildlife"]},
    {"doc_id": "cookies", "name_zh": "Cookies 潮牌", "name_en": "Cookies",
     "shopify_catalogs": [("https://cookiessf.com", "Cookies SF"), ("https://cookiesclothing.com", "Cookies")],
     "flickr_tags": [("cookiessf", ["cookies"], 20)],
     "exclude_tokens": ["chocolate_chip", "baking", "recipe", "oreo", "biscuit", "dessert"]},
    {"doc_id": "kimesranch", "name_zh": "Kimes Ranch 牛仔服饰", "name_en": "Kimes Ranch",
     "shopify_catalogs": [("https://kimesranch.com", "Kimes Ranch")]},
    {"doc_id": "purplebrand", "name_zh": "Purple Brand 潮牌牛仔", "name_en": "Purple Brand",
     "shopify_catalogs": [("https://purple-brand.com", "Purple Brand"), ("https://www.purple-brand.com", "Purple Brand")]},
    {"doc_id": "rusty", "name_zh": "Rusty 冲浪服饰", "name_en": "Rusty",
     "shopify_catalogs": [("https://www.rusty.com", "Rusty"), ("https://rusty.com.au", "Rusty AU")],
     "exclude_tokens": ["rust_", "corroded", "iron", "car_rust"]},
    {"doc_id": "goorinbros", "name_zh": "Goorin Bros 动物绣花帽", "name_en": "Goorin Bros",
     "shopify_catalogs": [("https://www.goorin.com", "Goorin Bros")]},
    {"doc_id": "kith", "name_zh": "KITH 街头潮牌", "name_en": "KITH",
     "shopify_catalogs": [("https://kith.com", "KITH")],
     "wp_sites": WP_SNEAKER_SITES, "wp_query": "Kith", "wp_tokens": ["kith"]},
    {"doc_id": "billionaire_boys_club", "name_zh": "Billionaire Boys Club", "name_en": "Billionaire Boys Club",
     "shopify_catalogs": [("https://www.bbcicecream.com", "BBC Icecream")],
     "flickr_tags": [("bbcicecream", ["billionaire", "bbc"], 15)]},
    {"doc_id": "mastermind", "name_zh": "MASTERMIND", "name_en": "MASTERMIND",
     "shopify_catalogs": [("https://mastermindtokyo.com", "MASTERMIND TOKYO")],
     "wp_sites": WP_SNEAKER_SITES, "wp_query": "Mastermind Japan", "wp_tokens": ["mastermind"]},
    {"doc_id": "vision_street_wear", "name_zh": "Vision Street Wear", "name_en": "Vision Street Wear",
     "shopify_catalogs": [("https://www.visionstreetwear.com", "Vision Street Wear")],
     "flickr_tags": [("visionstreetwear", ["vision"], 15)]},
    {"doc_id": "juliusk9", "name_zh": "JULIUSK9", "name_en": "JULIUSK9",
     "shopify_catalogs": [("https://julius-k9.com", "JULIUS-K9"), ("https://usa.julius-k9.com", "JULIUS-K9 US")],
     "commons_search": [("Julius-K9", 15)]},
    {"doc_id": "totto", "name_zh": "totto", "name_en": "totto",
     "vtex_stores": [("https://co.totto.com", "Totto Colombia", 50), ("https://www.totto.com", "Totto", 30)],
     "commons_search": [("Totto backpack", 10)]},
    {"doc_id": "bench", "name_zh": "Bench 潮牌", "name_en": "Bench",
     "shopify_catalogs": [("https://bench.co.uk", "Bench UK"), ("https://shop.bench.com.ph", "Bench")],
     "exclude_tokens": ["park_bench", "wooden_bench", "garden_bench", "judge"]},
    {"doc_id": "bebe", "name_zh": "Bebe 时装", "name_en": "Bebe",
     "shopify_catalogs": [("https://www.bebe.com", "Bebe")],
     "exclude_tokens": ["baby", "infant", "toddler"]},
    {"doc_id": "ninewest", "name_zh": "玖熙 Nine West", "name_en": "Nine West",
     "shopify_catalogs": [("https://ninewest.com", "Nine West")]},
    {"doc_id": "zippo", "name_zh": "Zippo 打火机", "name_en": "Zippo",
     "shopify_catalogs": [("https://www.zippo.com", "Zippo")],
     "commons_categories": ["Zippo lighters", "Zippo"]},
    {"doc_id": "marshall", "name_zh": "马歇尔音响 Marshall", "name_en": "Marshall",
     "commons_categories": ["Marshall Amplification", "Marshall guitar amplifiers"],
     "commons_search": [("Marshall amplifier", 25), ("Marshall speaker", 20)]},
    {"doc_id": "yeti", "name_zh": "yeti", "name_en": "yeti",
     "shopify_catalogs": [("https://www.yeti.com", "YETI")],
     "commons_search": [("YETI cooler", 15), ("YETI tumbler", 15)],
     "flickr_tags": [("yeti,cooler", ["yeti"], 20)],
     "exclude_tokens": ["abominable", "snowman", "skoda", "snow_monster", "cryptid"]},
    {"doc_id": "velcro", "name_zh": "维可牢尼龙搭扣 Velcro", "name_en": "Velcro",
     "commons_categories": ["Velcro", "Hook-and-loop fasteners"], "commons_search": [("Velcro", 25)]},
    {"doc_id": "gorillaglue", "name_zh": "大猩猩强力胶", "name_en": "Gorilla Glue",
     "commons_search": [("Gorilla Glue", 20)], "flickr_tags": [("gorillaglue", ["gorilla"], 15)]},
    {"doc_id": "daddario", "name_zh": "达达里奥琴弦", "name_en": "D'Addario",
     "shopify_catalogs": [("https://www.daddario.com", "D'Addario")],
     "commons_categories": ["D'Addario"], "commons_search": [("D'Addario strings", 20)]},
    {"doc_id": "benchmade", "name_zh": "蝴蝶刀 Benchmade", "name_en": "Benchmade",
     "commons_categories": ["Benchmade"], "commons_search": [("Benchmade knife", 25)],
     "flickr_tags": [("benchmade", ["benchmade"], 25)]},
    {"doc_id": "511", "name_zh": "5.11 Tactical 战术装备", "name_en": "5.11 Tactical",
     "commons_categories": ["5.11 Tactical"], "commons_search": [("5.11 Tactical", 20)],
     "flickr_tags": [("511tactical", ["5.11"], 20)]},
    {"doc_id": "agv", "name_zh": "AGV 头盔", "name_en": "AGV",
     "commons_categories": ["AGV helmets"], "commons_search": [("AGV helmet", 25)],
     "flickr_tags": [("agv,helmet", ["agv"], 20)]},
    {"doc_id": "covernat", "name_zh": "Covernat 韩国潮牌", "name_en": "Covernat",
     "shopify_catalogs": [("https://covernat.net", "Covernat")]},
    {"doc_id": "kaffe", "name_zh": "KAFFE 女装品牌", "name_en": "KAFFE",
     "shopify_catalogs": [("https://www.kaffe-clothing.com", "KAFFE")],
     "exclude_tokens": ["coffee", "espresso", "latte", "cafe"]},
    {"doc_id": "plexaderm", "name_zh": "Plexaderm 护肤品", "name_en": "Plexaderm",
     "shopify_catalogs": [("https://www.plexaderm.com", "Plexaderm")]},
    {"doc_id": "zigzag", "name_zh": "Zig-Zag 卷烟纸", "name_en": "Zig-Zag",
     "shopify_catalogs": [("https://zigzag.com", "Zig-Zag")],
     "commons_categories": ["Zig-Zag (company)"]},
    {"doc_id": "marcon", "name_zh": "Macron / Marcon 运动品牌", "name_en": "Marcon",
     "commons_categories": ["Macron (sportswear)", "Macron S.p.A."], "commons_search": [("Macron sportswear", 20)]},
    {"doc_id": "tumi", "name_zh": "途明 TUMI 箱包", "name_en": "TUMI",
     "commons_categories": ["Tumi Inc."], "commons_search": [("Tumi luggage", 20), ("Tumi bag", 15)],
     "flickr_tags": [("tumi,luggage", ["tumi"], 15)]},

    # --- Batch 2: Auto / Moto / Tires / Energy / Industrial / Tech (30 brands) ---
    {"doc_id": "audi", "name_zh": "奥迪", "name_en": "Audi",
     "commons_categories": ["Audi", "Audi logos", "Audi automobiles", "Audi Sport"]},
    {"doc_id": "bentley", "name_zh": "宾利汽车", "name_en": "Bentley",
     "commons_categories": ["Bentley", "Bentley logos", "Bentley automobiles"]},
    {"doc_id": "bmw", "name_zh": "宝马汽车", "name_en": "BMW",
     "commons_categories": ["BMW", "BMW logos", "BMW automobiles", "BMW motorcycles"]},
    {"doc_id": "buick", "name_zh": "别克汽车", "name_en": "Buick",
     "commons_categories": ["Buick", "Buick logos", "Buick automobiles"]},
    {"doc_id": "chevrolet", "name_zh": "chevrolet", "name_en": "chevrolet",
     "commons_categories": ["Chevrolet", "Chevrolet logos", "Chevrolet automobiles"]},
    {"doc_id": "dodge", "name_zh": "道奇汽车", "name_en": "Dodge",
     "commons_categories": ["Dodge", "Dodge logos", "Dodge automobiles"]},
    {"doc_id": "ferrari", "name_zh": "法拉利", "name_en": "Ferrari",
     "commons_categories": ["Ferrari", "Ferrari logos", "Ferrari automobiles", "Scuderia Ferrari"]},
    {"doc_id": "ford", "name_zh": "福特汽车", "name_en": "Ford",
     "commons_categories": ["Ford", "Ford logos", "Ford automobiles"]},
    {"doc_id": "honda", "name_zh": "本田汽车", "name_en": "Honda",
     "commons_categories": ["Honda", "Honda logos", "Honda automobiles", "Honda motorcycles"]},
    {"doc_id": "jeep", "name_zh": "吉普汽车 Jeep", "name_en": "Jeep",
     "commons_categories": ["Jeep", "Jeep logos", "Jeep automobiles"]},
    {"doc_id": "ktm", "name_zh": "KTM 摩托", "name_en": "KTM",
     "commons_categories": ["KTM", "KTM motorcycles", "KTM logos"]},
    {"doc_id": "mercedes_benz", "name_zh": "梅赛德斯-奔驰", "name_en": "Mercedes-Benz",
     "commons_categories": ["Mercedes-Benz", "Mercedes-Benz logos", "Mercedes-Benz automobiles"]},
    {"doc_id": "suzuki", "name_zh": "铃木 Suzuki", "name_en": "Suzuki",
     "commons_categories": ["Suzuki", "Suzuki logos", "Suzuki motorcycles", "Suzuki automobiles"]},
    {"doc_id": "tesla", "name_zh": "特斯拉 Tesla", "name_en": "Tesla",
     "commons_categories": ["Tesla, Inc.", "Tesla automobiles", "Tesla logos"]},
    {"doc_id": "toyota", "name_zh": "丰田汽车", "name_en": "Toyota",
     "commons_categories": ["Toyota", "Toyota logos", "Toyota automobiles"]},
    {"doc_id": "triumph", "name_zh": "凯旋摩托 / 黛安芬", "name_en": "Triumph",
     "commons_categories": ["Triumph Motorcycles", "Triumph Bonneville"],
     "exclude_tokens": ["arc_de_triomphe", "triumphal_arch", "roman_triumph"]},
    {"doc_id": "volkswagen", "name_zh": "大众汽车", "name_en": "Volkswagen",
     "commons_categories": ["Volkswagen", "Volkswagen logos", "Volkswagen automobiles"]},
    {"doc_id": "new_holland", "name_zh": "纽荷兰农机", "name_en": "New Holland",
     "commons_categories": ["New Holland Agriculture", "New Holland tractors"]},
    {"doc_id": "goodyear", "name_zh": "固特异轮胎", "name_en": "Goodyear",
     "commons_categories": ["Goodyear Tire and Rubber Company", "Goodyear Blimp", "Goodyear tires"]},
    {"doc_id": "hells_angles_motorcycle", "name_zh": "地狱天使机车俱乐部", "name_en": "Hells Angels Motorcycle Club",
     "commons_categories": ["Hells Angels"], "commons_search": [("Hells Angels", 20)]},
    {"doc_id": "bp", "name_zh": "英国石油 BP", "name_en": "BP",
     "commons_categories": ["BP", "BP logos", "BP petrol stations"],
     "exclude_tokens": ["blood_pressure", "base_pair", "boiling_point"]},
    {"doc_id": "gulf", "name_zh": "海湾石油", "name_en": "Gulf Oil",
     "commons_categories": ["Gulf Oil", "Gulf Racing"], "commons_search": [("Gulf Oil logo", 15)],
     "exclude_tokens": ["persian_gulf", "gulf_of_mexico", "gulf_stream"]},
    {"doc_id": "shell", "name_zh": "壳牌石油 Shell", "name_en": "Shell",
     "commons_categories": ["Shell plc", "Shell logos", "Shell petrol stations"],
     "exclude_tokens": ["seashell", "artillery_shell", "tortoise", "mollusc", "unix_shell"]},
    {"doc_id": "fender", "name_zh": "芬达乐器 Fender", "name_en": "Fender",
     "commons_categories": ["Fender Musical Instruments Corporation", "Fender Stratocaster", "Fender Telecaster"]},
    {"doc_id": "gopro_logoauto", "name_zh": "GoPro 运动相机", "name_en": "GoPro",
     "commons_categories": ["GoPro", "GoPro cameras"]},
    {"doc_id": "milwaukeetool", "name_zh": "密尔沃基电动工具", "name_en": "Milwaukee Tool",
     "commons_categories": ["Milwaukee Electric Tool"], "commons_search": [("Milwaukee Tool", 25)]},
    {"doc_id": "mitsubishipencil", "name_zh": "三菱铅笔 uni", "name_en": "Mitsubishi Pencil",
     "commons_categories": ["Mitsubishi Pencil", "Uni-ball"], "commons_search": [("Uni-ball", 20)]},
    {"doc_id": "samsung_phonecase", "name_zh": "三星 Samsung", "name_en": "Samsung",
     "commons_categories": ["Samsung", "Samsung Galaxy", "Samsung logos"]},
    {"doc_id": "whirlpool", "name_zh": "惠而浦家电", "name_en": "Whirlpool",
     "commons_categories": ["Whirlpool Corporation", "Whirlpool appliances"],
     "exclude_tokens": ["galaxy", "m51", "nebula", "river", "rapids"]},
    {"doc_id": "windows", "name_zh": "微软 Windows", "name_en": "Microsoft Windows",
     "commons_categories": ["Microsoft Windows", "Windows logos", "Windows 11", "Windows 10"],
     "exclude_tokens": ["stained_glass", "church_window", "cathedral", "rose_window"]},

    # --- Batch 3: Food / Drink / Consumer / Media / Transport / Sports Gear (31 brands) ---
    {"doc_id": "beck_s", "name_zh": "贝克啤酒", "name_en": "Beck's",
     "commons_categories": ["Beck's Brewery", "Beck's beer"]},
    {"doc_id": "budweiser", "name_zh": "百威啤酒", "name_en": "Budweiser",
     "commons_categories": ["Budweiser", "Budweiser logos"]},
    {"doc_id": "cohiba", "name_zh": "高希霸 Cohiba", "name_en": "Cohiba",
     "commons_categories": ["Cohiba"], "commons_search": [("Cohiba cigar", 20)]},
    {"doc_id": "corona", "name_zh": "科罗娜啤酒", "name_en": "Corona",
     "commons_categories": ["Corona (beer)"], "commons_search": [("Corona Extra beer", 20)],
     "exclude_tokens": ["coronavirus", "covid", "solar_corona", "eclipse", "toyota_corona"]},
    {"doc_id": "dominos", "name_zh": "达美乐披萨", "name_en": "Domino's Pizza",
     "commons_categories": ["Domino's Pizza", "Domino's Pizza logos"]},
    {"doc_id": "guinness", "name_zh": "健力士黑啤", "name_en": "Guinness",
     "commons_categories": ["Guinness", "Guinness Storehouse", "Guinness logos"]},
    {"doc_id": "haribotitle", "name_zh": "哈瑞宝小熊软糖 Haribo", "name_en": "Haribo",
     "commons_categories": ["Haribo", "Haribo Goldbears"]},
    {"doc_id": "jim_beam", "name_zh": "占边波本威士忌", "name_en": "Jim Beam",
     "commons_categories": ["Jim Beam"]},
    {"doc_id": "mandms", "name_zh": "mandms", "name_en": "mandms",
     "commons_categories": ["M&M's", "M&M's World"]},
    {"doc_id": "mcdonald", "name_zh": "麦当劳 McDonald's", "name_en": "McDonald's",
     "commons_categories": ["McDonald's", "McDonald's logos", "McDonald's food"]},
    {"doc_id": "molson_coors", "name_zh": "莫尔森库尔斯啤酒", "name_en": "Molson Coors / Miller",
     "commons_categories": ["Molson Coors", "Miller Brewing Company", "Coors Brewing Company"]},
    {"doc_id": "monsterenergy", "name_zh": "monsterenergy", "name_en": "monsterenergy",
     "commons_categories": ["Monster Energy", "Monster Energy logos"]},
    {"doc_id": "pepsi", "name_zh": "百事可乐", "name_en": "Pepsi",
     "commons_categories": ["Pepsi", "Pepsi logos", "Pepsi cans"]},
    {"doc_id": "purina", "name_zh": "普瑞纳宠物粮", "name_en": "Purina",
     "commons_categories": ["Nestlé Purina PetCare", "Purina"], "commons_search": [("Purina", 20)]},
    {"doc_id": "starbucks", "name_zh": "星巴克", "name_en": "Starbucks",
     "commons_categories": ["Starbucks", "Starbucks logos", "Starbucks cups"]},
    {"doc_id": "sunlight", "name_zh": "Sunlight 品牌", "name_en": "Sunlight",
     "commons_categories": ["Sunlight (cleaning product)"], "commons_search": [("Sunlight soap", 20)],
     "exclude_tokens": ["sunset", "sunrise", "forest", "landscape", "clouds"]},
    {"doc_id": "butterfly", "name_zh": "Butterfly 乒乓球 / 蝴蝶商标", "name_en": "Butterfly",
     "commons_categories": ["Tamasu"], "commons_search": [("Butterfly table tennis", 25)],
     "exclude_tokens": ["monarch", "caterpillar", "lepidoptera", "insect", "moth", "garden"]},
    {"doc_id": "scott", "name_zh": "SCOTT 自行车与户外", "name_en": "SCOTT",
     "commons_categories": ["Scott Sports", "Scott bicycles"], "commons_search": [("Scott Sports bicycle", 20)],
     "exclude_tokens": ["walter_scott", "robert_falcon_scott", "ridley_scott", "travis_scott"]},
    {"doc_id": "shimano", "name_zh": "shimano", "name_en": "shimano",
     "commons_categories": ["Shimano", "Shimano bicycle components"]},
    {"doc_id": "wilson", "name_zh": "威尔胜体育 Wilson", "name_en": "Wilson",
     "commons_categories": ["Wilson Sporting Goods"], "commons_search": [("Wilson tennis", 20), ("Wilson basketball", 15)],
     "exclude_tokens": ["woodrow_wilson", "owen_wilson", "brian_wilson", "harold_wilson"]},
    {"doc_id": "asmodee", "name_zh": "asmodee", "name_en": "asmodee",
     "commons_categories": ["Asmodee"], "commons_search": [("Asmodee", 20)]},
    {"doc_id": "mega", "name_zh": "MEGA 积木 / 商标", "name_en": "MEGA",
     "commons_categories": ["Mega Brands", "Mega Bloks"], "commons_search": [("Mega Construx", 15)],
     "exclude_tokens": ["megalodon", "megabyte", "megahertz"]},
    {"doc_id": "panini_0325quanliang", "name_zh": "帕尼尼球星卡 Panini", "name_en": "Panini",
     "commons_categories": ["Panini Group"], "commons_search": [("Panini sticker", 20)],
     "exclude_tokens": ["sandwich", "bread", "grill"]},
    {"doc_id": "transportforlondon", "name_zh": "伦敦交通局 TfL", "name_en": "Transport for London",
     "commons_categories": ["Transport for London", "London Underground roundels", "TfL logos"]},
    {"doc_id": "usmc", "name_zh": "美国海军陆战队 USMC", "name_en": "United States Marine Corps",
     "commons_categories": ["United States Marine Corps", "Eagle, Globe, and Anchor", "United States Marine Corps logos"]},
    {"doc_id": "hilton", "name_zh": "希尔顿酒店", "name_en": "Hilton",
     "commons_categories": ["Hilton Hotels & Resorts", "Hilton logos"]},
    {"doc_id": "thenewyorker", "name_zh": "纽约客杂志", "name_en": "The New Yorker",
     "commons_categories": ["The New Yorker"], "itunes_media": [("The New Yorker", ("ebook", "software"), 15)]},
    {"doc_id": "vogue", "name_zh": "VOGUE 杂志", "name_en": "VOGUE",
     "commons_categories": ["Vogue (magazine)"], "itunes_media": [("Vogue", ("ebook", "software"), 15)]},
    {"doc_id": "wickedtrademark", "name_zh": "魔法坏女巫（商标）Wicked", "name_en": "Wicked",
     "commons_categories": ["Wicked (musical)"], "itunes_media": [("Wicked", ("movie", "album", "ebook"), 25)]},
    {"doc_id": "men_of_mayhem", "name_zh": "混沌之子 / Men of Mayhem", "name_en": "Men of Mayhem",
     "itunes_media": [("Sons of Anarchy", ("tvSeason", "album", "ebook"), 25)],
     "commons_categories": ["Sons of Anarchy"]},
    {"doc_id": "bigfoot", "name_zh": "大脚怪 Bigfoot 商标", "name_en": "Bigfoot",
     "commons_categories": ["Bigfoot (truck)", "Bigfoot"], "commons_search": [("Bigfoot monster truck", 20)]},

    # --- Batch 4: Luxury Fashion / Watches / Jewelry (24 brands) ---
    {"doc_id": "alexandermcqueen", "name_zh": "亚历山大·麦昆", "name_en": "Alexander McQueen",
     "vam_query": "Alexander McQueen", "met_query": "Alexander McQueen", "match_tokens": ["mcqueen"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Alexander McQueen", "wp_tokens": ["mcqueen"],
     "commons_categories": ["Alexander McQueen"]},
    {"doc_id": "ami", "name_zh": "AMI Paris", "name_en": "AMI Paris",
     "commons_search": [("AMI Paris", 15)], "flickr_tags": [("amiparis", ["ami"], 15)],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "AMI Paris", "wp_tokens": ["ami"]},
    {"doc_id": "balenciaga", "name_zh": "巴黎世家", "name_en": "Balenciaga",
     "vam_query": "Balenciaga", "met_query": "Balenciaga", "match_tokens": ["balenciaga"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Balenciaga", "wp_tokens": ["balenciaga"],
     "commons_categories": ["Balenciaga"]},
    {"doc_id": "balmain", "name_zh": "巴尔曼", "name_en": "Balmain",
     "vam_query": "Balmain", "met_query": "Balmain", "match_tokens": ["balmain"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Balmain", "wp_tokens": ["balmain"],
     "commons_categories": ["Balmain"]},
    {"doc_id": "burberry", "name_zh": "博柏利", "name_en": "Burberry",
     "vam_query": "Burberry", "met_query": "Burberry", "match_tokens": ["burberry"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Burberry", "wp_tokens": ["burberry"],
     "commons_categories": ["Burberry"]},
    {"doc_id": "celine", "name_zh": "思琳 Celine", "name_en": "Celine",
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Celine", "wp_tokens": ["celine"],
     "commons_categories": ["Celine (brand)"]},
    {"doc_id": "chanel", "name_zh": "香奈儿", "name_en": "Chanel",
     "vam_query": "Chanel", "met_query": "Chanel", "match_tokens": ["chanel"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Chanel", "wp_tokens": ["chanel"],
     "commons_categories": ["Chanel", "Chanel handbags"]},
    {"doc_id": "chloe", "name_zh": "蔻依 Chloe", "name_en": "Chloe",
     "vam_query": "Chloe", "met_query": "Chloe", "match_tokens": ["chloe", "chloé"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Chloe", "wp_tokens": ["chloe", "chloé"],
     "commons_categories": ["Chloé"]},
    {"doc_id": "dior", "name_zh": "迪奥", "name_en": "Dior",
     "vam_query": "Christian Dior", "met_query": "Christian Dior", "match_tokens": ["dior"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Dior", "wp_tokens": ["dior"],
     "commons_categories": ["Christian Dior", "Dior handbags"]},
    {"doc_id": "dsquared2", "name_zh": "Dsquared2", "name_en": "Dsquared2",
     "commons_categories": ["Dsquared2"], "commons_search": [("Dsquared2", 20)],
     "flickr_tags": [("dsquared2", ["dsquared2"], 20)]},
    {"doc_id": "hermes", "name_zh": "爱马仕", "name_en": "Hermès",
     "vam_query": "Hermes", "met_query": "Hermes", "match_tokens": ["hermes", "hermès"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Hermes", "wp_tokens": ["hermes", "hermès"],
     "commons_categories": ["Hermès", "Birkin bag"]},
    {"doc_id": "loewe", "name_zh": "罗意威", "name_en": "Loewe",
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Loewe", "wp_tokens": ["loewe"],
     "commons_categories": ["Loewe (fashion brand)"]},
    {"doc_id": "louisvuitton", "name_zh": "louisvuitton", "name_en": "louisvuitton",
     "vam_query": "Louis Vuitton", "met_query": "Louis Vuitton", "match_tokens": ["vuitton"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Louis Vuitton", "wp_tokens": ["vuitton"],
     "commons_categories": ["Louis Vuitton", "Louis Vuitton bags"]},
    {"doc_id": "maison_margiela", "name_zh": "马丁·马吉拉", "name_en": "Maison Margiela",
     "vam_query": "Margiela", "met_query": "Margiela", "match_tokens": ["margiela"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Margiela", "wp_tokens": ["margiela"],
     "commons_categories": ["Maison Margiela"]},
    {"doc_id": "mcm", "name_zh": "MCM 奢华皮具", "name_en": "MCM",
     "wp_sites": WP_LUXURY_SITES, "wp_query": "MCM", "wp_tokens": ["mcm"],
     "commons_categories": ["MCM Worldwide"]},
    {"doc_id": "miumiu", "name_zh": "缪缪 Miu Miu", "name_en": "Miu Miu",
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Miu Miu", "wp_tokens": ["miu miu"],
     "commons_categories": ["Miu Miu"]},
    {"doc_id": "moschino", "name_zh": "莫斯奇诺 Moschino", "name_en": "Moschino",
     "vam_query": "Moschino", "met_query": "Moschino", "match_tokens": ["moschino"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Moschino", "wp_tokens": ["moschino"],
     "commons_categories": ["Moschino"]},
    {"doc_id": "prada", "name_zh": "普拉达 Prada", "name_en": "Prada",
     "vam_query": "Prada", "met_query": "Prada", "match_tokens": ["prada"],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Prada", "wp_tokens": ["prada"],
     "commons_categories": ["Prada", "Prada bags"]},
    {"doc_id": "stoneisland", "name_zh": "stoneisland", "name_en": "stoneisland",
     "wp_sites": WP_SNEAKER_SITES, "wp_query": "Stone Island", "wp_tokens": ["stone island"],
     "commons_categories": ["Stone Island"], "flickr_tags": [("stoneisland", ["stone"], 20)]},
    {"doc_id": "swarovski", "name_zh": "施华洛世奇", "name_en": "Swarovski",
     "commons_categories": ["Swarovski", "Swarovski Kristallwelten"], "commons_search": [("Swarovski crystal", 20)]},
    {"doc_id": "tiffany_co", "name_zh": "蒂芙尼", "name_en": "Tiffany & Co.",
     "vam_query": "Tiffany", "met_query": "Tiffany & Co.", "match_tokens": ["tiffany"],
     "commons_categories": ["Tiffany & Co."]},
    {"doc_id": "van_cleef_arpels", "name_zh": "梵克雅宝", "name_en": "Van Cleef & Arpels",
     "vam_query": "Van Cleef", "met_query": "Van Cleef & Arpels", "match_tokens": ["van cleef"],
     "commons_categories": ["Van Cleef & Arpels"]},
    {"doc_id": "vetements", "name_zh": "Vetements 潮流时装", "name_en": "Vetements",
     "commons_categories": ["Vetements"], "commons_search": [("Vetements fashion", 15)],
     "wp_sites": WP_LUXURY_SITES, "wp_query": "Vetements", "wp_tokens": ["vetements"]},
    {"doc_id": "vivienne_westwood", "name_zh": "薇薇安·威斯特伍德", "name_en": "Vivienne Westwood",
     "vam_query": "Vivienne Westwood", "met_query": "Vivienne Westwood", "match_tokens": ["westwood"],
     "commons_categories": ["Vivienne Westwood"]},

    # --- Batch 5: Apparel / Footwear / Eyewear / Mass Fashion (21 brands) ---
    {"doc_id": "banana_republic", "name_zh": "Banana Republic", "name_en": "Banana Republic",
     "commons_categories": ["Banana Republic"], "commons_search": [("Banana Republic", 15)]},
    {"doc_id": "calvin_klein", "name_zh": "Calvin Klein (CK)", "name_en": "Calvin Klein (CK)",
     "vam_query": "Calvin Klein", "met_query": "Calvin Klein", "match_tokens": ["calvin klein"],
     "commons_categories": ["Calvin Klein"]},
    {"doc_id": "champion", "name_zh": "Champion", "name_en": "Champion",
     "commons_categories": ["Champion (sportswear)"], "commons_search": [("Champion hoodie", 15), ("Champion sportswear", 15)],
     "exclude_tokens": ["trophy", "medal", "championship", "dog_show", "boxing_champion"]},
    {"doc_id": "converseallstar", "name_zh": "converseallstar", "name_en": "converseallstar",
     "wp_sites": WP_SNEAKER_SITES, "wp_query": "Converse", "wp_tokens": ["converse"],
     "commons_categories": ["Converse (shoe company)", "Chuck Taylor All-Stars"]},
    {"doc_id": "costadelmar_costa", "name_zh": "Costa Del Mar 偏光太阳镜", "name_en": "Costa Del Mar",
     "commons_search": [("Costa Del Mar sunglasses", 15)], "flickr_tags": [("costadelmar", ["costa"], 15)]},
    {"doc_id": "dc_shoes", "name_zh": "DC Shoes", "name_en": "DC Shoes",
     "commons_categories": ["DC Shoes"], "commons_search": [("DC Shoes", 20)]},
    {"doc_id": "ecco", "name_zh": "爱步 ECCO", "name_en": "ECCO",
     "commons_categories": ["ECCO"], "commons_search": [("ECCO shoes", 20)]},
    {"doc_id": "gant", "name_zh": "GANT 休闲男装", "name_en": "GANT",
     "commons_categories": ["Gant (brand)"], "commons_search": [("GANT clothing", 15)]},
    {"doc_id": "gap", "name_zh": "盖璞 Gap", "name_en": "Gap",
     "commons_categories": ["Gap Inc."], "commons_search": [("Gap hoodie", 15), ("Gap logo", 15)],
     "exclude_tokens": ["generation_gap", "water_gap", "mountain_gap", "spark_gap", "band_gap"]},
    {"doc_id": "guess", "name_zh": "GUESS", "name_en": "GUESS",
     "commons_categories": ["Guess (clothing)"], "commons_search": [("Guess jeans", 15), ("Guess bag", 15)]},
    {"doc_id": "hollister", "name_zh": "hollister", "name_en": "hollister",
     "commons_categories": ["Hollister Co."], "commons_search": [("Hollister Co", 15)]},
    {"doc_id": "lacoste", "name_zh": "法国鳄鱼 Lacoste", "name_en": "Lacoste",
     "commons_categories": ["Lacoste", "Lacoste polo shirts"], "commons_search": [("Lacoste", 20)]},
    {"doc_id": "newbalance", "name_zh": "新百伦 New Balance", "name_en": "New Balance",
     "wp_sites": WP_SNEAKER_SITES, "wp_query": "New Balance", "wp_tokens": ["new balance"],
     "commons_categories": ["New Balance", "New Balance shoes"]},
    {"doc_id": "nike", "name_zh": "耐克", "name_en": "Nike",
     "wp_sites": WP_SNEAKER_SITES, "wp_query": "Nike", "wp_tokens": ["nike"],
     "commons_categories": ["Nike, Inc.", "Nike shoes", "Nike logos"]},
    {"doc_id": "nike_jordan", "name_zh": "乔丹", "name_en": "Nike Jordan",
     "wp_sites": WP_SNEAKER_SITES, "wp_query": "Air Jordan", "wp_tokens": ["jordan"],
     "commons_categories": ["Air Jordan"]},
    {"doc_id": "oakley", "name_zh": "欧克利", "name_en": "Oakley",
     "commons_categories": ["Oakley, Inc.", "Oakley sunglasses"], "commons_search": [("Oakley sunglasses", 20)]},
    {"doc_id": "patagonia", "name_zh": "巴塔哥尼亚 Patagonia", "name_en": "Patagonia",
     "commons_categories": ["Patagonia (clothing)"], "commons_search": [("Patagonia jacket", 20)],
     "exclude_tokens": ["glacier", "andes", "mountains", "national_park", "chile", "argentina"]},
    {"doc_id": "ralph_lauren", "name_zh": "拉夫劳伦", "name_en": "Ralph Lauren",
     "vam_query": "Ralph Lauren", "met_query": "Ralph Lauren", "match_tokens": ["ralph lauren"],
     "commons_categories": ["Ralph Lauren Corporation", "Polo Ralph Lauren"]},
    {"doc_id": "shein_mark", "name_zh": "希音 SHEIN", "name_en": "SHEIN",
     "commons_categories": ["Shein"], "commons_search": [("Shein", 15)]},
    {"doc_id": "supreme", "name_zh": "Supreme", "name_en": "Supreme",
     "wp_sites": WP_SNEAKER_SITES, "wp_query": "Supreme", "wp_tokens": ["supreme"],
     "commons_categories": ["Supreme (brand)"],
     "exclude_tokens": ["supreme_court", "supreme_leader", "justice"]},
    {"doc_id": "tommy_hilfiger", "name_zh": "Tommy Hilfiger", "name_en": "Tommy Hilfiger",
     "commons_categories": ["Tommy Hilfiger"], "commons_search": [("Tommy Hilfiger", 20)]},
]


# ---------------------------------------------------------------------------
# Baseline Snapshot Loader
# ---------------------------------------------------------------------------
def _load_snapshot_state() -> tuple[dict[str, dict[str, Any]], set[str], set[str], dict[str, int]]:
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

    counts = {k: len(v) for k, v in uniq_match_by_root.items()}
    return docs, seen_shas, existing_asset_ids, counts


def audit_targets() -> dict[str, Any]:
    docs, _, _, counts = _load_snapshot_state()
    seen_ids = set()
    dups = []
    missing = []
    bad_cat = []
    total_need = 0
    for t in TARGETS:
        pid = t["doc_id"]
        if pid in seen_ids:
            dups.append(pid)
        seen_ids.add(pid)
        d = docs.get(pid)
        if not d:
            missing.append(pid)
        elif d.get("category_type") != "brand_trademark":
            bad_cat.append((pid, d.get("category_type")))
        total_need += max(0, 64 - counts.get(pid, 0))
    return {"targets": len(TARGETS), "dups": dups, "missing": missing, "bad_cat": bad_cat, "total_need_to_64": total_need}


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


# ---------------------------------------------------------------------------
# Brand Fetchers
# ---------------------------------------------------------------------------
def _fetch_shopify_catalog(ip_doc_id: str, title_zh: str, base_url: str, sname: str, limit: int = 66) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    for page in (1, 2):
        try:
            data = _http_get_json(f"{base_url}/products.json?limit=60&page={page}", timeout=10)
        except Exception:
            break
        prods = data.get("products") or []
        if not prods:
            break
        for p in prods:
            ptitle = (p.get("title") or "").strip()
            handle = p.get("handle") or ""
            surl = f"{base_url}/products/{handle}" if handle else base_url
            for im in (p.get("images") or [])[:2]:
                u = im.get("src") or ""
                if u.startswith("//"):
                    u = "https:" + u
                if not u.startswith("https://"):
                    continue
                if "cdn.shopify.com" in u and "width=" not in u:
                    u += ("&" if "?" in u else "?") + "width=800"
                if u in seen_u:
                    continue
                seen_u.add(u)
                out.append({
                    "doc_id": ip_doc_id, "kind": "product", "kind_label": "官方商品图",
                    "label": f"{title_zh} · {ptitle[:36]}", "image_url": u, "source_url": surl, "source_name": sname,
                })
                if len(out) >= limit:
                    return out
    return out[:limit]


def _fetch_vtex_products(ip_doc_id: str, title_zh: str, base_url: str, sname: str, limit: int = 50) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    for start in range(0, 100, 50):
        try:
            items = _http_get_json(f"{base_url}/api/catalog_system/pub/products/search?_from={start}&_to={start + 49}", timeout=12)
        except Exception:
            break
        if not isinstance(items, list) or not items:
            break
        for prod in items:
            pname = (prod.get("productName") or title_zh).strip()
            purl = prod.get("link") or base_url
            if not purl.startswith("https://"):
                purl = f"{base_url}/{prod.get('linkText', '')}/p"
            for sku in (prod.get("items") or [])[:1]:
                for im in (sku.get("images") or [])[:1]:
                    u = im.get("imageUrl") or ""
                    if u.startswith("https://") and u not in seen_u:
                        seen_u.add(u)
                        out.append({"doc_id": ip_doc_id, "kind": "product", "kind_label": "官方产品图",
                                    "label": f"{title_zh} · {pname[:36]}", "image_url": u, "source_url": purl, "source_name": sname})
                        if len(out) >= limit:
                            return out
    return out[:limit]


def _fetch_vam_museum(ip_doc_id: str, title_zh: str, query: str, match_tokens: list[str], limit: int = 25) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    bad_types = ("print", "drawing", "photograph", "magazine", "poster", "fashion plate", "sketch", "watercolour", "illustration")
    try:
        data = _http_get_json(f"https://api.vam.ac.uk/v2/objects/search?q={urllib.parse.quote_plus(query)}&images_exist=1&page_size=35", timeout=10)
    except Exception:
        return []
    for r in data.get("records") or []:
        otype = (r.get("objectType") or "").lower()
        if any(bt in otype for bt in bad_types):
            continue
        title = (r.get("_primaryTitle") or r.get("objectType") or "").strip()
        maker = (r.get("_primaryMaker", {}).get("name") or "").lower()
        if match_tokens and not any(t in title.lower() or t in maker for t in match_tokens):
            continue
        img_id = r.get("_primaryImageId") or ""
        sys_num = r.get("systemNumber") or ""
        if not img_id or not sys_num:
            continue
        out.append({
            "doc_id": ip_doc_id, "kind": "museum_object", "kind_label": "V&A 馆藏实物",
            "label": f"{title_zh} · {(title or otype)[:34]}",
            "image_url": f"https://framemark.vam.ac.uk/collections/{img_id}/full/!800,800/0/default.jpg",
            "source_url": f"https://collections.vam.ac.uk/item/{sys_num}/", "source_name": "V&A Museum",
        })
        if len(out) >= limit:
            break
    return out


def _fetch_met_museum(ip_doc_id: str, title_zh: str, query: str, match_tokens: list[str], limit: int = 20) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        data = _http_get_json(f"https://collectionapi.metmuseum.org/public/collection/v1/search?hasImages=true&q={urllib.parse.quote_plus(query)}", timeout=10)
    except Exception:
        return []
    for oid in (data.get("objectIDs") or [])[:30]:
        try:
            obj = _http_get_json(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}", timeout=8)
        except Exception:
            continue
        u = obj.get("primaryImageSmall") or obj.get("primaryImage") or ""
        surl = obj.get("objectURL") or ""
        title = (obj.get("title") or "").strip()
        designer = (obj.get("artistDisplayName") or "").lower()
        if not u.startswith("https://") or not surl.startswith("https://"):
            continue
        if match_tokens and not any(t in title.lower() or t in designer for t in match_tokens):
            continue
        out.append({
            "doc_id": ip_doc_id, "kind": "museum_object", "kind_label": "Met 馆藏实物",
            "label": f"{title_zh} · {title[:34]}", "image_url": u, "source_url": surl, "source_name": "The Met",
        })
        if len(out) >= limit:
            break
    return out


def _fetch_wp_fashion(ip_doc_id: str, title_zh: str, sites: list[str], query: str, match_tokens: list[str], limit: int = 30) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    for site in sites:
        try:
            posts = _http_get_json(f"https://{site}/wp-json/wp/v2/posts?search={urllib.parse.quote_plus(query)}&per_page=20&_embed=1", timeout=10)
        except Exception:
            continue
        if not isinstance(posts, list):
            continue
        for p in posts:
            ptitle = html_lib.unescape(((p.get("title") or {}).get("rendered") or "").strip())
            if match_tokens and not any(t in ptitle.lower() for t in match_tokens):
                continue
            media = ((p.get("_embedded") or {}).get("wp:featuredmedia") or [{}])[0]
            u = media.get("source_url") or ""
            link = p.get("link") or ""
            if u.startswith("https://") and link.startswith("https://") and u not in seen_u:
                seen_u.add(u)
                out.append({
                    "doc_id": ip_doc_id, "kind": "editorial_product", "kind_label": "时尚媒体实拍",
                    "label": f"{title_zh} · {ptitle[:34]}", "image_url": u, "source_url": link, "source_name": site,
                })
                if len(out) >= limit:
                    return out
    return out[:limit]


def _fetch_commons_category(ip_doc_id: str, title_zh: str, category: str, exclude_tokens: list[str], limit: int = 24) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    cat_title = category if category.startswith("Category:") else f"Category:{category}"
    url = (
        "https://commons.wikimedia.org/w/api.php?action=query&generator=categorymembers"
        f"&gcmtitle={urllib.parse.quote(cat_title)}&gcmtype=file&gcmlimit=45"
        "&prop=imageinfo&iiprop=url|mime&iiurlwidth=720&format=json"
    )
    try:
        data = _http_get_json(url, timeout=12)
    except Exception:
        return []
    for p in ((data.get("query") or {}).get("pages") or {}).values():
        title = p.get("title") or ""
        tlow = title.lower()
        if any(bt in tlow for bt in COMMONS_BAD_TOKENS) or any(et in tlow for et in exclude_tokens):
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


def _fetch_commons_search(ip_doc_id: str, title_zh: str, query: str, exclude_tokens: list[str], limit: int = 20) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    url = (
        "https://commons.wikimedia.org/w/api.php?action=query&generator=search"
        f"&gsrsearch={urllib.parse.quote_plus(query)}&gsrnamespace=6&gsrlimit=30"
        "&prop=imageinfo&iiprop=url|mime&iiurlwidth=720&format=json"
    )
    try:
        data = _http_get_json(url, timeout=12)
    except Exception:
        return []
    for p in ((data.get("query") or {}).get("pages") or {}).values():
        title = p.get("title") or ""
        tlow = title.lower()
        if any(bt in tlow for bt in COMMONS_BAD_TOKENS) or any(et in tlow for et in exclude_tokens):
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


def _fetch_itunes_media(ip_doc_id: str, title_zh: str, term: str, entities: tuple[str, ...], limit: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    req_tok = [t for t in re.findall(r"[a-z0-9]+", term.lower()) if len(t) >= 3]
    for ent in entities:
        try:
            data = _http_get_json(f"https://itunes.apple.com/search?term={urllib.parse.quote_plus(term)}&entity={ent}&limit=20", timeout=10)
        except Exception:
            continue
        for r in data.get("results") or []:
            tname = (r.get("trackName") or r.get("collectionName") or "").lower()
            if req_tok and not all(t in tname for t in req_tok[:2]):
                continue
            urls: list[str] = []
            art = r.get("artworkUrl512") or r.get("artworkUrl100") or ""
            if art:
                urls.append(re.sub(r"/\d+x\d+bb\.", "/600x600bb.", art))
            if ent == "software":
                urls.extend(list(r.get("screenshotUrls") or [])[:4])
            for u in urls:
                if u and u.startswith("https://") and u not in seen_u:
                    seen_u.add(u)
                    out.append({"doc_id": ip_doc_id, "kind": "official_media_cover", "kind_label": "Apple 官方封面/截图",
                                "label": f"{title_zh} · {(r.get('trackName') or r.get('collectionName') or term)[:38]}",
                                "image_url": u, "source_url": r.get("trackViewUrl") or r.get("collectionViewUrl") or "https://www.apple.com/",
                                "source_name": f"iTunes ({ent})"})
                    if len(out) >= limit:
                        return out
    return out[:limit]


def _gather_target(spec: dict[str, Any]) -> list[dict[str, Any]]:
    pid, zh = spec["doc_id"], spec["name_zh"]
    excl = [t.lower() for t in spec.get("exclude_tokens", [])]
    cands: list[dict[str, Any]] = []

    for base_u, sname in spec.get("shopify_catalogs", []):
        cands.extend(_fetch_shopify_catalog(pid, zh, base_u, sname, limit=68))
    for base_u, sname, lim in spec.get("vtex_stores", []):
        cands.extend(_fetch_vtex_products(pid, zh, base_u, sname, limit=lim))
    if "vam_query" in spec:
        cands.extend(_fetch_vam_museum(pid, zh, spec["vam_query"], spec.get("match_tokens", []), limit=25))
    if "met_query" in spec:
        cands.extend(_fetch_met_museum(pid, zh, spec["met_query"], spec.get("match_tokens", []), limit=20))
    if "wp_sites" in spec:
        cands.extend(_fetch_wp_fashion(pid, zh, spec["wp_sites"], spec["wp_query"], spec.get("wp_tokens", []), limit=35))
    for cat in spec.get("commons_categories", []):
        cands.extend(_fetch_commons_category(pid, zh, cat, excl, limit=24))
    for cq, clim in spec.get("commons_search", []):
        cands.extend(_fetch_commons_search(pid, zh, cq, excl, limit=clim))
    for ftags, ftoks, flim in spec.get("flickr_tags", []):
        cands.extend(_fetch_flickr_public(pid, zh, ftags, ftoks, excl, limit=flim))
    for term, ents, lim in spec.get("itunes_media", []):
        cands.extend(_fetch_itunes_media(pid, zh, term, ents, lim))
    return cands


# ---------------------------------------------------------------------------
# Contact Sheets & Fetch/Apply
# ---------------------------------------------------------------------------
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
    _, seen_sha, existing_asset_ids, base_counts = _load_snapshot_state()

    assets_out: list[dict[str, Any]] = []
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

    for spec in TARGETS:
        pid = spec["doc_id"]
        if only and pid not in only:
            continue
        cur_staged = ip_counts.get(pid, 0)
        goal = max(4, 66 - base_counts.get(pid, 0))
        if cur_staged >= goal:
            continue
        cands = _gather_target(spec)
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
                assets_out.append({
                    "ip_doc_id": pid, "doc_id": pid, "kind": cand["kind"], "kind_label": cand["kind_label"],
                    "label": cand["label"], "work": spec["name_en"], "source_url": cand["source_url"],
                    "image_url": cand["image_url"], "source_name": cand["source_name"],
                    "width": w, "height": h, "sha256": digest, "pack_rel_path": rel_path,
                    "verification": "visual_match", "rights": "reference_only_unverified_reuse",
                })
                ip_counts[pid] = ip_counts.get(pid, 0) + 1
        print(f"[{pid}] done -> staged={ip_counts.get(pid, 0)} (base={base_counts.get(pid, 0)}, total={base_counts.get(pid, 0) + ip_counts.get(pid, 0)}/64)", flush=True)
        for idx, r in enumerate(assets_out):
            r["cell_idx"] = idx
        STAGING_PATH.write_text(json.dumps({"assets": assets_out}, ensure_ascii=False, indent=2), encoding="utf-8")

    sheets = _render_contact_sheets(assets_out, only=only)
    return {"total_staged": len(assets_out), "ip_counts": ip_counts, "sheets_written": len(sheets)}


def status_report() -> dict[str, Any]:
    _, _, _, base_counts = _load_snapshot_state()
    staged_counts: dict[str, int] = {}
    if STAGING_PATH.is_file():
        prev = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
        for r in prev.get("assets", []):
            staged_counts[r["ip_doc_id"]] = staged_counts.get(r["ip_doc_id"], 0) + 1
    rows, shortfalls = [], []
    for t in TARGETS:
        pid = t["doc_id"]
        b, s = base_counts.get(pid, 0), staged_counts.get(pid, 0)
        proj = b + s
        gap = max(0, 64 - proj)
        rows.append({"doc_id": pid, "base": b, "staged": s, "projected": proj, "gap": gap})
        if gap > 0:
            shortfalls.append(pid)
    return {"total_brands": len(TARGETS), "reached_64": len(TARGETS) - len(shortfalls), "shortfalls": shortfalls, "rows": rows}


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def apply_pack(discard_shas: list[str]) -> dict[str, Any]:
    if not STAGING_PATH.is_file():
        raise FileNotFoundError(f"Missing staging file: {STAGING_PATH}")
    _, _, _, base_counts = _load_snapshot_state()
    staging = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
    kept_assets: list[dict[str, Any]] = []
    for row in staging.get("assets", []):
        if any(row["sha256"].startswith(p) for p in discard_shas):
            continue
        kept_assets.append({k: v for k, v in row.items() if k != "cell_idx"})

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
        "pack_id": PACK_ID, "version": "2.0.1",
        "description": "Wave 2 brand expansion: 138 thin active-template brand_trademark macros.",
        "entities": [{"doc_id": pid} for pid in counts],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for fn in ("macros.jsonl", "characters.jsonl", "names.jsonl", "identity_aliases.jsonl", "asset_reassignments.jsonl", "asset_exclusions.jsonl"):
        _write_jsonl(PACK_DIR / fn, [])
    _write_jsonl(PACK_DIR / "assets.jsonl", kept_assets)

    (PACK_DIR / "coverage.json").write_text(json.dumps({
        "pack_id": PACK_ID, "assets_count": len(kept_assets), "counts_by_ip": counts,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        f"# Wave 2 Brand Expansion (`{PACK_ID}`, v2.0.1)\n\n",
        "> **离线随包原图**：本包所有参考图均已随仓库直接附带在 `images/` 目录中（单文件 `< 1.5 MB`），无需联网下载。\n\n",
        f"第二波扩充覆盖 138 个薄弱 `brand_trademark` 模板主档，共挂载 **{len(kept_assets)} 张**参考图。\n\n",
        "| `ip_doc_id` | 名称 | 原有 `match` | 新增参考图 | 合计 |\n|---|---|---:|---:|---:|\n",
    ]
    for s in TARGETS:
        pid = s["doc_id"]
        b, add = base_counts.get(pid, 0), counts.get(pid, 0)
        lines.append(f"| `{pid}` | {s['name_zh']} | {b} | {add} | {b + add} |\n")
    (PACK_DIR / "README.md").write_text("".join(lines), encoding="utf-8")

    return {"assets_kept": len(kept_assets), "orphans_removed": removed_files, "brands_with_new_imgs": len(counts)}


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
