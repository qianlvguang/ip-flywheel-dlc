#!/usr/bin/env python3
"""Build DLC 1.5 (`packs/media_expand_v1_5`) focused on `media_anime_game`.

Modes:
  --audit-targets   Verify zero doc_id collisions for 18 new macros and presence of 16 existing + 2 tail targets.
  --fetch           Download multi-source visuals & character portraits (< 2 MB raw bytes) and render 6x8 sheets.
  --apply           Filter discarded indices, purge orphan images, and emit final pack files + README.md.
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
CODING_ROOT = DLC_ROOT.parent
FLYWHEEL_ROOT = CODING_ROOT / "ip_flywheel"
STORE_DIR = FLYWHEEL_ROOT / "store"
SHEETS_DIR = STORE_DIR / "contact_sheets"

PACK_DIR = DLC_ROOT / "packs" / "media_expand_v1_5"
STAGING_PATH = DLC_ROOT / ".staging_media_v1_5.json"

USER_AGENT = "IPFlywheelDLC/1.5 (https://github.com/qianlvguang/ip-flywheel-dlc)"

# ---------------------------------------------------------------------------
# 18 Brand-New `media_anime_game` Macro IPs
# ---------------------------------------------------------------------------
NEW_MEDIA_MACROS: list[dict[str, Any]] = [
    # 6 Anime (AniList GraphQL)
    {
        "doc_id": "code_geass", "name_zh": "反叛的鲁路修", "name_en": "Code Geass: Lelouch of the Rebellion",
        "aliases": ["Code Geass", "鲁路修", "コードギアス"],
        "summary_text": "日升动画制作、CLAMP 负责角色原案的经典机战权谋动画，核心视觉包括 Geass 飞鸟眼纹、Zero 假面披风与 Knightmare 机体。",
        "source_url": "https://anilist.co/anime/1575",
        "anilist_id": 1575,
    },
    {
        "doc_id": "madoka_magica", "name_zh": "魔法少女小圆", "name_en": "Puella Magi Madoka Magica",
        "aliases": ["魔法少女小圆", "Madoka Magica", "魔法少女まどか☆マギカ"],
        "summary_text": "Shaft 制作、苍树梅人设与剧团狗咖喱魔女空间美术的暗黑系魔法少女代表作，核心元素包括灵魂宝石、丘比与魔女结界。",
        "source_url": "https://anilist.co/anime/9756",
        "anilist_id": 9756,
    },
    {
        "doc_id": "violet_evergarden", "name_zh": "紫罗兰永恒花园", "name_en": "Violet Evergarden",
        "aliases": ["紫罗兰永恒花园", "Violet Evergarden", "ヴァイオレット・エヴァーガーデン"],
        "summary_text": "京都动画制作的自动手记人偶题材动画，核心视觉包括薇尔莉特的机械义手、翡翠胸针、蓝白洋装与复古打字机。",
        "source_url": "https://anilist.co/anime/21827",
        "anilist_id": 21827,
    },
    {
        "doc_id": "cyberpunk_edgerunners", "name_zh": "赛博朋克：边缘行者", "name_en": "Cyberpunk: Edgerunners",
        "aliases": ["边缘行者", "Cyberpunk Edgerunners", "サイバーパンク エッジランナーズ"],
        "summary_text": "Trigger 扳机社制作的《赛博朋克2077》衍生动画，核心视觉包括大卫的黄色救援夹克、斯安威斯坦义体脊椎与露西霓虹剪影。",
        "source_url": "https://anilist.co/anime/120377",
        "anilist_id": 120377,
    },
    {
        "doc_id": "overlord", "name_zh": "不死者之王", "name_en": "Overlord",
        "aliases": ["Overlord", "骨王", "オーバーロード"],
        "summary_text": "丸山黄金原作的异世界奇幻动画，围绕纳萨力克地下大坟墓与骷髅魔法咏唱者安兹·乌尔·恭展开。",
        "source_url": "https://anilist.co/anime/20832",
        "anilist_id": 20832,
    },
    {
        "doc_id": "slime_tensura", "name_zh": "关于我转生变成史莱姆这档事", "name_en": "That Time I Got Reincarnated as a Slime",
        "aliases": ["转生史莱姆", "利姆露", "Tensura", "転生したらスライムだった件"],
        "summary_text": "伏濑原作的奇幻轻小说与动画，核心视觉包括半透明水蓝色史莱姆本体与银蓝发金瞳人形利姆露。",
        "source_url": "https://anilist.co/anime/101280",
        "anilist_id": 101280,
    },
    # 8 Game IPs (Steam Storefront + Nintendo/Commons/iTunes)
    {
        "doc_id": "black_myth_wukong", "name_zh": "黑神话：悟空", "name_en": "Black Myth: Wukong",
        "aliases": ["黑神话悟空", "Black Myth Wukong", "天命人"],
        "summary_text": "游戏科学开发的东方魔幻动作角色扮演游戏，以《西游记》为背景，核心视觉包括天命人金箍战甲、如意金箍棒与中式古建妖魔造型。",
        "source_url": "https://store.steampowered.com/app/2358720",
        "steam_appids": [2358720],
    },
    {
        "doc_id": "hollow_knight", "name_zh": "空洞骑士", "name_en": "Hollow Knight",
        "aliases": ["空洞骑士", "Hollow Knight", "小骑士"],
        "summary_text": "Team Cherry 开发的手绘风类银河战士恶魔城游戏，核心视觉包括双角白面具小骑士、骨钉、圣巢虫族与暗蓝地下洞穴。",
        "source_url": "https://store.steampowered.com/app/367520",
        "steam_appids": [367520],
    },
    {
        "doc_id": "monster_hunter", "name_zh": "怪物猎人", "name_en": "Monster Hunter",
        "aliases": ["怪物猎人", "Monster Hunter", "モンハン", "雄火龙", "艾露猫"],
        "summary_text": "卡普空经典狩猎动作游戏系列，核心视觉包括雄火龙、雷狼龙、艾露猫伙伴、大剑/太刀武器与部落图腾图标。",
        "source_url": "https://store.steampowered.com/app/582010",
        "steam_appids": [582010, 2246340],
    },
    {
        "doc_id": "persona_5", "name_zh": "女神异闻录5", "name_en": "Persona 5",
        "aliases": ["P5", "P5R", "Persona 5", "心之怪盗团", "ペルソナ5"],
        "summary_text": "Atlus 开发的都市奇幻 RPG，以高对比度红黑波普 UI、心之怪盗团礼帽徽记、Joker 面具与摩尔加纳为核心视觉。",
        "source_url": "https://store.steampowered.com/app/1687950",
        "steam_appids": [1687950],
    },
    {
        "doc_id": "nier_automata", "name_zh": "尼尔：机械纪元", "name_en": "NieR:Automata",
        "aliases": ["尼尔机械纪元", "NieR Automata", "2B", "9S"],
        "summary_text": "白金工作室与史克威尔艾尼克斯合作开发的动作 RPG，核心视觉包括银发黑裙眼罩人造人 2B、辅助机 Pod 与废墟都市。",
        "source_url": "https://store.steampowered.com/app/524220",
        "steam_appids": [524220],
    },
    {
        "doc_id": "baldurs_gate_3", "name_zh": "博德之门3", "name_en": "Baldur's Gate 3",
        "aliases": ["博德之门3", "BG3", "Baldur's Gate 3"],
        "summary_text": "拉瑞安工作室基于龙与地下城 5E 规则开发的 CRPG，核心视觉包括夺心魔触手徽记、影心、阿斯代伦与二十面骰。",
        "source_url": "https://store.steampowered.com/app/1086940",
        "steam_appids": [1086940],
    },
    {
        "doc_id": "stardew_valley", "name_zh": "星露谷物语", "name_en": "Stardew Valley",
        "aliases": ["星露谷物语", "Stardew Valley", "祝尼魔"],
        "summary_text": "ConcernedApe 开发的像素风农场模拟 RPG，核心视觉包括苹果状小精灵祝尼魔、鹈鹕镇木牌、像素农作物与蓝色鸡。",
        "source_url": "https://store.steampowered.com/app/413150",
        "steam_appids": [413150],
    },
    {
        "doc_id": "splatoon", "name_zh": "斯普拉遁", "name_en": "Splatoon",
        "aliases": ["喷射战士", "Splatoon", "スプラトゥーン", "鱿鱼娘"],
        "summary_text": "任天堂开发的第三人称涂地射击游戏系列，核心视觉包括荧光墨水喷溅、乌贼/章鱼人形角色 Inkling 与潮流街头服饰。",
        "source_url": "https://en.wikipedia.org/wiki/Splatoon",
        "commons_categories": ["Splatoon"],
        "itunes_software": "Splatoon",
        "openverse": ("Splatoon Nintendo", ["splatoon"]),
    },
    # 4 Tokusatsu / Character / Toy IPs
    {
        "doc_id": "kamen_rider", "name_zh": "假面骑士", "name_en": "Kamen Rider",
        "aliases": ["假面骑士", "Kamen Rider", "仮面ライダー", "蒙面超人"],
        "summary_text": "东映与石森章太郎创立的日本特摄英雄系列，核心视觉包括复眼昆虫头盔、变身腰带与骑士飞踢。",
        "source_url": "https://commons.wikimedia.org/wiki/Category:Kamen_Rider",
        "tvmaze_query": "Kamen Rider",
        "commons_categories": ["Kamen Rider"],
    },
    {
        "doc_id": "tamagotchi", "name_zh": "拓麻歌子", "name_en": "Tamagotchi",
        "aliases": ["拓麻歌子", "电子宠物", "Tamagotchi", "たまごっち"],
        "summary_text": "万代推出的蛋形掌上电子宠物系列，核心视觉包括彩色蛋形液晶外壳、三按键与像素风宠物麻美吉。",
        "source_url": "https://commons.wikimedia.org/wiki/Category:Tamagotchi",
        "commons_categories": ["Tamagotchi"],
        "itunes_software": "Tamagotchi",
    },
    {
        "doc_id": "sylvanian_families", "name_zh": "森林家族", "name_en": "Sylvanian Families",
        "aliases": ["森林家族", "Sylvanian Families", "Calico Critters", "シルバニアファミリー"],
        "summary_text": "Epoch 推出的植绒动物微缩人偶与小屋玩具系列，核心视觉包括巧克力兔家族、红顶二层木屋与田园家具。",
        "source_url": "https://commons.wikimedia.org/wiki/Category:Sylvanian_Families",
        "commons_categories": ["Sylvanian Families"],
        "itunes_software": "Sylvanian Families",
    },
    {
        "doc_id": "mofusand", "name_zh": "猫福珊迪", "name_en": "mofusand",
        "aliases": ["猫福珊迪", "mofusand", "モフサンド", "鲨鱼猫"],
        "summary_text": "日本插画家ぢゅの创作的人气猫咪角色 IP，核心视觉包括戴着鲨鱼头套的鲨鱼猫、炸虾猫与甜点猫。",
        "source_url": "https://mofusand-info.jp/",
        "html_pages": [("https://mofusand-info.jp/", "mofusand 公式"), ("https://mofusand-mofumarket.jp/", "mofusand もふもふマーケット")],
        "itunes_software": "mofusand",
    },
    # --- 9 Flagship AniList Anime ---
    {
        "doc_id": "steins_gate", "name_zh": "命运石之门", "name_en": "Steins;Gate",
        "aliases": ["命运石之门", "Steins;Gate", "シュタインズ・ゲート"],
        "summary_text": "5pb. 与 Nitroplus 推出的时间跳跃科幻冒险作品，核心视觉包括冈部伦太郎白大褂、牧濑红莉栖与未来道具研究所。",
        "source_url": "https://anilist.co/anime/9253",
        "anilist_id": 9253,
    },
    {
        "doc_id": "mob_psycho_100", "name_zh": "灵能百分百", "name_en": "Mob Psycho 100",
        "aliases": ["灵能百分百", "路人超能100", "Mob Psycho 100", "モブサイコ100"],
        "summary_text": "ONE 原作、骨头社制作的热血超能力动画，核心视觉包括影山茂夫锅盖头、灵幻新隆与小酒窝。",
        "source_url": "https://anilist.co/anime/21507",
        "anilist_id": 21507,
    },
    {
        "doc_id": "vinland_saga", "name_zh": "冰海战记", "name_en": "Vinland Saga",
        "aliases": ["冰海战记", "海盗战记", "Vinland Saga", "ヴィンランド・サガ"],
        "summary_text": "幸村诚原作的维京历史题材动画，核心视觉包括托尔芬双匕首、阿谢拉特与北欧长船。",
        "source_url": "https://anilist.co/anime/101348",
        "anilist_id": 101348,
    },
    {
        "doc_id": "dr_stone", "name_zh": "石纪元", "name_en": "Dr. STONE",
        "aliases": ["石纪元", "新石纪", "Dr. STONE", "ドクターストーン"],
        "summary_text": "稻垣理一郎与 Boichi 创作的科学复兴冒险动画，核心视觉包括石神千空葱头白大褂、石化裂纹与科学王国。",
        "source_url": "https://anilist.co/anime/105333",
        "anilist_id": 105333,
    },
    {
        "doc_id": "kill_la_kill", "name_zh": "斩服少女", "name_en": "Kill la Kill",
        "aliases": ["斩服少女", "双斩少女", "Kill la Kill", "キルラキル"],
        "summary_text": "TRIGGER 制作的热血动作动画，核心视觉包括缠流子赤黑神衣鲜血、片太刀剪与鬼龙院皋月。",
        "source_url": "https://anilist.co/anime/18679",
        "anilist_id": 18679,
    },
    {
        "doc_id": "gurren_lagann", "name_zh": "天元突破红莲螺岩", "name_en": "Gurren Lagann",
        "aliases": ["天元突破", "天元突破红莲螺岩", "Gurren Lagann", "天元突破グレンラガン"],
        "summary_text": "GAINAX 制作的超级系机器人动画，核心视觉包括西蒙、卡米纳墨镜与红莲螺岩钻头机甲。",
        "source_url": "https://anilist.co/anime/2001",
        "anilist_id": 2001,
    },
    {
        "doc_id": "kaguya_sama", "name_zh": "辉夜大小姐想让我告白", "name_en": "Kaguya-sama: Love Is War",
        "aliases": ["辉夜大小姐想让我告白", "辉夜大小姐", "Kaguya-sama", "かぐや様は告らせたい"],
        "summary_text": "赤坂明原作的校园恋爱喜剧动画，核心视觉包括四宫辉夜红丝带、白银御行学生会制服与藤原千花。",
        "source_url": "https://anilist.co/anime/101921",
        "anilist_id": 101921,
    },
    {
        "doc_id": "made_in_abyss", "name_zh": "来自深渊", "name_en": "Made in Abyss",
        "aliases": ["来自深渊", "Made in Abyss", "メイドインアビス"],
        "summary_text": "土笔章人原作的奇幻探险动画，核心视觉包括莉可红笛、雷格机械臂与娜娜奇毛茸茸造型。",
        "source_url": "https://anilist.co/anime/97986",
        "anilist_id": 97986,
    },
    {
        "doc_id": "mushoku_tensei", "name_zh": "无职转生", "name_en": "Mushoku Tensei: Jobless Reincarnation",
        "aliases": ["无职转生", "Mushoku Tensei", "無職転生"],
        "summary_text": "理不尽な孫の手原作的异世界奇幻动画，核心视觉包括鲁迪乌斯、洛琪希尖帽法杖与艾莉丝。",
        "source_url": "https://anilist.co/anime/108465",
        "anilist_id": 108465,
    },
    # --- 15 Flagship Steam Games ---
    {
        "doc_id": "elden_ring", "name_zh": "艾尔登法环", "name_en": "Elden Ring",
        "aliases": ["艾尔登法环", "老头环", "Elden Ring", "エルデンリング"],
        "summary_text": "FromSoftware 开发的开放世界动作 RPG，核心视觉包括黄金树、玛莲妮亚女武神头盔与交界地。",
        "source_url": "https://store.steampowered.com/app/1245620",
        "steam_appids": [1245620],
    },
    {
        "doc_id": "sekiro", "name_zh": "只狼：影逝二度", "name_en": "Sekiro: Shadows Die Twice",
        "aliases": ["只狼", "只狼：影逝二度", "Sekiro", "SEKIRO"],
        "summary_text": "FromSoftware 开发的战国忍者动作游戏，核心视觉包括独臂狼忍义手、楔丸太刀与苇名城。",
        "source_url": "https://store.steampowered.com/app/814380",
        "steam_appids": [814380],
    },
    {
        "doc_id": "dark_souls", "name_zh": "黑暗之魂", "name_en": "Dark Souls",
        "aliases": ["黑暗之魂", "黑魂", "Dark Souls", "DARK SOULS"],
        "summary_text": "FromSoftware 开创魂系品类的黑暗奇幻动作 RPG 系列，核心视觉包括篝火螺旋剑、骑士盔甲与亚诺尔隆德。",
        "source_url": "https://store.steampowered.com/app/374320",
        "steam_appids": [374320, 570940],
    },
    {
        "doc_id": "the_witcher", "name_zh": "巫师", "name_en": "The Witcher",
        "aliases": ["巫师", "巫师3", "The Witcher", "The Witcher 3"],
        "summary_text": "CD PROJEKT RED 开发的奇幻开放世界 RPG 系列，核心视觉包括白狼杰洛特双剑、狼学派徽章与希里。",
        "source_url": "https://store.steampowered.com/app/292030",
        "steam_appids": [292030],
    },
    {
        "doc_id": "red_dead_redemption", "name_zh": "荒野大镖客", "name_en": "Red Dead Redemption",
        "aliases": ["荒野大镖客", "大表哥", "Red Dead Redemption", "RDR2"],
        "summary_text": "Rockstar Games 开发的美国西部题材开放世界动作游戏，核心视觉包括亚瑟·摩根牛仔剪影与夕阳荒野。",
        "source_url": "https://store.steampowered.com/app/1174180",
        "steam_appids": [1174180, 2668510],
    },
    {
        "doc_id": "god_of_war", "name_zh": "战神", "name_en": "God of War",
        "aliases": ["战神", "God of War", "奎托斯"],
        "summary_text": "圣莫尼卡工作室开发的神话动作冒险系列，核心视觉包括奎托斯红纹光头、利维坦之斧与阿特柔斯。",
        "source_url": "https://store.steampowered.com/app/1593500",
        "steam_appids": [1593500, 2322010],
    },
    {
        "doc_id": "resident_evil", "name_zh": "生化危机", "name_en": "Resident Evil",
        "aliases": ["生化危机", "恶灵古堡", "Resident Evil", "BIOHAZARD"],
        "summary_text": "卡普空开发的生存恐怖经典系列，核心视觉包括保护伞红白标志、里昂与克莱尔、浣熊市。",
        "source_url": "https://store.steampowered.com/app/2050650",
        "steam_appids": [2050650, 883710, 1196590],
    },
    {
        "doc_id": "devil_may_cry", "name_zh": "鬼泣", "name_en": "Devil May Cry",
        "aliases": ["鬼泣", "恶魔猎人", "Devil May Cry", "DMC"],
        "summary_text": "卡普空开发的华丽动作砍杀系列，核心视觉包括但丁红风衣白发双枪、维吉尔阎魔刀与尼禄。",
        "source_url": "https://store.steampowered.com/app/601150",
        "steam_appids": [601150],
    },
    {
        "doc_id": "hades", "name_zh": "哈迪斯", "name_en": "Hades",
        "aliases": ["哈迪斯", "黑帝斯", "Hades"],
        "summary_text": "Supergiant Games 开发的希腊神话 Roguelike 动作游戏，核心视觉包括扎格列欧斯火焰脚印与手绘冥界立绘。",
        "source_url": "https://store.steampowered.com/app/1145360",
        "steam_appids": [1145360, 1145350],
    },
    {
        "doc_id": "cuphead", "name_zh": "茶杯头", "name_en": "Cuphead",
        "aliases": ["茶杯头", "Cuphead"],
        "summary_text": "Studio MDHR 开发的 1930 年代橡皮管卡通风格横版射击游戏，核心视觉包括红裤茶杯头与蓝裤马克杯人。",
        "source_url": "https://store.steampowered.com/app/268910",
        "steam_appids": [268910],
    },
    {
        "doc_id": "celeste", "name_zh": "蔚蓝", "name_en": "Celeste",
        "aliases": ["蔚蓝", "Celeste"],
        "summary_text": "Maddy Makes Games 开发的像素风高难度平台跳跃游戏，核心视觉包括红发玛德琳、草莓与雪山塞莱斯特。",
        "source_url": "https://store.steampowered.com/app/504230",
        "steam_appids": [504230],
    },
    {
        "doc_id": "terraria", "name_zh": "泰拉瑞亚", "name_en": "Terraria",
        "aliases": ["泰拉瑞亚", "Terraria"],
        "summary_text": "Re-Logic 开发的 2D 像素沙盒冒险游戏，核心视觉包括像素大树、史莱姆、克苏鲁之眼与地下洞窟。",
        "source_url": "https://store.steampowered.com/app/105600",
        "steam_appids": [105600],
    },
    {
        "doc_id": "palworld", "name_zh": "幻兽帕鲁", "name_en": "Palworld",
        "aliases": ["幻兽帕鲁", "Palworld", "パルワールド"],
        "summary_text": "Pocketpair 开发的开放世界生物收集生存建造游戏，核心视觉包括捣蛋猫、疾旋鼬与帕鲁球。",
        "source_url": "https://store.steampowered.com/app/1623730",
        "steam_appids": [1623730],
    },
    {
        "doc_id": "helldivers_2", "name_zh": "绝地潜兵2", "name_en": "HELLDIVERS 2",
        "aliases": ["绝地潜兵2", "地狱潜者2", "HELLDIVERS 2"],
        "summary_text": "Arrowhead 开发的第三人称合作科幻射击游戏，核心视觉包括黑黄披风绝地潜兵头盔、空投舱与超级地球。",
        "source_url": "https://store.steampowered.com/app/553850",
        "steam_appids": [553850],
    },
    {
        "doc_id": "elder_scrolls", "name_zh": "上古卷轴", "name_en": "The Elder Scrolls",
        "aliases": ["上古卷轴", "老滚", "天际", "The Elder Scrolls", "Skyrim"],
        "summary_text": "Bethesda 开发的奇幻开放世界 RPG 系列，核心视觉包括天际抓根宝铁盔、帝国龙徽与塔姆瑞尔大陆。",
        "source_url": "https://store.steampowered.com/app/489830",
        "steam_appids": [489830, 306130],
    },
    # --- 8 More Flagship AniList Anime ---
    {
        "doc_id": "your_lie_in_april", "name_zh": "四月是你的谎言", "name_en": "Your Lie in April",
        "aliases": ["四月是你的谎言", "四谎", "Your Lie in April", "四月は君の嘘"],
        "summary_text": "新川直司原作、A-1 Pictures 制作的音乐青春动画，核心视觉包括有马公生钢琴、宫园薰小提琴与樱花。",
        "source_url": "https://anilist.co/anime/20665",
        "anilist_id": 20665,
    },
    {
        "doc_id": "angel_beats", "name_zh": "Angel Beats!", "name_en": "Angel Beats!",
        "aliases": ["Angel Beats!", "天使的心跳"],
        "summary_text": "麻枝准原作、P.A.WORKS 制作的死后世界校园动画，核心视觉包括立华奏银发天使翼、音无结弦与死后世界战线。",
        "source_url": "https://anilist.co/anime/6547",
        "anilist_id": 6547,
    },
    {
        "doc_id": "toradora", "name_zh": "龙与虎", "name_en": "Toradora!",
        "aliases": ["龙与虎", "Toradora!", "とらドラ！"],
        "summary_text": "竹宫悠由子原作、J.C.STAFF 制作的校园恋爱喜剧动画，核心视觉包括逢坂大河掌中萌虎与高须龙儿。",
        "source_url": "https://anilist.co/anime/4224",
        "anilist_id": 4224,
    },
    {
        "doc_id": "psycho_pass", "name_zh": "心理测量者", "name_en": "PSYCHO-PASS",
        "aliases": ["心理测量者", "PSYCHO-PASS", "サイコパス"],
        "summary_text": "虚渊玄编剧、Production I.G 制作的赛博朋克刑侦动画，核心视觉包括支配者变形枪、常守朱与狡啮慎也。",
        "source_url": "https://anilist.co/anime/13601",
        "anilist_id": 13601,
    },
    {
        "doc_id": "fate_zero", "name_zh": "Fate/Zero", "name_en": "Fate/Zero",
        "aliases": ["Fate/Zero", "命运/零", "FZ"],
        "summary_text": "虚渊玄执笔、ufotable 制作的第四次圣杯战争奇幻动画，核心视觉包括卫宫切嗣、阿尔托莉雅黑西装与吉尔伽美什。",
        "source_url": "https://anilist.co/anime/10087",
        "anilist_id": 10087,
    },
    {
        "doc_id": "assassination_classroom", "name_zh": "暗杀教室", "name_en": "Assassination Classroom",
        "aliases": ["暗杀教室", "章鱼老师", "Assassination Classroom", "暗殺教室"],
        "summary_text": "松井优征原作的校园动作喜剧动画，核心视觉包括黄色圆头触手杀老师、潮田渚与赤羽业。",
        "source_url": "https://anilist.co/anime/20755",
        "anilist_id": 20755,
    },
    {
        "doc_id": "haikyuu", "name_zh": "排球少年！！", "name_en": "Haikyu!!",
        "aliases": ["排球少年", "排球少年！！", "Haikyu!!", "ハイキュー!!"],
        "summary_text": "古馆春一原作、Production I.G 制作的热血排球动画，核心视觉包括日向翔阳橙黑乌野10号球衣与影山飞雄。",
        "source_url": "https://anilist.co/anime/20464",
        "anilist_id": 20464,
    },
    {
        "doc_id": "parasyte", "name_zh": "寄生兽", "name_en": "Parasyte -the maxim-",
        "aliases": ["寄生兽", "生命的准则", "Parasyte", "寄生獣"],
        "summary_text": "岩明均原作、MADHOUSE 制作的科幻惊悚动画，核心视觉包括泉新一右手变形小右（米奇）与眼镜造型。",
        "source_url": "https://anilist.co/anime/20623",
        "anilist_id": 20623,
    },
    # --- 8 More Flagship Steam Games ---
    {
        "doc_id": "doom_eternal", "name_zh": "毁灭战士：永恒", "name_en": "DOOM Eternal",
        "aliases": ["毁灭战士：永恒", "DOOM Eternal", "毁灭战士"],
        "summary_text": "id Software 开发的第一人称恶魔射击游戏，核心视觉包括毁灭战士绿色执政官装甲、袖剑与双管霰弹枪。",
        "source_url": "https://store.steampowered.com/app/782330",
        "steam_appids": [782330],
    },
    {
        "doc_id": "ori_blind_forest", "name_zh": "奥日与黑暗森林", "name_en": "Ori and the Blind Forest",
        "aliases": ["奥日与黑暗森林", "精灵与森林", "Ori", "Ori and the Will of the Wisps"],
        "summary_text": "Moon Studios 开发的唯美奇幻银河城平台游戏，核心视觉包括发光白色守护精灵奥日与尼布尔森林。",
        "source_url": "https://store.steampowered.com/app/387290",
        "steam_appids": [387290, 1057090],
    },
    {
        "doc_id": "dead_cells", "name_zh": "死亡细胞", "name_en": "Dead Cells",
        "aliases": ["死亡细胞", "重生细胞", "Dead Cells"],
        "summary_text": "Motion Twin 开发的像素风 Roguelite 银河城动作游戏，核心视觉包括火焰独眼细胞头囚犯与红围巾。",
        "source_url": "https://store.steampowered.com/app/588650",
        "steam_appids": [588650],
    },
    {
        "doc_id": "slay_the_spire", "name_zh": "杀戮尖塔", "name_en": "Slay the Spire",
        "aliases": ["杀戮尖塔", "Slay the Spire"],
        "summary_text": "MegaCrit 开发的卡牌构筑 Roguelike 策略游戏，核心视觉包括铁甲战士、静默猎手与高耸尖塔。",
        "source_url": "https://store.steampowered.com/app/646570",
        "steam_appids": [646570],
    },
    {
        "doc_id": "disco_elysium", "name_zh": "极乐迪斯科", "name_en": "Disco Elysium",
        "aliases": ["极乐迪斯科", "Disco Elysium"],
        "summary_text": "ZA/UM 开发的厚重油画风侦探角色扮演游戏，核心视觉包括哈里·杜博阿与金·曷城橙色飞行员夹克。",
        "source_url": "https://store.steampowered.com/app/632470",
        "steam_appids": [632470],
    },
    {
        "doc_id": "subnautica", "name_zh": "深海迷航", "name_en": "Subnautica",
        "aliases": ["深海迷航", "美丽水世界", "Subnautica"],
        "summary_text": "Unknown Worlds 开发的异星深海生存建造游戏，核心视觉包括独眼巨人号潜艇、海蛾号与死神利维坦。",
        "source_url": "https://store.steampowered.com/app/264710",
        "steam_appids": [264710],
    },
    {
        "doc_id": "outer_wilds", "name_zh": "星际拓荒", "name_en": "Outer Wilds",
        "aliases": ["星际拓荒", "Outer Wilds"],
        "summary_text": "Mobius Digital 开发的时间循环太空探索解谜游戏，核心视觉包括四眼哈斯人宇航员、木炉星篝火与星系。",
        "source_url": "https://store.steampowered.com/app/753640",
        "steam_appids": [753640],
    },
    {
        "doc_id": "risk_of_rain_2", "name_zh": "雨中冒险2", "name_en": "Risk of Rain 2",
        "aliases": ["雨中冒险2", "Risk of Rain 2"],
        "summary_text": "Hopoo Games 开发的 3D 第三人称合作 Roguelike 射击游戏，核心视觉包括圆头盔突击队员与外星传送门。",
        "source_url": "https://store.steampowered.com/app/632360",
        "steam_appids": [632360],
    },
]

# ---------------------------------------------------------------------------
# 33 Existing 1-Image Thin `media_anime_game` Macro IPs
# ---------------------------------------------------------------------------
THIN_MEDIA_MACROS: list[dict[str, Any]] = [
    {"doc_id": "your_name", "name_zh": "你的名字。", "name_en": "Your Name", "anilist_id": 21519},
    {"doc_id": "suzume", "name_zh": "铃芽之旅", "name_en": "Suzume", "anilist_id": 142770},
    {"doc_id": "weathering_with_you", "name_zh": "天气之子", "name_en": "Weathering with You", "anilist_id": 106286},
    {"doc_id": "a_silent_voice", "name_zh": "声之形", "name_en": "A Silent Voice", "anilist_id": 20954},
    {"doc_id": "ghost_in_the_shell", "name_zh": "攻壳机动队", "name_en": "Ghost in the Shell", "anilist_id": 43},
    {"doc_id": "ultraman", "name_zh": "奥特曼", "name_en": "Ultraman", "tvmaze_query": "Ultraman", "commons_categories": ["Ultraman"]},
    {"doc_id": "final_fantasy", "name_zh": "最终幻想", "name_en": "Final Fantasy", "steam_appids": [1462040, 2515020]},
    {"doc_id": "assassins_creed", "name_zh": "刺客信条", "name_en": "Assassin's Creed", "steam_appids": [2208920, 3035570]},
    {"doc_id": "grand_theft_auto", "name_zh": "侠盗猎车手", "name_en": "Grand Theft Auto (GTA)", "steam_appids": [271590]},
    {"doc_id": "halo", "name_zh": "光环", "name_en": "Halo", "steam_appids": [1240440, 976730]},
    {"doc_id": "metal_gear", "name_zh": "合金装备", "name_en": "Metal Gear Solid", "steam_appids": [287700, 2417610]},
    {"doc_id": "portal", "name_zh": "传送门", "name_en": "Portal", "steam_appids": [620, 400]},
    {"doc_id": "peppa_pig", "name_zh": "小猪佩奇", "name_en": "Peppa Pig", "tvmaze_query": "Peppa Pig"},
    {"doc_id": "kung_fu_panda", "name_zh": "功夫熊猫", "name_en": "Kung Fu Panda", "tvmaze_query": "Kung Fu Panda", "itunes_software": "Kung Fu Panda"},
    {"doc_id": "house_of_the_dragon", "name_zh": "龙之家族", "name_en": "House of the Dragon", "tvmaze_query": "House of the Dragon"},
    {"doc_id": "sherlock_bbc", "name_zh": "神探夏洛克", "name_en": "Sherlock", "tvmaze_query": "Sherlock"},
    {"doc_id": "chiikawa", "name_zh": "吉伊卡哇", "name_en": "Chiikawa", "anilist_id": 140842},
    {"doc_id": "half_life", "name_zh": "半条命", "name_en": "Half-Life", "steam_appids": [220, 546560]},
    {"doc_id": "team_fortress", "name_zh": "军团要塞", "name_en": "Team Fortress", "steam_appids": [440]},
    {"doc_id": "diablo", "name_zh": "暗黑破坏神", "name_en": "Diablo", "steam_appids": [2344520]},
    {"doc_id": "megaman", "name_zh": "洛克人", "name_en": "Mega Man", "steam_appids": [742300, 363440]},
    {"doc_id": "arcane", "name_zh": "英雄联盟：双城之战", "name_en": "Arcane", "tvmaze_query": "Arcane"},
    {"doc_id": "hazbin_hotel", "name_zh": "地狱客栈", "name_en": "Hazbin Hotel", "tvmaze_query": "Hazbin Hotel"},
    {"doc_id": "squid_game", "name_zh": "鱿鱼游戏", "name_en": "Squid Game", "tvmaze_query": "Squid Game"},
    {"doc_id": "wednesday", "name_zh": "星期三", "name_en": "Wednesday", "tvmaze_query": "Wednesday"},
    {"doc_id": "the_big_bang_theory", "name_zh": "生活大爆炸", "name_en": "The Big Bang Theory", "tvmaze_query": "The Big Bang Theory"},
    {"doc_id": "scoobydoo", "name_zh": "史酷比", "name_en": "Scooby-Doo", "tvmaze_query": "Scooby-Doo"},
    {"doc_id": "sesame_street", "name_zh": "芝麻街", "name_en": "Sesame Street", "tvmaze_query": "Sesame Street"},
    {"doc_id": "x_men", "name_zh": "X战警", "name_en": "X-Men", "tvmaze_query": "X-Men '97"},
    {"doc_id": "batman", "name_zh": "蝙蝠侠", "name_en": "Batman", "tvmaze_query": "Batman: The Animated Series"},
    {"doc_id": "superman", "name_zh": "超人", "name_en": "Superman", "tvmaze_query": "Superman & Lois"},
    {"doc_id": "avengers", "name_zh": "复仇者联盟", "name_en": "The Avengers", "tvmaze_query": "The Avengers: Earth's Mightiest Heroes"},
    {"doc_id": "spider_man", "name_zh": "蜘蛛侠", "name_en": "Spider-Man", "tvmaze_query": "Spider-Man: The Animated Series"},
]


def _load_all_docs() -> dict[str, dict[str, Any]]:
    docs: dict[str, dict[str, Any]] = {}
    for p in (STORE_DIR / "docs.jsonl", DLC_ROOT / "packs" / "server_docs_v1" / "dlc_docs.jsonl"):
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                docs[r["doc_id"]] = r
    return docs


def _load_existing_submodules() -> set[str]:
    ids: set[str] = set()
    for p in (
        STORE_DIR / "docs.jsonl",
        DLC_ROOT / "packs" / "scoped_ips_v1_2" / "characters.jsonl",
        DLC_ROOT / "packs" / "media_depth_v1_3" / "characters.jsonl",
        DLC_ROOT / "packs" / "media_anchors_v1_4" / "characters.jsonl",
    ):
        if p.is_file():
            for l in p.read_text(encoding="utf-8").splitlines():
                if l.strip():
                    ids.add(json.loads(l)["doc_id"])
    return ids


def audit_targets() -> dict[str, Any]:
    docs = _load_all_docs()
    existing_subs = _load_existing_submodules()
    new_collisions = [m["doc_id"] for m in NEW_MEDIA_MACROS if m["doc_id"] in docs]
    thin_missing = [m["doc_id"] for m in THIN_MEDIA_MACROS if m["doc_id"] not in docs]
    thin_bad_cat = [
        m["doc_id"] for m in THIN_MEDIA_MACROS
        if m["doc_id"] in docs and docs[m["doc_id"]].get("category_type") != "media_anime_game"
    ]
    tail_missing = []
    if "line_friends" not in docs:
        tail_missing.append("line_friends")
    if "marvel__shield_hydra" not in existing_subs:
        tail_missing.append("marvel__shield_hydra")
    return {
        "new_macros_count": len(NEW_MEDIA_MACROS),
        "thin_macros_count": len(THIN_MEDIA_MACROS),
        "new_collisions": new_collisions,
        "thin_missing": thin_missing,
        "thin_bad_cat": thin_bad_cat,
        "tail_missing": tail_missing,
    }


# ---------------------------------------------------------------------------
# HTTP & Image Helpers (Strict < 2 MB, Untouched Raw Bytes)
# ---------------------------------------------------------------------------
def _http_get_bytes(url: str, timeout: int = 20, data: bytes | None = None, headers: dict[str, str] | None = None) -> bytes:
    hdrs = {"User-Agent": USER_AGENT, **(headers or {})}
    for attempt in range(3):
        req = urllib.request.Request(url, data=data, headers=hdrs, method="POST" if data else "GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
    raise RuntimeError(f"Failed to fetch {url}")


def _http_get_json(url: str, timeout: int = 20, data: bytes | None = None, headers: dict[str, str] | None = None) -> Any:
    return json.loads(_http_get_bytes(url, timeout=timeout, data=data, headers=headers).decode("utf-8", errors="replace"))


def _download_to_pack(image_url: str, ip_doc_id: str, min_dim: int = 200) -> tuple[str, str, int, int] | None:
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


# ---------------------------------------------------------------------------
# Multi-Source Fetchers: AniList, Steam, TVmaze, Commons, iTunes, HTML, Openverse
# ---------------------------------------------------------------------------
def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return s[:40] or "char"


def _fetch_anilist(ip_doc_id: str, title_zh: str, title_en: str, anilist_id: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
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
    try:
        res = _http_get_json(
            "https://graphql.anilist.co",
            data=payload,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
    except Exception:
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
        sub_id = f"{ip_doc_id}__{_slugify(cname)}"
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


def _fetch_steam(ip_doc_id: str, title_zh: str, appids: list[int], limit: int = 14) -> list[dict[str, Any]]:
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
        for sc in (info.get("screenshots") or [])[:14]:
            # Prefer path_thumbnail (600x338, always <200KB) to keep bundled repo lean & <2MB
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


def _fetch_tvmaze(ip_doc_id: str, title_zh: str, title_en: str, query: str, limit: int = 18) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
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
            sub_id = f"{ip_doc_id}__{_slugify(cname)}"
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


def _fetch_commons_category(ip_doc_id: str, title_zh: str, category: str, limit: int = 10) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "categorymembers",
        "gcmtitle": f"Category:{category}", "gcmtype": "file", "gcmlimit": str(limit + 6),
        "prop": "imageinfo", "iiprop": "url|size|mime", "iiurlwidth": "960",
    })
    try:
        data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{params}")
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(((data.get("query") or {}).get("pages") or {}).values(), key=lambda x: x.get("index", 999)):
        title = p.get("title", "")
        if title.lower().endswith(".svg"):
            continue
        infos = p.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        u = info.get("thumburl") or info.get("url") or ""
        if not u.startswith("https://"):
            continue
        out.append({
            "doc_id": ip_doc_id, "kind": "visual_reference", "kind_label": "视觉参考",
            "label": f"{title_zh} · {title.replace('File:', '')[:56]}", "image_url": u,
            "source_url": info.get("descriptionurl") or u, "source_name": "Wikimedia Commons",
        })
        if len(out) >= limit:
            break
    return out


def _fetch_itunes_software(ip_doc_id: str, title_zh: str, term: str, limit: int = 6) -> list[dict[str, Any]]:
    try:
        data = _http_get_json(f"https://itunes.apple.com/search?term={urllib.parse.quote_plus(term)}&entity=software&limit=4", timeout=16)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for rec in data.get("results") or []:
        tname = rec.get("trackName") or term
        turl = rec.get("trackViewUrl") or "https://apps.apple.com/"
        for u in list(rec.get("screenshotUrls") or []) + [rec.get("artworkUrl512") or ""]:
            if u.startswith("https://"):
                out.append({
                    "doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官方应用视觉",
                    "label": f"{title_zh} · {tname[:48]}", "image_url": u,
                    "source_url": turl, "source_name": "Apple App Store",
                })
                if len(out) >= limit:
                    return out
    return out


def _fetch_html_images(ip_doc_id: str, title_zh: str, page_url: str, source_name: str, limit: int = 8) -> list[dict[str, Any]]:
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
        if any(b in low for b in ("icon", "favicon", "btn_", "button", "arrow", "loading", "sns_", "share")):
            continue
        urls.append(full)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for u in urls:
        if not u.startswith("https://") or u in seen:
            continue
        seen.add(u)
        out.append({
            "doc_id": ip_doc_id, "kind": "key_visual", "kind_label": "官网视觉参考",
            "label": f"{title_zh} · {u.rsplit('/', 1)[-1].split('?')[0][:48]}", "image_url": u,
            "source_url": page_url, "source_name": source_name,
        })
        if len(out) >= limit:
            break
    return out


def _fetch_openverse(ip_doc_id: str, title_zh: str, query: str, tokens: list[str], limit: int = 6) -> list[dict[str, Any]]:
    try:
        data = _http_get_json(f"https://api.openverse.org/v1/images/?q={urllib.parse.quote_plus(query)}&page_size=20", timeout=16)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for rec in data.get("results") or []:
        u = rec.get("url") or ""
        t = (rec.get("title") or "").strip()
        if not u.startswith("https://") or u.lower().endswith(".svg"):
            continue
        if not any(tok in f"{t} {u}".lower() for tok in tokens):
            continue
        out.append({
            "doc_id": ip_doc_id, "kind": "visual_reference", "kind_label": "开放图库参考",
            "label": f"{title_zh} · {t[:52] or query}", "image_url": u,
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


def _render_contact_sheets(items: list[dict[str, Any]], cols: int = 6, rows: int = 8, prefix: str = "dlc_v15_media_") -> list[str]:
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


def _gather_target(spec: dict[str, Any], docs_all: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pid = spec["doc_id"]
    zh = spec.get("name_zh") or (docs_all.get(pid) or {}).get("name_zh", pid)
    en = spec.get("name_en") or (docs_all.get(pid) or {}).get("name_en", pid)
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []

    if "anilist_id" in spec:
        ac, ach = _fetch_anilist(pid, zh, en, spec["anilist_id"])
        cands.extend(ac)
        chars.extend(ach)
    if "steam_appids" in spec:
        cands.extend(_fetch_steam(pid, zh, spec["steam_appids"], limit=14))
    if "tvmaze_query" in spec:
        tc, tch = _fetch_tvmaze(pid, zh, en, spec["tvmaze_query"], limit=18)
        cands.extend(tc)
        chars.extend(tch)
    for cat in spec.get("commons_categories", []):
        cands.extend(_fetch_commons_category(pid, zh, cat, limit=8))
    if "itunes_software" in spec:
        cands.extend(_fetch_itunes_software(pid, zh, spec["itunes_software"], limit=6))
    for purl, sname in spec.get("html_pages", []):
        cands.extend(_fetch_html_images(pid, zh, purl, sname, limit=8))
    if "openverse" in spec:
        oq, otoks = spec["openverse"]
        cands.extend(_fetch_openverse(pid, zh, oq, otoks, limit=6))
    return cands, chars


def fetch_all(only: set[str] | None = None) -> dict[str, Any]:
    docs_all = _load_all_docs()
    existing_subs = _load_existing_submodules()
    all_specs = NEW_MEDIA_MACROS + THIN_MEDIA_MACROS

    assets_out: list[dict[str, Any]] = []
    chars_by_id: dict[str, dict[str, Any]] = {}
    seen_sha: set[str] = set()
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
    elif not only and (PACK_DIR / "assets.jsonl").is_file():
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

    for spec in all_specs:
        pid = spec["doc_id"]
        if only and pid not in only:
            continue
        if not only and ip_counts.get(pid, 0) >= 6:
            continue
        cands, chars = _gather_target(spec, docs_all)
        for ch in chars:
            if ch["doc_id"] not in existing_subs and ch["doc_id"] not in docs_all and ch["doc_id"] not in chars_by_id:
                chars_by_id[ch["doc_id"]] = ch
        for cand in cands:
            dl = _download_to_pack(cand["image_url"], pid)
            if not dl:
                continue
            digest, rel_path, w, h = dl
            if digest in seen_sha:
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
                "work": spec.get("name_en") or (docs_all.get(pid) or {}).get("name_en", pid),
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
        time.sleep(0.15)

    # 2 v1.4 tail items
    if not only or "line_friends" in only:
        for cand in _fetch_commons_category("line_friends", "Line Friends（布朗熊）", "Line Friends", limit=6):
            dl = _download_to_pack(cand["image_url"], "line_friends")
            if dl and dl[0] not in seen_sha:
                seen_sha.add(dl[0])
                assets_out.append({
                    "ip_doc_id": "line_friends", "doc_id": "line_friends", "kind": cand["kind"], "kind_label": cand["kind_label"],
                    "label": cand["label"], "work": "Line Friends", "source_url": cand["source_url"], "image_url": cand["image_url"],
                    "source_name": cand["source_name"], "width": dl[2], "height": dl[3], "sha256": dl[0], "pack_rel_path": dl[1],
                    "verification": "visual_match", "rights": "reference_only_unverified_reuse",
                })
                ip_counts["line_friends"] = ip_counts.get("line_friends", 0) + 1

    if not only or "marvel__shield_hydra" in only:
        for cand in _fetch_openverse("marvel", "神盾局与九头蛇徽章", "Hydra Marvel", ["hydra", "shield", "marvel"], limit=4):
            dl = _download_to_pack(cand["image_url"], "marvel")
            if dl and dl[0] not in seen_sha:
                seen_sha.add(dl[0])
                assets_out.append({
                    "ip_doc_id": "marvel", "doc_id": "marvel__shield_hydra", "kind": "faction_emblem", "kind_label": "阵营徽章",
                    "label": cand["label"], "work": "Marvel", "source_url": cand["source_url"], "image_url": cand["image_url"],
                    "source_name": cand["source_name"], "width": dl[2], "height": dl[3], "sha256": dl[0], "pack_rel_path": dl[1],
                    "verification": "visual_match", "rights": "reference_only_unverified_reuse",
                })
                ip_counts["marvel__shield_hydra"] = ip_counts.get("marvel__shield_hydra", 0) + 1

    for i, r in enumerate(assets_out):
        r["cell_idx"] = i

    STAGING_PATH.write_text(
        json.dumps({"assets": assets_out, "characters": list(chars_by_id.values())}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    new_items = [r for r in assets_out if r["sha256"] not in seeded_shas]
    sheets = _render_contact_sheets(new_items if seeded_shas else assets_out, prefix="dlc_v15_new_" if seeded_shas else "dlc_v15_media_")
    return {
        "total_fetched": len(assets_out),
        "new_fetched": len(new_items),
        "characters_staged": len(chars_by_id),
        "ip_counts": ip_counts,
        "low_ips": [s["doc_id"] for s in all_specs if ip_counts.get(s["doc_id"], 0) < 4],
        "sheets": sheets,
    }


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def apply_pack(discard: set[int]) -> dict[str, Any]:
    staging = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
    kept_assets = [
        {k: v for k, v in r.items() if k != "cell_idx"}
        for r in staging["assets"]
        if r["cell_idx"] not in discard
    ]
    kept_doc_ids = {r["doc_id"] for r in kept_assets}
    kept_chars = [c for c in staging["characters"] if c["doc_id"] in kept_doc_ids]

    # Purge orphan image files
    keep_rel = {r["pack_rel_path"] for r in kept_assets}
    orphans_removed = 0
    if (PACK_DIR / "images").is_dir():
        for f in (PACK_DIR / "images").rglob("*"):
            if f.is_file() and str(f.relative_to(PACK_DIR)) not in keep_rel:
                f.unlink()
                orphans_removed += 1

    docs_all = _load_all_docs()
    entities = [
        {"doc_id": m["doc_id"], "title_zh": m["name_zh"], "title_en": m["name_en"]}
        for m in NEW_MEDIA_MACROS
    ]
    for m in THIN_MEDIA_MACROS:
        d = docs_all[m["doc_id"]]
        entities.append({"doc_id": m["doc_id"], "title_zh": d.get("name_zh", m["name_zh"]), "title_en": d.get("name_en", m["name_en"])})
    entities.append({"doc_id": "line_friends", "title_zh": "Line Friends（布朗熊）", "title_en": "Line Friends"})
    entities.append({"doc_id": "marvel", "title_zh": "漫威", "title_en": "Marvel"})

    PACK_DIR.mkdir(parents=True, exist_ok=True)
    (PACK_DIR / "scope.json").write_text(
        json.dumps({"version": "1.5.0", "schema": "ip_flywheel_scoped_release_v1", "entities": entities}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    macro_rows = [
        {
            "doc_id": m["doc_id"],
            "category_type": "media_anime_game",
            "name_zh": m["name_zh"],
            "name_en": m["name_en"],
            "aliases": m["aliases"],
            "summary_text": m["summary_text"],
            "source_url": m["source_url"],
        }
        for m in NEW_MEDIA_MACROS
    ]
    _write_jsonl(PACK_DIR / "macros.jsonl", macro_rows)
    _write_jsonl(PACK_DIR / "characters.jsonl", kept_chars)
    _write_jsonl(PACK_DIR / "names.jsonl", [])
    _write_jsonl(PACK_DIR / "asset_reassignments.jsonl", [])
    _write_jsonl(PACK_DIR / "asset_exclusions.jsonl", [])
    _write_jsonl(PACK_DIR / "identity_aliases.jsonl", [])
    _write_jsonl(PACK_DIR / "assets.jsonl", kept_assets)

    counts: dict[str, int] = {}
    for r in kept_assets:
        counts[r["ip_doc_id"]] = counts.get(r["ip_doc_id"], 0) + 1
    (PACK_DIR / "coverage.json").write_text(
        json.dumps({
            "version": "1.5.0",
            "new_macros": len(macro_rows),
            "submodules_added": len(kept_chars),
            "assets_by_ip": counts,
            "total_assets": len(kept_assets),
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    readme = [
        "# Media Expand Pack v1.5 (`media_expand_v1_5`)",
        "",
        "> **离线随包原图**：本包所有参考图均已随仓库直接附带在 `images/` 目录中（单文件 `< 2 MB`），无需联网下载。",
        "",
        f"聚焦 `media_anime_game`，新增 **{len(macro_rows)} 个**旗舰动漫/游戏/特摄/潮玩主条目、**{len(kept_chars)} 个**角色子条目，并补厚 **16 个**既有单图薄弱 IP 与 1.4 尾项，共挂载 **{len(kept_assets)} 张**经 `6×8` 拼图视觉审计的参考图。",
        "",
        "| `ip_doc_id` | 名称 | 新增参考图 |",
        "|---|---|---:|",
    ]
    for e in entities:
        readme.append(f"| `{e['doc_id']}` | {e['title_zh']} | {counts.get(e['doc_id'], 0)} |")
    (PACK_DIR / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")

    return {
        "new_macros": len(macro_rows),
        "characters_kept": len(kept_chars),
        "assets_kept": len(kept_assets),
        "orphans_removed": orphans_removed,
        "counts": counts,
    }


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
    parser = argparse.ArgumentParser(description="Build DLC 1.5 media_expand_v1_5 pack.")
    parser.add_argument("--audit-targets", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--only", default="", help="Comma-separated doc_ids for incremental fetch.")
    parser.add_argument("--discard", default="", help="Comma-separated cell indices/ranges to discard.")
    args = parser.parse_args()

    if args.audit_targets:
        res = audit_targets()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        if res["new_collisions"] or res["thin_missing"] or res["thin_bad_cat"] or res["tail_missing"]:
            raise SystemExit(1)
    elif args.fetch:
        only = {x.strip() for x in args.only.split(",") if x.strip()} or None
        print(json.dumps(fetch_all(only), ensure_ascii=False, indent=2))
    elif args.apply:
        print(json.dumps(apply_pack(_parse_indices(args.discard)), ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
