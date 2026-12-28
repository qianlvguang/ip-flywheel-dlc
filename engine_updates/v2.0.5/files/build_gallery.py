#!/usr/bin/env python3
"""Build unified offline/HTTP Swiss Archival Light-Table Island Gallery from ip_flywheel/store/."""
from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

FLYWHEEL_ROOT = Path(__file__).resolve().parent
if str(FLYWHEEL_ROOT) not in sys.path:
    sys.path.insert(0, str(FLYWHEEL_ROOT))

from dlc_scope import apply_scope as _apply_ip_scope
from config import CODING_ROOT, DEFAULT_STORE_DIR, RULE_BINDINGS_DIR, StorePaths
from s2_expand_character_breadth import PHASE1_SCH_IDS, PHASE2_MIHOYO_RECENT_IDS
from s2_roster_benchmark import build_anime_roster_benchmarks, build_game_roster_benchmarks, build_mega_ip_roster_benchmarks, build_roster_benchmarks
from schemas import AUXILIARY_POOLS, CORE_KNOWLEDGE_ISLANDS, file_sha256, read_jsonl, resolve_coding_path

PHASE1_SCH_SET: set[str] = set(PHASE1_SCH_IDS)
PHASE2_MIHOYO_SET: set[str] = set(PHASE2_MIHOYO_RECENT_IDS)

WESTERN_FILM_GAME_IDS: set[str] = {
    "disney", "frozen", "zootopia", "toy_story", "shrek", "star_wars", "avengers",
    "batman", "dc_comics", "lord_of_the_rings", "game_of_thrones", "stranger_things",
    "south_park", "family_guy", "spongebobsquarepants", "super_mario", "adventuretime",
    "paw_patrol", "streetfighter", "peanuts", "tomandjerry", "friends", "startrek",
    "fallout", "godzilla", "warhammer", "trolls", "strawberryshortcake",
    "thesecretlifeofpets", "thesimpsonver2", "dav_pilkey_dogman", "tintin",
    "spirit", "squishmallows", "miffyrabbit", "harry_potter", "spiderman", "x_men",
    "minecraft", "roblox", "fortnite", "league_of_legends", "overwatch", "zelda",
    "sonic_the_hedgehog", "pixar", "dreamworks", "minions", "despicable_me",
}

CATEGORY_LABELS: dict[str, str] = {
    "media_anime_game": "影视 / 动漫 / 游戏",
    "brand_trademark": "实体消费与工业品牌",
    "sports_university": "体育联赛 / 俱乐部 / 高校",
    "official_flag_emblem": "国旗 / 地方旗 / 纹章 / 地图",
    "celebrity_band_artist": "名人 / 乐队 / 视觉艺术家",
    "iconic_product_design": "经典工业与产品造型",
    "culture_art_motifs": "艺术流派与网络文化",
    "tech_software_icons": "软件 / Web 图标冷池",
    "public_visual_primitives": "公共视觉负样本底池",
    "design_patent_product": "外观专利 / 工业设计",
    "subculture_misc": "亚文化 / 视觉符号",
    "broad_domain": "泛化广义类目",
}

INDUSTRY_SECTOR_LABELS: dict[str, str] = {
    "luxury_watch": "奢侈品与腕表",
    "sportswear_outdoor": "运动与户外潮牌",
    "apparel_fashion": "服饰与鞋履",
    "automotive_mobility": "汽车与机车",
    "consumer_electronics_appliances": "消费电子与家电",
    "food_beverage_dining": "食品饮料与餐饮",
    "beauty_personal_care": "美妆与日化",
    "retail_logistics_finance": "零售 / 物流 / 航司 / 金融",
    "industrial_tools_toys_other": "工业工具 / 玩具 / 其他",
}

ERA_LABELS: dict[str, str] = {
    "mihoyo_hoyoverse": "米哈游 HoYoverse 全系",
    "recent_anime_game": "近年热门动漫与二游",
    "classic_anime": "经典 / 老牌动漫",
    "classic_recent_film": "迪士尼与欧美影视 / 动画 / 游戏",
}

DOMAIN_TREE_IDS: list[str] = [
    "vexillology_national_flags",
    "subnational_regional_city_flags",
    "heraldry_system",
    "geo_map_recognition",
    "intl_sports_events",
]

WORKBENCH_BATCH_NAMES = {
    "sch_character_fill_20261201": "SCH 一期缺图补充",
    "sch_official_roster_20261201": "SCH 官方角色名录首批入库",
    "sch_roster_followup_20261201": "SCH 官方角色名录复补",
    "sch_official_gap_fill_20261201": "SCH 官方作品、阵营与角色补录",
    "sch_phase1_character_depth_20261201": "SCH 一期五个 IP 补图",
    "gt_inventory_gap_fill_20261201": "验证清单角色与元素补录",
    "gt_inventory_lettering_fill_20261201": "《我的英雄学院》印字补录",
    "wave_b1_ensemble_games_20261201": "B1 群像与英雄游戏",
    "wave_b2_mihoyo_gacha_20261201": "B2 米哈游与抽卡游戏",
    "wave_b3_gacha_classic_20261201": "B3 抽卡与经典游戏",
    "wave_b4_new_games_20261201": "B4 七款新增游戏",
    "wave_e1_brands_9sectors_20261202": "Wave E1 实体消费品牌 9 行业扩池",
    "wave_e2_multi_island_v1_20261202": "Wave E2 体育 / 名人 / 工业造型 / 文化图腾 V1 扩池",
    "wave_e2_official_bands_20261202": "Wave E2 官网版图与乐队工业造型补充",
}

WORKBENCH_SHEET_BATCHES = {
    "sch_gap_fill_batch_": "sch_official_gap_fill_20261201",
    "wave_b1_games_batch_": "wave_b1_ensemble_games_20261201",
    "wave_b2_games_batch_": "wave_b2_mihoyo_gacha_20261201",
    "wave_b3_games_batch_": "wave_b3_gacha_classic_20261201",
    "wave_b4_games_batch_": "wave_b4_new_games_20261201",
    "wave_e1_brands_batch_": "wave_e1_brands_9sectors_20261202",
    "wave_e2_islands_batch_": "wave_e2_multi_island_v1_20261202",
    "wave_e2b_islands_batch_": "wave_e2_official_bands_20261202",
}


def _workbench_batches(
    store_dir: Path, docs_by_id: dict[str, dict[str, Any]], assets: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[tuple[str, str], str]]:
    """Index applied manifests against current asset IDs and file paths."""
    available = {(a["asset_id"], a["rel_path"]) for a in assets}
    by_asset: dict[tuple[str, str], str] = {}
    batches = []
    for manifest in sorted((store_dir / "crawled").glob("*/verified_candidates.jsonl")):
        batch_dir = manifest.parent
        report_path = next((p for p in (batch_dir / "apply_summary.json", batch_dir / "summary.json") if p.is_file()), None)
        if report_path is None:
            continue
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("batch_id") != batch_dir.name:
            continue
        counted: set[tuple[str, str]] = set()
        franchises: Counter[str] = Counter()
        for row in read_jsonl(manifest):
            key = (row.get("asset_id", ""), row.get("rel_path", ""))
            if key not in available or key in counted:
                continue
            counted.add(key)
            by_asset[key] = batch_dir.name
            did = row.get("proposed_doc_id") or row.get("doc_id") or ""
            doc = docs_by_id.get(did, {})
            mid = row.get("macro_doc_id") or row.get("franchise") or doc.get("parent_doc_id") or did
            if mid:
                franchises[mid] += 1
        batches.append({
            "id": batch_dir.name,
            "name": WORKBENCH_BATCH_NAMES.get(batch_dir.name, report.get("label") or batch_dir.name),
            "at": report.get("applied_at") or report.get("updated_at") or "",
            "images": len(counted),
            "rejects": report.get("rejected_image_candidates", report.get("discarded_visual_audit")),
            "ip_count": len(franchises),
            "ips": [docs_by_id.get(mid, {}).get("name_zh") or mid for mid, _ in franchises.most_common(4)],
        })
    return sorted(batches, key=lambda b: (b["at"], b["id"]), reverse=True), by_asset


def _macro_collections(doc: dict[str, Any], children: list[dict[str, Any]], media_era_by_id: dict[str, str]) -> list[str]:
    did = doc["doc_id"]
    orig = str(doc.get("origin") or "")
    cat = str(doc.get("category_type") or "")
    cols: list[str] = []

    if did in media_era_by_id:
        cols.append(media_era_by_id[did])
    elif orig.startswith("media_catalog:"):
        cols.append(orig.split(":", 1)[1])

    if did in PHASE1_SCH_SET:
        cols.append("phase1_sch")
    if did in PHASE2_MIHOYO_SET:
        cols.append("phase2_mihoyo_recent")
    if doc.get("ip_archetype"):
        cols.append(str(doc["ip_archetype"]))
    if (
        did in WESTERN_FILM_GAME_IDS
        or media_era_by_id.get(did) == "classic_recent_film"
        or (cat == "media_anime_game" and any(k in orig for k in ("film", "western", "disney", "marvel")))
    ):
        cols.append("western_film_game")
        if "classic_recent_film" not in cols:
            cols.append("classic_recent_film")

    if did == "geo_map_recognition" or orig.startswith("geo_events_catalog:") or any(c.get("submodule_type") == "map_outline" for c in children):
        if cat == "official_flag_emblem":
            cols.append("geo_maps")
    if did == "intl_sports_events" or orig == "geo_events_catalog:tournament":
        cols.append("intl_sports")
    if did == "heraldry_system" or "heraldry" in orig or "emblem" in orig or any(c.get("submodule_type") == "heraldry_concept" for c in children):
        cols.append("heraldry")
    if did in ("vexillology_national_flags", "subnational_regional_city_flags") or any(
        k in orig for k in ("swiss_cantons", "european_historic_regions", "global_municipal_flags", "canada_australia_brazil", "international_orgs")
    ) or any(c.get("submodule_type") == "regional_flag" for c in children):
        cols.append("regional_flags")
    if cat == "official_flag_emblem" and did not in ("geo_map_recognition", "heraldry_system"):
        cols.append("official_all")
    if orig in ("assert_pokemon",) or did == "pokemon":
        cols.append("pokemon")
    if "luxury" in orig:
        cols.append("luxury")
    if orig == "datawheel_simple_icons":
        cols.append("simple_icons")
    if cat in ("design_patent_product", "iconic_product_design"):
        cols.append("patent_design")
    if doc.get("design_subtype"):
        cols.append(str(doc["design_subtype"]))
    if doc.get("motif_subtype"):
        cols.append(str(doc["motif_subtype"]))
    if any(orig.startswith(p) for p in ("media_catalog:", "vexillology_heraldry_catalog:", "geo_events_catalog:", "sch96_phase1")):
        cols.append("newly_expanded")

    return list(dict.fromkeys(cols))


def _sheet_group(filename: str) -> str:
    if filename.startswith("dlc_v15_media_"):
        return "DLC v1.5 影视动漫游戏扩池与新增项目核验"
    if filename.startswith("dlc_v16_media_"):
        return "DLC v1.6 重点模板补厚与影视动漫游戏扩池核验"
    if filename.startswith("dlc_v16_deep_"):
        return "DLC v1.6 头部大动漫深度扩容核验"
    if filename.startswith("dlc_v161_media_"):
        return "DLC v1.6.1 八大重点薄弱模板专项补厚核验"
    if filename.startswith("dlc_v14_brands_"):
        return "DLC v1.4 奢侈品与腕表实体视觉核验"
    if filename.startswith("dlc_v14_anchors_"):
        return "DLC v1.4 媒体 IP 阵营与符号锚点核验"
    if filename.startswith("dlc_v1_batch_"):
        return "DLC v1.0 服务端缺失实体补图核验"
    if filename.startswith("wave_e1_brands_batch_"):
        return "Wave E1 实体消费与工业品牌 9 行业扩池核验"
    if filename.startswith("wave_e2_islands_batch_") or filename.startswith("wave_e2b_islands_batch_"):
        return "Wave E2 体育 / 旗帜 / 名人 / 工业造型 / 文化图腾核验"
    if filename.startswith("wave_d1_mega_batch_"):
        return "Wave D1 厂牌大 IP（吉卜力 / 三丽鸥 / 马力欧）核验"
    if filename.startswith("wave_d2_mega_batch_"):
        return "Wave D2 厂牌大 IP（漫威 / DC 漫画）核验"
    if filename.startswith("wave_c1_anime_batch_"):
        return "Wave C1 经典长篇日漫与 GT 角色核验"
    if filename.startswith("wave_c2_anime_batch_"):
        return "Wave C2 经典动漫与欧美 GT 缺口核验"
    if filename.startswith("wave_b1_games_batch_"):
        return "Wave B1 群像游戏全量名录核验"
    if filename.startswith("wave_b2_games_batch_"):
        return "Wave B2 米哈游与抽卡游戏全量核验"
    if filename.startswith("wave_b3_games_batch_"):
        return "Wave B3 抽卡与经典游戏全量核验"
    if filename.startswith("wave_b4_games_batch_"):
        return "Wave B4 高频新增游戏全量核验"
    if filename.startswith("sch_gap_fill_batch_"):
        return "一期 SCH 官方目录补录核验"
    if filename.startswith("hatsune_miku_deep_"):
        return "初音未来本体与多形态精补"
    if filename.startswith("disney_works_"):
        return "迪士尼二级作品与角色扩充"
    if filename.startswith("char_breadth_phase2_"):
        return "二期米哈游与近年日漫/二游扩充"
    if filename.startswith("char_breadth_"):
        return "一期 SCH96 角色与立绘扩展"
    if filename.startswith("media_batch_"):
        return "影视动漫与米哈游"
    if filename.startswith("vex_heraldry_batch_"):
        return "国旗 / 地方旗 / 纹章学"
    if filename.startswith("geo_events_batch_"):
        return "国家版图与国际赛事"
    return "早期模板与补全批次"


def _load_dlc_pack(
    store_dir: Path,
    coding_root: Path,
    thumbs_dir: Path,
    docs_by_id: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, list[dict[str, str]]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Load the configured DLC, the sibling checkout, or the legacy local pack."""
    configured = os.environ.get("IP_FLYWHEEL_DLC_PACK")
    legacy_dir = store_dir.parent / "dlc_packs" / "server_docs_v1"
    checkout_dir = coding_root / "IP-Flywheel-DLC" / "packs" / "server_docs_v1"
    dlc_dir = Path(configured).expanduser().resolve() if configured else legacy_dir
    if not (store_dir / "knowledge.lock.json").is_file() and not configured and store_dir.resolve() == DEFAULT_STORE_DIR and (checkout_dir / "mount_summary.json").is_file():
        dlc_dir = checkout_dir
    resolved = (store_dir / "knowledge.lock.json").is_file()
    if resolved:
        dlc_dir = store_dir / "server"
    summary_path = dlc_dir / "mount_summary.json"
    if not summary_path.is_file():
        return None, None, {}, [], []

    mount_summary = json.loads(summary_path.read_text(encoding="utf-8"))
    dlc_docs = read_jsonl(dlc_dir / "dlc_docs.jsonl")
    dlc_assets = [] if resolved else read_jsonl(dlc_dir / "dlc_assets.jsonl")
    manifest = read_jsonl(dlc_dir / "mount_manifest.jsonl")
    tpl_map_rows = read_jsonl(dlc_dir / "tpl_to_ip_map.jsonl")
    backlog_raw = json.loads((dlc_dir / "dlc_backlog.json").read_text(encoding="utf-8")) if (dlc_dir / "dlc_backlog.json").is_file() else {}

    thumb_jobs: dict[str, Path] = {}
    dlc_doc_by_id = {d["doc_id"]: d for d in dlc_docs}
    asset_stems: list[tuple[dict[str, Any], str]] = []
    for a in dlc_assets:
        owner = dlc_doc_by_id.get(a.get("mounted_doc_id"))
        if a.get("verify_status") != "match" or not owner or a["asset_id"] not in owner.get("mounted_asset_ids", []):
            continue
        rel_path = a.get("pack_rel_path")
        abs_p = (dlc_dir / rel_path).resolve() if rel_path else resolve_coding_path(a["rel_path"], coding_root)
        if rel_path and not abs_p.is_relative_to(dlc_dir.resolve()):
            raise ValueError(f"DLC asset path escapes its pack: {rel_path}")
        if not abs_p.is_file():
            continue
        sha = str(a.get("sha256") or "")[:14]
        stem = f"dlc_{sha or a['asset_id']}"
        thumb_jobs[stem] = abs_p
        asset_stems.append((a, stem))

    rendered_dlc_thumbs: dict[str, str] = {}
    if thumb_jobs:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futs = {pool.submit(_ensure_local_thumb, src_p, thumbs_dir, stem): stem for stem, src_p in thumb_jobs.items()}
            for fut, stem in futs.items():
                rendered_dlc_thumbs[stem], _ = fut.result()

    asset_by_doc: dict[str, str] = {}
    gallery_assets: list[dict[str, Any]] = []
    for asset, stem in asset_stems:
        url = rendered_dlc_thumbs.get(stem, "")
        if not url:
            continue
        asset_by_doc.setdefault(asset["mounted_doc_id"], url)
        gallery_assets.append({
            "id": asset["asset_id"], "doc": asset["mounted_doc_id"], "url": url,
            "sha256": asset["sha256"], "ext": asset.get("ext", ""), "repo": asset.get("source_repo", ""),
            "st": "match", "src": asset.get("source_type", ""), "hint": asset.get("name_hint", ""),
        })

    dlc_docs_compact: list[dict[str, Any]] = []
    for d in dlc_docs:
        did = d["doc_id"]
        url = asset_by_doc.get(did, "")
        dlc_docs_compact.append({
            "id": did,
            "zh": d.get("name_zh", ""),
            "en": d.get("name_en", ""),
            "cat": d.get("category_type", ""),
            "sec": d.get("industry_sector", ""),
            "pack": d.get("dlc_subpack", ""),
            "lvl": d.get("doc_level", "macro"),
            "parent": d.get("parent_doc_id") or "",
            "stype": d.get("submodule_type", ""),
            "sid": d.get("server_doc_id", ""),
            "sum": d.get("summary_text", ""),
            "url": url,
        })

    sdocs_by_root: dict[str, list[dict[str, str]]] = defaultdict(list)
    mount_index: list[dict[str, str]] = []
    for row in manifest:
        st = row.get("mount_status", "")
        tgt = row.get("target_doc_id", "")
        if st in ("mounted_l1", "dlc_created"):
            mount_index.append({
                "sid": row.get("server_doc_id", ""),
                "pref": row.get("source_prefix", ""),
                "name": row.get("name", ""),
                "st": st,
                "tgt": tgt,
                "via": row.get("match_via", ""),
                "p": str(row.get("preview_text") or "")[:80],
            })
        if st == "mounted_l1" and tgt in docs_by_id:
            root_id = docs_by_id[tgt].get("parent_doc_id") or tgt
            bucket = sdocs_by_root[root_id]
            if len(bucket) < 3:
                bucket.append({"id": row.get("server_doc_id", ""), "n": str(row.get("name") or "")[:40]})

    tpl_compact = [
        {
            "tid": t.get("tpl_doc_id", ""),
            "name": t.get("tpl_name", ""),
            "pref": t.get("source_prefix", ""),
            "tgt": t.get("target_doc_id", ""),
            "tzh": t.get("target_name_zh", ""),
            "cat": t.get("target_category", ""),
            "via": t.get("match_method", ""),
        }
        for t in tpl_map_rows
    ]

    backlog_compact = {
        k: {
            "count": int(v.get("count", 0)),
            "samples": list(v.get("items") or [])[:40],
        }
        for k, v in backlog_raw.items()
    }

    dlc_shard = {
        "summary": mount_summary,
        "dlc_docs": dlc_docs_compact,
        "mount_index": mount_index,
        "tpl_map": tpl_compact,
        "backlog": backlog_compact,
    }
    dlc_meta = {
        "available": True,
        "pack_id": "server_docs_v1",
        "url": "shards/dlc_server_docs_v1.js",
        "summary": mount_summary,
    }
    return dlc_meta, dlc_shard, sdocs_by_root, dlc_docs, gallery_assets


def _atomic_copy(src: Path, dest: Path) -> None:
    tmp = dest.with_name(f".{dest.name}.tmp.{os.getpid()}")
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _ensure_local_thumb(src: Path, thumbs_dir: Path, stem: str, max_dim: int = 280) -> tuple[str, bool]:
    """Renders cached WebP thumbnail under thumbs_dir (never emits `..`). Returns (rel_url, used_fallback)."""
    webp_dest = thumbs_dir / f"{stem}.webp"
    src_mtime = src.stat().st_mtime
    if webp_dest.is_file() and webp_dest.stat().st_size > 100 and webp_dest.stat().st_mtime >= src_mtime:
        return f"thumbs/{webp_dest.name}", False

    ext = src.suffix.lower()
    from PIL import Image

    tmp = webp_dest.with_name(f".{webp_dest.name}.tmp.{os.getpid()}")
    try:
        if ext == ".svg":
            import resvg_py

            svg_text = src.read_text(encoding="utf-8", errors="ignore")
            try:
                png_bytes = resvg_py.svg_to_bytes(svg_text, width=max_dim, dpi=96)
            except Exception:
                png_bytes = resvg_py.svg_to_bytes(svg_text, dpi=96)
            with Image.open(io.BytesIO(png_bytes)) as im:
                rgba = im.convert("RGBA")
        else:
            with Image.open(src) as im:
                rgba = im.convert("RGBA")
        if max(rgba.size) > max_dim:
            rgba.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        rgba.save(tmp, format="WEBP", quality=80, method=4)
        os.replace(tmp, webp_dest)
        return f"thumbs/{webp_dest.name}", False
    except Exception:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"无法生成预览，禁止将原件写入图库 {src}") from None


def _ensure_local_sheet(src: Path, dest: Path, max_dim: int = 1400) -> str:
    src_mtime = src.stat().st_mtime
    if dest.is_file() and dest.stat().st_size > 100 and dest.stat().st_mtime >= src_mtime:
        return f"sheets/{dest.name}"

    from PIL import Image

    tmp = dest.with_name(f".{dest.name}.tmp.{os.getpid()}")
    try:
        with Image.open(src) as im:
            rgb = im.convert("RGB")
            if max(rgb.size) > max_dim:
                rgb.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            rgb.save(tmp, format="JPEG", quality=86, optimize=True)
        os.replace(tmp, dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        _atomic_copy(src, dest)
    return f"sheets/{dest.name}"


def build_gallery_payload(
    store_dir: Path = DEFAULT_STORE_DIR,
    coding_root: Path = CODING_ROOT,
) -> tuple[dict[str, Any], dict[str, int]]:
    """Builds the structured JSON payload and local cached thumbnails for the Island gallery."""
    if (store_dir / "knowledge.lock.json").exists():
        from resolve_snapshot import validate
        validate(store_dir.resolve())
    paths = StorePaths(store_dir)
    gallery_dir = paths.gallery_dir
    thumbs_dir = gallery_dir / "thumbs"
    sheets_dir = gallery_dir / "sheets"
    gallery_dir.mkdir(parents=True, exist_ok=True)
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    sheets_dir.mkdir(parents=True, exist_ok=True)

    docs = read_jsonl(paths.docs)
    assets = read_jsonl(paths.assets)
    entity_catalogs: dict[str, dict[str, Any]] = {}
    catalog_dir = store_dir / "catalogs" if (store_dir / "knowledge.lock.json").exists() else gallery_dir / "entity_catalogs"
    for catalog_path in catalog_dir.glob("*.json"):
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        doc_id = catalog["doc_id"]
        if doc_id in entity_catalogs:
            raise ValueError(f"Duplicate entity catalog: {doc_id}")
        entity_catalogs[doc_id] = catalog
    templates_path = paths.templates if paths.templates.is_file() else (RULE_BINDINGS_DIR / "templates_detached.jsonl")
    templates = read_jsonl(templates_path)
    substrates = read_jsonl(paths.substrates)
    reroutes = read_jsonl(paths.reroute_log)
    summary_raw = json.loads(paths.summary.read_text(encoding="utf-8")) if paths.summary.exists() else {}
    pool_plan_data = json.loads(paths.pool_plan.read_text(encoding="utf-8")) if paths.pool_plan.is_file() else None

    roadmap_path = store_dir / "expansion_roadmap.json"
    roadmap_data = json.loads(roadmap_path.read_text(encoding="utf-8")) if roadmap_path.is_file() else None
    backlog_path = store_dir / "breadth_backlog.json"
    backlog_data = json.loads(backlog_path.read_text(encoding="utf-8")) if backlog_path.is_file() else {}
    backlog_by_franchise = backlog_data.get("per_franchise") or {}
    sch_coverage = None
    if (store_dir / "sch_roster_sources.json").is_file():
        report = build_roster_benchmarks(store_dir, coding_root)
        sch_coverage = {k: v for k, v in report.items() if k not in {"observations", "ips"}}
        sch_coverage["ips"] = [
            {**row, "scopes": [{**scope, "missing_count": len(scope["missing"]), "missing": scope["missing"][:6]}
                               for scope in row["scopes"]]}
            for row in report["ips"]
        ]
        sch_coverage["observations_count"] = len(report["observations"])
    game_coverage = None
    if (store_dir / "game_roster_sources.json").is_file():
        g_rep = build_game_roster_benchmarks(store_dir, coding_root)
        if g_rep:
            game_coverage = {k: v for k, v in g_rep.items() if k not in {"observations", "ips"}}
            game_coverage["ips"] = [
                {**row, "scopes": [{**scope, "missing_count": len(scope["missing"]), "missing": scope["missing"][:10]}
                                   for scope in row["scopes"]]}
                for row in g_rep["ips"]
            ]
            game_coverage["observations_count"] = len(g_rep["observations"])
    anime_coverage = None
    if (store_dir / "anime_roster_sources.json").is_file():
        a_rep = build_anime_roster_benchmarks(store_dir, coding_root)
        if a_rep:
            anime_coverage = {k: v for k, v in a_rep.items() if k not in {"observations", "ips"}}
            anime_coverage["ips"] = [
                {**row, "scopes": [{**scope, "missing_count": len(scope["missing"]), "missing": scope["missing"][:10]}
                                   for scope in row["scopes"]]}
                for row in a_rep["ips"]
            ]
            anime_coverage["observations_count"] = len(a_rep["observations"])
    mega_coverage = None
    if (store_dir / "mega_ip_roster_sources.json").is_file():
        m_rep = build_mega_ip_roster_benchmarks(store_dir, coding_root)
        if m_rep:
            mega_coverage = {k: v for k, v in m_rep.items() if k not in {"observations", "ips"}}
            mega_coverage["ips"] = [
                {**row, "scopes": [{**scope, "missing_count": len(scope["missing"]), "missing": scope["missing"][:10]}
                                   for scope in row["scopes"]]}
                for row in m_rep["ips"]
            ]
            mega_coverage["observations_count"] = len(m_rep["observations"])

    media_era_by_id: dict[str, str] = {}
    media_cat_path = FLYWHEEL_ROOT / "media_catalog.json"
    if media_cat_path.is_file():
        for entry in json.loads(media_cat_path.read_text(encoding="utf-8")):
            media_era_by_id[entry["doc_id"]] = entry.get("era_group", "")

    docs_by_id: dict[str, dict[str, Any]] = {d["doc_id"]: d for d in docs}
    dlc_meta, dlc_shard, sdocs_by_root, dlc_docs, dlc_gallery_assets = _load_dlc_pack(store_dir, coding_root, thumbs_dir, docs_by_id)
    resolved = (store_dir / "knowledge.lock.json").is_file()
    for doc in ([] if resolved else dlc_docs):
        did = doc["doc_id"]
        if did in docs_by_id:
            raise ValueError(f"DLC document ID already exists in L1: {did}")
        docs_by_id[did] = doc
    workbench_batches, asset_batches = _workbench_batches(store_dir, docs_by_id, assets)
    history = {}
    if resolved and (store_dir / "workbench.json").is_file():
        history = json.loads((store_dir / "workbench.json").read_text())
        workbench_batches = history["batches"]
        asset_batches = {(a["asset_id"], a["rel_path"]): history["assignments"].get(a["source_id"]) for a in assets}
    doc_redirects = json.loads((store_dir / "redirects.json").read_text()) if resolved else {}
    scope_refs: list[tuple[dict[str, Any], Path]] = []
    default_dlc_dir = coding_root / "IP-Flywheel-DLC" / "packs"
    for env_var, pack_name in (
        ("IP_FLYWHEEL_SCOPE_PACK", "scoped_ips_v1_2"),
        ("IP_FLYWHEEL_MEDIA_DEPTH_PACK", "media_depth_v1_3"),
        ("IP_FLYWHEEL_BRAND_VISUAL_PACK", "brand_visual_v1_3"),
        ("IP_FLYWHEEL_BRAND_VISUAL_V14_PACK", "brand_visual_v1_4"),
        ("IP_FLYWHEEL_MEDIA_ANCHORS_V14_PACK", "media_anchors_v1_4"),
        ("IP_FLYWHEEL_MEDIA_EXPAND_V15_PACK", "media_expand_v1_5"),
        ("IP_FLYWHEEL_MEDIA_EXPAND_V16_PACK", "media_expand_v1_6"),
        ("IP_FLYWHEEL_MEDIA_EXPAND_V161_PACK", "media_expand_v1_6_1"),
    ):
        if resolved:
            break
        configured_scope = os.environ.get(env_var)
        if not configured_scope and store_dir.resolve() != DEFAULT_STORE_DIR:
            continue
        scope_dir = Path(configured_scope).expanduser().resolve() if configured_scope else default_dlc_dir / pack_name
        redirects, reference_files = _apply_ip_scope(scope_dir, docs_by_id, assets)
        if doc_redirects.keys() & redirects.keys():
            raise ValueError(f"Repeated DLC identity redirects in {pack_name}")
        doc_redirects.update(redirects)
        scope_refs.extend(reference_files)
    if len({pic["id"] for pic, _ in scope_refs}) != len(scope_refs):
        raise ValueError("Repeated DLC reference asset IDs")
    for pic in dlc_gallery_assets:
        pic["doc"] = doc_redirects.get(pic["doc"], pic["doc"])
    for pic, _ in scope_refs:
        pic["doc"] = doc_redirects.get(pic["doc"], pic["doc"])
    docs = list(docs_by_id.values())
    children_by_parent: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for d in docs:
        pid = d.get("parent_doc_id")
        if pid:
            children_by_parent[pid].append(d)

    # Deduplicate active thumbnail jobs by sha16 before multi-threaded rendering
    broken_active_links = 0
    thumb_jobs: dict[str, Path] = {}
    asset_records_meta: list[tuple[dict[str, Any], bool, str]] = []

    for a in assets:
        abs_p = resolve_coding_path(a["rel_path"], coding_root)
        exists = abs_p.is_file()
        st = a.get("verify_status", "")
        if not exists and st != "discarded":
            broken_active_links += 1
        stem = ""
        if exists and st != "discarded":
            sha = str(a.get("sha256") or "").strip()
            stem = sha[:16] if len(sha) >= 16 else file_sha256(abs_p)[:16]
            if stem not in thumb_jobs:
                thumb_jobs[stem] = abs_p
        asset_records_meta.append((a, exists, stem))

    # Substrates thumbnails
    sub_jobs: list[tuple[str, Path]] = []
    sub_exists: dict[str, Path] = {}
    for s in substrates:
        abs_s = resolve_coding_path(s["rel_path"], coding_root)
        sid = s.get("substrate_id", "")
        if abs_s.is_file() and sid:
            sub_exists[sid] = abs_s
            sub_jobs.append((f"sub_{sid}", abs_s))

    batch_names = {b["id"]: b["name"] for b in workbench_batches}
    sheet_entries = []
    for sp in sorted((store_dir / "contact_sheets").glob("*.jpg")):
        bid = next((value for prefix, value in WORKBENCH_SHEET_BATCHES.items()
                    if sp.name.startswith(prefix) and value in batch_names), "")
        sheet_entries.append((sp, sp.name, bid, _sheet_group(sp.name)))
    for bid, name in batch_names.items():
        for sp in sorted((store_dir / "crawled" / bid / "review_sheets").glob("*.jpg")):
            sheet_entries.append((sp, f"{bid}--{sp.name}", bid, name))

    rendered_thumbs: dict[str, str] = {}
    thumb_fallbacks = 0
    rendered_sheets: dict[str, str] = {}

    with ThreadPoolExecutor(max_workers=8) as pool:
        f_assets = {pool.submit(_ensure_local_thumb, src_p, thumbs_dir, stem): stem for stem, src_p in thumb_jobs.items()}
        f_subs = {pool.submit(_ensure_local_thumb, src_p, thumbs_dir, s_stem): s_stem for s_stem, src_p in sub_jobs}
        f_sheets = {pool.submit(_ensure_local_sheet, sp, sheets_dir / filename): filename
                    for sp, filename, _, _ in sheet_entries}
        f_scope = {pool.submit(_ensure_local_thumb, file, thumbs_dir, pic["id"]): pic for pic, file in scope_refs}

        for fut, stem in f_assets.items():
            rel_u, fb = fut.result()
            rendered_thumbs[stem] = rel_u
            if fb:
                thumb_fallbacks += 1
        for fut, s_stem in f_subs.items():
            rel_u, fb = fut.result()
            rendered_thumbs[s_stem] = rel_u
            if fb:
                thumb_fallbacks += 1
        for fut, filename in f_sheets.items():
            rendered_sheets[filename] = fut.result()
        for fut, pic in f_scope.items():
            url, fallback = fut.result()
            if not fallback:
                dlc_gallery_assets.append({**pic, "url": url})
                docs_by_id[pic["doc"]].setdefault("mounted_asset_ids", []).append(pic["id"])

    # Build compact assets payload (zero `..` URLs)
    asset_best_by_id: dict[str, dict[str, Any]] = {}
    assets_compact: list[dict[str, Any]] = []
    matched_previews: dict[tuple[str, str], str] = {}
    rank_map = {"match": 4, "rerouted": 3, "auto_candidate": 2, "pending_visual_review": 1, "discarded": 0}

    verified_hashes_by_doc: dict[str, set[str]] = defaultdict(set)
    auto_hashes_by_doc: dict[str, set[str]] = defaultdict(set)
    pending_hashes_by_doc: dict[str, set[str]] = defaultdict(set)
    active_hashes_by_doc: dict[str, set[str]] = defaultdict(set)
    attached_ids = {did: set(d.get("mounted_asset_ids", [])) for did, d in docs_by_id.items()}
    for a, exists, stem in asset_records_meta:
        st = a.get("verify_status", "")
        rel_u = rendered_thumbs.get(stem, "") if (exists and st != "discarded" and stem) else ""
        rr_hist = a.get("reroute_history") or []
        reroute_reason = rr_hist[-1].get("reason", "") if rr_hist else ""
        visual_reference = a.get("metadata") or {}
        variant = str(visual_reference.get("reference_variant") or "")
        batch = asset_batches.get((a["asset_id"], a["rel_path"]))
        pack = a.get("origin_pack") or "base"
        compact_a = {
            "id": a["asset_id"],
            "doc": a.get("mounted_doc_id") or "",
            "url": rel_u,
            "ext": a.get("ext", ""),
            "repo": a.get("source_repo", ""),
            "st": st,
            "src": a.get("source_type", ""),
            "hint": a.get("name_hint", ""),
            "pack": pack,
            **a.get("gallery_meta", {}),
            **({"rr": reroute_reason} if reroute_reason else {}),
            **({"variant": variant} if variant else {}),
            **({"batch": batch} if batch else {}),
        }
        assets_compact.append(compact_a)
        aid = a["asset_id"]
        owner = compact_a["doc"]
        digest = str(a.get("sha256") or aid)
        if rel_u and aid in attached_ids.get(owner, ()):
            if st in ("match", "rerouted"):
                verified_hashes_by_doc[owner].add(digest)
                active_hashes_by_doc[owner].add(digest)
            elif st == "auto_candidate":
                auto_hashes_by_doc[owner].add(digest)
                active_hashes_by_doc[owner].add(digest)
            elif st == "pending_visual_review":
                pending_hashes_by_doc[owner].add(digest)
                active_hashes_by_doc[owner].add(digest)
        if st == "match" and rel_u and compact_a["doc"]:
            matched_previews.setdefault((compact_a["doc"], aid), rel_u)
        prev = asset_best_by_id.get(aid)
        if prev is None or rank_map.get(st, 0) > rank_map.get(prev["st"], 0):
            asset_best_by_id[aid] = compact_a

    if resolved and dlc_shard:
        for row in dlc_shard["dlc_docs"]:
            row["url"] = next((asset_best_by_id[aid]["url"] for aid in
                               docs_by_id.get(doc_redirects.get(row["id"], row["id"]), {}).get("mounted_asset_ids", [])
                               if aid in asset_best_by_id), "")
    for pic in dlc_gallery_assets:
        verified_hashes_by_doc[pic["doc"]].add(pic["sha256"])
        active_hashes_by_doc[pic["doc"]].add(pic["sha256"])
        compact = {k: v for k, v in pic.items() if k != "sha256"}
        compact.setdefault("pack", "base")
        asset_best_by_id[pic["id"]] = compact
        matched_previews[(pic["doc"], pic["id"])] = pic["url"]
        assets_compact.append(compact)

    def _best_preview(aids: list[str]) -> tuple[str, str]:
        best_rank = -1
        best_url = ""
        best_st = ""
        for aid in aids:
            ao = asset_best_by_id.get(aid)
            if not ao or not ao["url"]:
                continue
            r = rank_map.get(ao["st"], -1)
            if r > best_rank:
                best_rank = r
                best_url = ao["url"]
                best_st = ao["st"]
        return best_url, best_st

    macros_core: list[dict[str, Any]] = []
    reference_urls: dict[str, int] = {}
    reference_credits: dict[str, int] = {}
    aux_macros_by_pool: dict[str, list[dict[str, Any]]] = defaultdict(list)
    macro_lookup: dict[str, dict[str, Any]] = {}
    doc_preview_url: dict[str, str] = {}

    for d in docs:
        if d.get("doc_level") != "macro":
            continue
        did = d["doc_id"]
        # Pokémon is visible after the server merge. Preserve the historical
        # completion flag used by the roster and pool builders.
        if d.get("hidden_online_complete") and did != "pokemon":
            continue
        cat = str(d.get("category_type") or "")
        is_media = cat == "media_anime_game"
        tier = str(d.get("pool_tier") or ("auxiliary" if cat in AUXILIARY_POOLS else "core"))
        children = children_by_parent.get(did, [])
        catalog = entity_catalogs.get(did)
        catalog_entries = {entry["doc_id"]: entry for entry in catalog["entries"]} if catalog else {}
        if catalog and not catalog_entries.keys() <= {c["doc_id"] for c in children}:
            raise ValueError(f"Entity catalog references another IP or missing child: {did}")
        catalog_previews: list[tuple[int, dict[str, str]]] = []
        catalog_img_count = 0
        anchors = d.get("visual_anchors", [])
        if catalog and did == "pokemon":
            anchors = [anchor.replace("与 1,027 只全图鉴个体立绘特征", "") for anchor in anchors]
        sub_objs: list[dict[str, Any]] = []
        all_aids = list(d.get("mounted_asset_ids", []))
        char_previews: list[dict[str, str]] = []
        sub_with_img = 0
        char_with_img = 0
        char_tot = 0
        factions_cnt = 0
        symbols_cnt = 0
        work_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])

        for c in children:
            caids = list(c.get("mounted_asset_ids", []))
            all_aids.extend(caids)
            c_prev, c_st = _best_preview(caids)
            stype = c.get("submodule_type", "")
            char_preview = ""
            if stype == "faction":
                factions_cnt += 1
            elif stype == "symbol_element":
                symbols_cnt += 1
            else:
                if c_prev:
                    sub_with_img += 1
            if stype == "character":
                char_tot += 1
                char_preview = next(
                    (matched_previews[c["doc_id"], aid] for aid in caids if (c["doc_id"], aid) in matched_previews),
                    "",
                )
                char_with_img += bool(char_preview)
            wid = str(c.get("work_id") or "")
            work_title = str(c.get("work_zh") or "")
            if wid and stype == "character":
                work_counts[wid][0] += 1
                work_counts[wid][1] += bool(char_preview)
            if c_prev:
                doc_preview_url[c["doc_id"]] = c_prev
            strip_preview = char_preview if is_media else (
                c_prev if c_st in ("match", "rerouted") and stype not in ("faction", "symbol_element") else ""
            )
            if len(char_previews) < 4 and strip_preview:
                char_previews.append({"url": strip_preview, "zh": c.get("name_zh") or c.get("name_en") or c["doc_id"]})
            persp_compact = [
                {
                    "src": str(p.get("source") or ""),
                    "lbl": str(p.get("label") or ""),
                    "ttl": str(p.get("title") or ""),
                    "sum": str(p.get("summary") or "")[:80],
                    "url": str(p.get("url") or ""),
                }
                for p in (c.get("perspectives") or [])
            ]
            sub_obj = {
                "id": c["doc_id"],
                "zh": c.get("name_zh", ""),
                "en": c.get("name_en", ""),
                "st": stype,
                **({"wid": wid} if wid else {}),
                **({"wzh": work_title} if work_title else {}),
                "sum": str(c.get("summary_text") or "")[:90],
                **({"conf": c["confusable_doc_ids"]} if c.get("confusable_doc_ids") else {}),
                **({"persp": persp_compact[:3]} if persp_compact else {}),
                "aids": caids,
            }
            if c.get("has_scoped_name"):
                if (source := c.get("source_name_zh", "")).startswith("https://"):
                    sub_obj["name_source"] = reference_urls.setdefault(source, len(reference_urls))
                distinct = {sub_obj["zh"], sub_obj["en"]}
                native = c.get("name_native", "")
                if native and native not in distinct:
                    sub_obj["native"] = native
                    distinct.add(native)
                aliases = list(dict.fromkeys(a for a in c.get("aliases", []) if a and a not in distinct))
                if aliases:
                    sub_obj["al"] = aliases
                prior_name = c.get("name_before_scope", "")
                if not sub_obj["en"] and prior_name != sub_obj["zh"]:
                    sub_obj["en"] = prior_name
            if entry := catalog_entries.get(c["doc_id"]):
                names = entry["names"]
                local_image = str(entry.get("local_image") or "")
                if local_image:
                    image_path = (gallery_dir / local_image).resolve()
                    if not image_path.is_relative_to(gallery_dir.resolve()):
                        raise ValueError(f"Entity catalog image escapes gallery: {local_image}")
                    if not image_path.is_file():
                        local_image = ""
                local_image = local_image or char_preview
                title = names.get("zh-Hans") or names.get("en") or sub_obj["zh"]
                sub_obj.update(zh=title, en=names.get("en") or sub_obj["en"],
                               catalog={**entry, "local_image": local_image})
                if not resolved and entry.get("sha256") and local_image == entry.get("local_image"):
                    digest = entry["sha256"]
                    asset_id = f"ast_catalog_{digest[:16]}"
                    pic = {"id": asset_id, "doc": c["doc_id"], "url": local_image, "ext": "webp",
                           "repo": "dlc_reference_catalog", "st": "match", "src": "official_pokedex",
                           "hint": title}
                    assets_compact.append(pic)
                    asset_best_by_id[asset_id] = pic
                    verified_hashes_by_doc[c["doc_id"]].add(digest)
                    all_aids.append(asset_id)
                if local_image:
                    catalog_img_count += 1
                    catalog_previews.append((entry["number"], {"url": local_image, "zh": title}))
            sub_objs.append(sub_obj)

        # Preserve previews for non-media submodules without a verified preview.
        if not is_media and not char_previews and children:
            for c in children:
                cp = doc_preview_url.get(c["doc_id"], "")
                if cp and len(char_previews) < 4:
                    char_previews.append({"url": cp, "zh": c.get("name_zh") or c.get("name_en") or c["doc_id"]})

        cover_id = d.get("cover_asset_id")
        preview_url, preview_st = _best_preview([cover_id]) if cover_id in all_aids else ("", "")
        if not preview_url:
            preview_url, preview_st = _best_preview(all_aids)
        if preview_url:
            doc_preview_url[did] = preview_url

        verified_hashes = verified_hashes_by_doc[did].union(*(verified_hashes_by_doc[c["doc_id"]] for c in children))
        auto_hashes = auto_hashes_by_doc[did].union(*(auto_hashes_by_doc[c["doc_id"]] for c in children))
        pending_hashes = pending_hashes_by_doc[did].union(*(pending_hashes_by_doc[c["doc_id"]] for c in children))
        active_hashes = active_hashes_by_doc[did].union(*(active_hashes_by_doc[c["doc_id"]] for c in children))
        verified_cnt = len(verified_hashes)
        auto_cnt = len(auto_hashes)
        pending_cnt = len(pending_hashes)
        active_cnt = len(active_hashes)
        has_pending = pending_cnt > 0 or any(asset_best_by_id.get(aid, {}).get("st") == "pending_visual_review" for aid in all_aids)
        zh = d.get("name_zh", "")
        en = d.get("name_en", "")
        aliases = [a for a in d.get("aliases", []) if a and a not in (zh, en, did)]

        works_compact: list[dict[str, Any]] = []
        for w in (d.get("works_catalog") or []):
            wid = str(w.get("work_id") or "")
            wtot, wimg = work_counts.get(wid, [0, 0])
            works_compact.append(
                {
                    "id": wid,
                    "zh": w.get("work_zh", ""),
                    "en": w.get("work_en", ""),
                    "style": w.get("style_traits", ""),
                    "elems": w.get("signature_elements", []),
                    "source": w.get("source_url", ""),
                    "tot": wtot,
                    "img": wimg,
                }
            )

        arch = str(d.get("ip_archetype") or ("studio_mega_ip" if works_compact else "standard_work"))
        c_tot = char_tot if is_media else len(children)
        c_img = char_with_img if is_media else sub_with_img
        if catalog:
            c_tot = len(catalog_entries)
            c_img = catalog_img_count
            if catalog_previews:
                char_previews = [preview for _, preview in sorted(catalog_previews, key=lambda item: item[0])[:4]]
        sec = str(d.get("industry_sector") or "")
        subt = str(d.get("design_subtype") or d.get("motif_subtype") or "")

        m_obj = {
            "id": did,
            "zh": zh,
            "en": en,
            "al": aliases[:10],
            "cat": cat,
            "arch": arch,
            "tier": tier,
            **({"sec": sec} if sec else {}),
            **({"subt": subt} if subt else {}),
            "orig": d.get("origin", ""),
            "sum": d.get("summary_text", ""),
            "anc": anchors,
            "conf": d.get("confusable_doc_ids", []),
            "aids": list(d.get("mounted_asset_ids", [])),
            "works": works_compact,
            "f_cnt": factions_cnt,
            "s_cnt": symbols_cnt,
            "subs": sub_objs,
            "preview": preview_url,
            "preview_st": preview_st,
            "c_tot": c_tot,
            "c_img": c_img,
            "c_prev": char_previews,
            "tot_assets": len(set(all_aids)),
            "verified_assets": verified_cnt,
            "auto_assets": auto_cnt,
            "pending_assets": pending_cnt,
            "active_assets": active_cnt,
            "has_pending": has_pending,
            "cols": _macro_collections(d, children, media_era_by_id),
            **({"catalog": {**{k: v for k, v in catalog.items() if k not in {"doc_id", "entries", "related"}},
                            "related": [row for row in catalog.get("related", []) if row["doc_id"] not in doc_redirects]}}
               if catalog else {}),
            **({"sdocs": sdocs_by_root[did]} if did in sdocs_by_root else {}),
        }
        macro_lookup[did] = m_obj
        if tier == "auxiliary" and cat in AUXILIARY_POOLS:
            aux_macros_by_pool[cat].append(m_obj)
        else:
            macros_core.append(m_obj)

    # Confusable pairs
    seen_pairs: set[tuple[str, str]] = set()
    confusable_pairs: list[dict[str, Any]] = []

    def _side_info(doc_id: str) -> dict[str, Any]:
        doc = docs_by_id[doc_id]
        parent_id = doc.get("parent_doc_id") or doc_id
        prev = doc_preview_url.get(doc_id) or doc_preview_url.get(parent_id, "")
        return {
            "id": doc_id,
            "macro": parent_id,
            "zh": doc.get("name_zh", ""),
            "en": doc.get("name_en", ""),
            "cat": doc.get("category_type", ""),
            "anc": (doc.get("visual_anchors") or [])[:3],
            "url": prev,
        }

    for d in docs:
        a_id = d["doc_id"]
        for b_id in d.get("confusable_doc_ids", []):
            if b_id not in docs_by_id or a_id == b_id:
                continue
            pair_key = (min(a_id, b_id), max(a_id, b_id))
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            confusable_pairs.append({"a": _side_info(pair_key[0]), "b": _side_info(pair_key[1])})

    domain_trees = [macro_lookup[tid] for tid in DOMAIN_TREE_IDS if tid in macro_lookup]
    media_eras: list[dict[str, Any]] = []
    for era_key, era_title in ERA_LABELS.items():
        members = [m["id"] for m in macros_core if era_key in m["cols"]]
        if members:
            media_eras.append({"key": era_key, "title": era_title, "ids": members})

    assets_core: list[dict[str, Any]] = []
    aux_assets_by_pool: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ao in assets_compact:
        if page := ao.get("page"):
            ao = {**ao, "page": reference_urls.setdefault(page, len(reference_urls))}
            if credit := ao.get("credit"):
                ao["credit"] = reference_credits.setdefault(credit, len(reference_credits))
        adoc = docs_by_id.get(ao["doc"], {})
        root_id = adoc.get("parent_doc_id") or ao["doc"]
        rdoc = docs_by_id.get(root_id, adoc)
        rcat = str(rdoc.get("category_type") or "")
        rtier = str(rdoc.get("pool_tier") or ("auxiliary" if rcat in AUXILIARY_POOLS else "core"))
        if rtier == "auxiliary" and rcat in AUXILIARY_POOLS:
            aux_assets_by_pool[rcat].append(ao)
        else:
            assets_core.append(ao)

    aux_shards_payload: dict[str, dict[str, Any]] = {}
    aux_shards_manifest: list[dict[str, Any]] = []
    for pid in AUXILIARY_POOLS:
        pmacros = aux_macros_by_pool.get(pid, [])
        passets = aux_assets_by_pool.get(pid, [])
        if pmacros or passets:
            aux_shards_payload[pid] = {"macros": pmacros, "assets": passets}
            aux_shards_manifest.append({
                "id": pid,
                "title": CATEGORY_LABELS.get(pid, pid),
                "url": f"shards/{pid}.js",
                "macros_count": len(pmacros),
                "assets_count": len(passets),
            })
    if dlc_shard is not None:
        aux_shards_payload["dlc_server_docs_v1"] = dlc_shard

    contact_sheets: list[dict[str, str]] = [
        {"name": sp.name, "url": rendered_sheets[filename], "group": group, "batch": bid}
        for sp, filename, bid, group in sheet_entries
    ]
    contact_sheets.extend(history.get("sheets", []))
    sheet_counts = Counter(sheet["batch"] for sheet in contact_sheets)
    for batch in workbench_batches:
        batch["sheets"] = sheet_counts[batch["id"]]

    tmpls_compact = [
        {
            "slug": t.get("family_slug", ""),
            "name": t.get("display_name", ""),
            "cat": t.get("category_type", ""),
            "track": t.get("scope_subtrack", ""),
            "status": t.get("status", ""),
            "doc": t.get("mapped_doc_id", ""),
        }
        for t in templates
    ]

    sports10_tokens = {
        "nba", "nfl", "mlb", "nhl", "fifa", "uefa", "premier_league", "epl",
        "la_liga", "serie_a", "bundesliga", "champions_league", "f1", "formula_1",
        "formula1", "olympics", "ufc", "wwe", "pga", "atp", "wta", "ncaa",
        "english_premier_league", "major_league_baseball", "national_football_league",
        "national_basketball_association", "national_hockey_league",
    }
    doc_packs_by_root: dict[str, set[str]] = defaultdict(set)
    for ao in assets_compact:
        adoc_id = ao.get("doc", "")
        adoc = docs_by_id.get(adoc_id, {})
        root_id = adoc.get("parent_doc_id") or adoc_id
        pk = ao.get("pack") or "base"
        if root_id:
            doc_packs_by_root[root_id].add(pk)
        if adoc_id and adoc_id != root_id:
            doc_packs_by_root[adoc_id].add(pk)

    template_coverage: list[dict[str, Any]] = []
    for t in templates:
        slug = str(t.get("family_slug") or "")
        raw_doc_id = str(t.get("mapped_doc_id") or "")
        doc_id = doc_redirects.get(raw_doc_id, raw_doc_id) if raw_doc_id else ""
        doc_obj = docs_by_id.get(doc_id)
        doc_zh = ""
        m_hashes: set[str] = set()
        a_hashes: set[str] = set()
        p_hashes: set[str] = set()
        act_hashes: set[str] = set()
        packs_seen: set[str] = set()
        if doc_obj is not None:
            doc_zh = str(doc_obj.get("name_zh") or doc_obj.get("name_en") or doc_id)
            subtree_ids = [doc_id, *(c["doc_id"] for c in children_by_parent.get(doc_id, []))]
            for sid in subtree_ids:
                m_hashes.update(verified_hashes_by_doc.get(sid, ()))
                a_hashes.update(auto_hashes_by_doc.get(sid, ()))
                p_hashes.update(pending_hashes_by_doc.get(sid, ()))
                act_hashes.update(active_hashes_by_doc.get(sid, ()))
                packs_seen.update(doc_packs_by_root.get(sid, ()))
        slug_l = slug.lower()
        doc_l = doc_id.lower()
        is_sports10 = (
            str(t.get("category_type") or "") == "sports_university"
            and any(tok == slug_l or tok == doc_l or tok in slug_l.split("_") for tok in sports10_tokens)
        )
        template_coverage.append({
            "slug": slug,
            "name": str(t.get("display_name") or ""),
            "cat": str(t.get("category_type") or ""),
            "status": str(t.get("status") or ""),
            "doc_id": doc_id,
            "doc_zh": doc_zh,
            "match": len(m_hashes),
            "auto": len(a_hashes),
            "pending": len(p_hashes),
            "active": len(act_hashes),
            "is_eval51": "eval_51_expand_v1_7_3" in packs_seen,
            "is_tplv6": "tplv6_expand_v2_0_4" in packs_seen,
            "is_sports10": is_sports10,
        })

    subs_compact: list[dict[str, Any]] = []
    for s in substrates:
        sid = s.get("substrate_id", "")
        url_s = rendered_thumbs.get(f"sub_{sid}", "") if sid in sub_exists else ""
        subs_compact.append(
            {
                "id": sid,
                "url": url_s,
                "cat_zh": s.get("category_zh", ""),
                "cat_en": s.get("category_en", ""),
                "sub": s.get("sub_category", ""),
                "box": s.get("zone_canvas_norm", []),
            }
        )

    eval_snapshots: list[dict[str, Any]] = list(history.get("history", []))
    if paths.baseline_eval.is_file():
        be = json.loads(paths.baseline_eval.read_text(encoding="utf-8"))
        eval_snapshots.append(
            {
                "id": "baseline (头道 Eval)",
                "phase": be.get("phase", "baseline"),
                "student": be.get("student_model", ""),
                "teacher": be.get("teacher", ""),
                "n": be.get("total_questions", 0),
                "think_on": be.get("think_on_acc"),
                "think_off": be.get("think_off_acc"),
                "gap_pp": be.get("think_on_off_gap_pp"),
            }
        )
    iters_dir = store_dir / "iters"
    if iters_dir.is_dir():
        for idir in sorted(iters_dir.iterdir()):
            se_path = idir / "stress_eval.json"
            if se_path.is_file():
                se = json.loads(se_path.read_text(encoding="utf-8"))
                rec = se.get("frozen_baseline_recheck") or {}
                eval_snapshots.append(
                    {
                        "id": idir.name,
                        "phase": se.get("phase", "iter"),
                        "student": se.get("student_model", ""),
                        "teacher": se.get("student_mode", ""),
                        "n": rec.get("total_questions", 0),
                        "think_on": rec.get("think_on_acc"),
                        "think_off": rec.get("think_off_acc"),
                        "gap_pp": rec.get("think_on_off_gap_pp"),
                    }
                )

    core_assets_match = sum(1 for a in assets_core if a["st"] in ("match", "rerouted"))
    aux_assets_total = sum(len(v) for v in aux_assets_by_pool.values())
    aux_macros_total = sum(len(v) for v in aux_macros_by_pool.values())

    k_lock_path = store_dir / "knowledge.lock.json"
    if k_lock_path.is_file():
        from lock_schema import read_knowledge_lock
        k_lock = read_knowledge_lock(store_dir)
    else:
        k_lock = {}
    checks_dir = store_dir.parent / "checks"
    eval_lock_path = checks_dir / "evaluation.lock.json"
    eval_lock = json.loads(eval_lock_path.read_text(encoding="utf-8")) if eval_lock_path.is_file() else {}
    pilot_path = checks_dir / "pilot_3tpl_readiness" / "pilot_summary.json"
    pilot_raw = json.loads(pilot_path.read_text(encoding="utf-8")) if pilot_path.is_file() else {}
    pilot_matches = bool(pilot_raw) and pilot_raw.get("snapshot_id") == summary_raw.get("snapshot_id")
    pilot_summary = pilot_raw if pilot_matches else {}
    pack_mount_counts = dict(Counter(a.get("origin_pack") or "base" for a in assets))
    ordered_packs = list(k_lock.get("ordered_packs") or [])

    # Pure factual inventory statistics computed directly from the snapshot (zero targets/quotas)
    status_keys = ("match", "auto_candidate", "pending_visual_review", "rerouted", "discarded")
    status_counts_all = Counter(a["st"] for a in assets_compact)
    status_totals = {k: int(status_counts_all.get(k, 0)) for k in status_keys}

    island_rows: list[dict[str, Any]] = []
    for island_id in CORE_KNOWLEDGE_ISLANDS:
        imacros = [m for m in macros_core if m["cat"] == island_id]
        sub_cnt = sum(len(m["subs"]) for m in imacros)
        pictured = sum(1 for m in imacros if m["active_assets"] > 0)
        ge_100 = sum(1 for m in imacros if m["active_assets"] >= 100)
        b_64_99 = sum(1 for m in imacros if 64 <= m["active_assets"] <= 99)
        b_1_63 = sum(1 for m in imacros if 1 <= m["active_assets"] <= 63)
        zero_img = sum(1 for m in imacros if m["active_assets"] == 0)
        island_rows.append({
            "id": island_id,
            "tab": f"island:{island_id}",
            "title": CATEGORY_LABELS.get(island_id, island_id),
            "macros": len(imacros),
            "submodules": sub_cnt,
            "pictured_macros": pictured,
            "ge_100": ge_100,
            "b_64_99": b_64_99,
            "b_1_63": b_1_63,
            "zero_img": zero_img,
            "unique_match": sum(m["verified_assets"] for m in imacros),
            "unique_auto": sum(m["auto_assets"] for m in imacros),
            "unique_pending": sum(m["pending_assets"] for m in imacros),
            "unique_active": sum(m["active_assets"] for m in imacros),
        })

    aux_pool_rows: list[dict[str, Any]] = []
    for pid in AUXILIARY_POOLS:
        pmacros = aux_macros_by_pool.get(pid, [])
        passets = aux_assets_by_pool.get(pid, [])
        aux_pool_rows.append({
            "id": pid,
            "tab": f"aux:{pid}",
            "title": CATEGORY_LABELS.get(pid, pid),
            "macros": len(pmacros),
            "assets_total": len(passets),
        })

    brand_macros = [m for m in macros_core if m["cat"] == "brand_trademark"]
    brand_sector_rows: list[dict[str, Any]] = []
    for sec_id, sec_label in INDUSTRY_SECTOR_LABELS.items():
        smacros = [m for m in brand_macros if m.get("sec") == sec_id]
        brand_sector_rows.append({
            "id": sec_id,
            "label": sec_label,
            "macros": len(smacros),
            "pictured_macros": sum(1 for m in smacros if m["active_assets"] > 0),
            "unique_match": sum(m["verified_assets"] for m in smacros),
            "unique_auto": sum(m["auto_assets"] for m in smacros),
        })

    pack_stats_map: dict[str, dict[str, int]] = defaultdict(lambda: {k: 0 for k in ("total", *status_keys)})
    for a in assets_compact:
        pk = a.get("pack") or "base"
        row = pack_stats_map[pk]
        row["total"] += 1
        st = a.get("st", "")
        if st in row:
            row[st] += 1
    seen_packs: list[str] = []
    for pk in ["base", *ordered_packs, *sorted(pack_stats_map.keys())]:
        if pk not in seen_packs and pk in pack_stats_map:
            seen_packs.append(pk)
    pack_rows = [{"id": pk, **pack_stats_map[pk]} for pk in seen_packs]

    actual_inventory = {
        "islands": island_rows,
        "aux_pools": aux_pool_rows,
        "brand_sectors": brand_sector_rows,
        "packs": pack_rows,
        "status_totals": status_totals,
    }

    summary = {
        "schema": "ip_flywheel_gallery_v2",
        "snapshot_id": summary_raw.get("snapshot_id"),
        "actual_inventory": actual_inventory,
        "architecture": {
            "snapshot_id": summary_raw.get("snapshot_id"),
            "asset_snapshot": k_lock.get("asset_snapshot"),
            "ordered_packs": ordered_packs,
            "pack_mount_counts": pack_mount_counts,
            "has_overview": (store_dir.parent / "overview.html").is_file(),
            "eval_id": eval_lock.get("eval_id"),
            "eval_unique_keys": (eval_lock.get("denominator") or {}).get("unique_image_keys"),
            "pilot_stale": bool(pilot_raw) and not pilot_matches,
            "pilot_snapshot_id": pilot_raw.get("snapshot_id") if pilot_raw else None,
            "pilot_macros": pilot_summary.get("macros", []),
            "pilot_draft_count": pilot_summary.get("draft_approvals_count", 0),
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "docs_total": len(docs),
        "docs_macro": len(macros_core) + aux_macros_total,
        "docs_core_macro": len(macros_core),
        "docs_aux_macro": aux_macros_total,
        "docs_submodule": len(docs) - len(macros_core) - aux_macros_total,
        "docs_with_assets": sum(1 for d in docs if d.get("mounted_asset_ids")),
        "docs_by_category": dict(Counter(d.get("category_type", "") for d in docs)),
        "assets_total": len(assets_compact),
        "assets_core_match": core_assets_match,
        "assets_aux_count": aux_assets_total,
        "assets_by_verify_status": dict(Counter(a["st"] for a in assets_compact)),
        "assets_by_repo": dict(Counter(a["repo"] for a in assets_compact)),
        "templates_total": len(tmpls_compact),
        "templates_active": sum(1 for t in tmpls_compact if t["status"] == "active"),
        "templates_quarantined": sum(1 for t in tmpls_compact if t["status"] == "quarantined"),
        "substrates_printable": len(subs_compact),
        "contact_sheets_count": len(contact_sheets),
        "confusable_pairs_count": len(confusable_pairs),
        "reroutes_count": len(reroutes),
        "broken_active_links": broken_active_links,
        "thumb_fallbacks": thumb_fallbacks,
        "store_updated_at": summary_raw.get("updated_at", ""),
    }

    payload = {
        "summary": summary,
        "category_labels": CATEGORY_LABELS,
        "industry_sector_labels": INDUSTRY_SECTOR_LABELS,
        "domain_tree_ids": [t["id"] for t in domain_trees],
        "media_eras": media_eras,
        "roadmap": roadmap_data,
        "pool_plan": pool_plan_data,
        "sch_coverage": sch_coverage,
        "game_coverage": game_coverage,
        "anime_coverage": anime_coverage,
        "mega_coverage": mega_coverage,
        "template_coverage": template_coverage,
        "macros": macros_core,
        "reference_urls": list(reference_urls),
        "reference_credits": list(reference_credits),
        "assets": assets_core,
        "doc_redirects": doc_redirects,
        "aux_shards": aux_shards_manifest,
        "_aux_shards_payload": aux_shards_payload,
        "dlc_mount": dlc_meta,
        "workbench_batches": workbench_batches,
        "inventory_audit_available": (gallery_dir / "inventory_audit.html").is_file(),
        "confusable_pairs": confusable_pairs,
        "contact_sheets": contact_sheets,
        "templates": tmpls_compact,
        "substrates": subs_compact,
        "reroutes": reroutes,
        "eval_snapshots": eval_snapshots,
    }
    stats = {
        "broken_active_links": broken_active_links,
        "thumb_fallbacks": thumb_fallbacks,
        "macros_count": len(macros_core) + aux_macros_total,
        "core_macros_count": len(macros_core),
        "aux_macros_count": aux_macros_total,
        "assets_count": len(assets_compact),
        "thumbs_rendered": len(rendered_thumbs) + sum(a["repo"] == "dlc_ip_scope" for a in dlc_gallery_assets),
        "confusable_pairs_count": len(confusable_pairs),
        "contact_sheets_count": len(contact_sheets),
    }
    return payload, stats


_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>IP Flywheel 档案标本索引与实况台账</title>
<style>
  :root {
    --canvas: #F6F7F5;
    --surface: #FFFFFF;
    --well: #ECEEE9;
    --ink: #141918;
    --quiet: #525C59;
    --hairline: #D8DDD9;
    --accent: #1B4332;
    --accent-soft: #EBF3EE;
    --accent-border: #B7D5C5;
    --match-ink: #1B4332;
    --match-bg: #EBF3EE;
    --auto-ink: #1D4ED8;
    --auto-bg: #EFF6FF;
    --pending-ink: #9A3412;
    --pending-bg: #FFF7ED;
    --reroute-ink: #6D28D9;
    --reroute-bg: #F5F3FF;
    --discard-ink: #9F1239;
    --discard-bg: #FFF1F2;
    --serif: "Noto Serif SC", "Songti SC", "STSong", Georgia, serif;
    --sans: "PingFang SC", "Hiragino Sans GB", "Noto Sans SC", -apple-system, BlinkMacSystemFont, sans-serif;
    --mono: "SF Mono", ui-monospace, Menlo, Consolas, monospace;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: var(--canvas); color: var(--ink); font-family: var(--sans); font-size: 14px; line-height: 1.5; }
  button, input, select { font: inherit; color: inherit; }
  button:focus-visible, input:focus-visible, select:focus-visible, a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .mono { font-family: var(--mono); font-variant-numeric: tabular-nums; }
  .num { font-family: var(--mono); font-variant-numeric: tabular-nums; text-align: right; }

  .app { display: grid; grid-template-columns: 260px minmax(0, 1fr); min-height: 100vh; }

  /* Left Navigation Rail */
  .rail {
    background: var(--surface);
    border-right: 1px solid var(--hairline);
    padding: 20px 14px;
    display: flex;
    flex-direction: column;
    gap: 16px;
    position: sticky;
    top: 0;
    height: 100vh;
    overflow-y: auto;
  }
  .brand-title { font-family: var(--serif); font-size: 19px; font-weight: 700; line-height: 1.25; margin: 0; color: var(--ink); }
  .brand-sub { font-size: 12px; color: var(--quiet); margin: 4px 0 0; }
  .nav-group { display: flex; flex-direction: column; gap: 2px; }
  .nav-label { font-size: 11px; font-weight: 600; color: var(--quiet); padding: 6px 8px 4px; letter-spacing: 0.02em; }
  .nav-btn {
    width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 8px;
    padding: 7px 9px; border: 1px solid transparent; border-radius: 6px;
    background: transparent; color: var(--ink); cursor: pointer; text-align: left; font-size: 13px;
  }
  .nav-btn:hover { background: var(--well); }
  .nav-btn.active { background: var(--accent-soft); border-color: var(--accent-border); color: var(--accent); font-weight: 600; }
  .nav-btn .cnt { font-family: var(--mono); font-variant-numeric: tabular-nums; font-size: 11px; color: var(--quiet); }
  .nav-btn.active .cnt { color: var(--accent); }
  .rail-footer { margin-top: auto; padding-top: 12px; border-top: 1px solid var(--hairline); font-size: 11px; color: var(--quiet); }
  .rail-link { color: var(--accent); text-decoration: none; display: inline-flex; align-items: center; gap: 4px; font-weight: 500; }
  .rail-link:hover { text-decoration: underline; }

  /* Main Content Area */
  .main { padding: 24px 28px 48px; max-width: 1440px; width: 100%; margin: 0 auto; min-width: 0; }
  .page-head { margin-bottom: 18px; display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; flex-wrap: wrap; border-bottom: 1px solid var(--hairline); padding-bottom: 14px; }
  .page-title { font-family: var(--serif); font-size: 26px; font-weight: 700; margin: 0; color: var(--ink); line-height: 1.2; }
  .page-sub { font-size: 13px; color: var(--quiet); margin: 4px 0 0; }

  /* Cards, Surfaces, Tables */
  .panel { background: var(--surface); border: 1px solid var(--hairline); border-radius: 8px; padding: 16px 18px; margin-bottom: 16px; }
  .panel-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 12px; flex-wrap: wrap; }
  .panel-title { font-family: var(--serif); font-size: 16px; font-weight: 700; margin: 0; color: var(--ink); }
  .panel-note { font-size: 12px; color: var(--quiet); }

  .stat-row { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; margin-bottom: 16px; }
  .stat-card {
    background: var(--surface); border: 1px solid var(--hairline); border-radius: 8px;
    padding: 12px 14px; cursor: pointer; text-align: left; display: flex; flex-direction: column; gap: 4px;
  }
  .stat-card:hover { border-color: var(--accent-border); background: #FAFBF9; }
  .stat-label { font-size: 12px; color: var(--quiet); display: flex; align-items: center; gap: 6px; }
  .stat-val { font-family: var(--mono); font-variant-numeric: tabular-nums; font-size: 22px; font-weight: 700; color: var(--ink); line-height: 1.15; }
  .stat-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; flex: none; }

  .id-strip { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; font-size: 12px; color: var(--quiet); margin-bottom: 14px; }
  .id-chip { background: var(--well); border: 1px solid var(--hairline); border-radius: 4px; padding: 3px 8px; font-family: var(--mono); color: var(--ink); }

  .tbl-wrap { overflow-x: auto; }
  table.ledger { width: 100%; border-collapse: collapse; font-size: 13px; }
  table.ledger th, table.ledger td { padding: 8px 10px; border-bottom: 1px solid var(--hairline); text-align: left; vertical-align: middle; }
  table.ledger th { font-size: 12px; font-weight: 600; color: var(--quiet); background: var(--canvas); white-space: nowrap; }
  table.ledger th.num, table.ledger td.num { text-align: right; font-family: var(--mono); font-variant-numeric: tabular-nums; }
  table.ledger tr.clickable { cursor: pointer; }
  table.ledger tr.clickable:hover td { background: var(--accent-soft); }
  table.ledger tr:last-child td { border-bottom: none; }

  /* Status Badges */
  .badge { display: inline-flex; align-items: center; gap: 4px; padding: 2px 7px; border-radius: 4px; font-size: 11px; font-weight: 600; white-space: nowrap; font-family: var(--mono); font-variant-numeric: tabular-nums; }
  .b-match { color: var(--match-ink); background: var(--match-bg); }
  .b-auto_candidate { color: var(--auto-ink); background: var(--auto-bg); }
  .b-pending_visual_review { color: var(--pending-ink); background: var(--pending-bg); }
  .b-rerouted { color: var(--reroute-ink); background: var(--reroute-bg); }
  .b-discarded { color: var(--discard-ink); background: var(--discard-bg); }
  .b-neutral { color: var(--quiet); background: var(--well); }

  /* Toolbar & Filters */
  .toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 14px; }
  .input, .select {
    background: var(--surface); border: 1px solid var(--hairline); border-radius: 6px;
    padding: 6px 10px; font-size: 13px; color: var(--ink);
  }
  .input { min-width: 220px; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }
  .chip {
    background: var(--surface); border: 1px solid var(--hairline); border-radius: 999px;
    padding: 4px 10px; font-size: 12px; color: var(--quiet); cursor: pointer;
  }
  .chip:hover { border-color: var(--accent-border); color: var(--ink); }
  .chip.active { background: var(--accent); border-color: var(--accent); color: #FFFFFF; }

  .subtabs { display: flex; flex-wrap: wrap; gap: 6px; border-bottom: 1px solid var(--hairline); padding-bottom: 10px; margin-bottom: 16px; }
  .subtab {
    background: var(--surface); border: 1px solid var(--hairline); border-radius: 6px;
    padding: 6px 12px; font-size: 13px; cursor: pointer; color: var(--quiet);
  }
  .subtab:hover { color: var(--ink); border-color: var(--accent-border); }
  .subtab.active { background: var(--accent-soft); border-color: var(--accent-border); color: var(--accent); font-weight: 600; }

  /* Macro Grid */
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(238px, 1fr)); gap: 12px; }
  .card {
    background: var(--surface); border: 1px solid var(--hairline); border-radius: 8px;
    overflow: hidden; cursor: pointer; display: flex; flex-direction: column;
    transition: border-color 0.12s ease;
  }
  .card:hover { border-color: var(--accent); }
  .card-media {
    height: 148px; background: var(--well); display: flex; align-items: center; justify-content: center;
    padding: 10px; position: relative; border-bottom: 1px solid var(--hairline);
  }
  .card-media img { max-width: 100%; max-height: 100%; object-fit: contain; display: block; }
  .card-empty { font-size: 12px; color: var(--quiet); font-family: var(--mono); }
  .card-strip { display: grid; grid-template-columns: repeat(4, 1fr); gap: 3px; padding: 5px 8px 0; background: var(--surface); }
  .card-strip img { width: 100%; height: 34px; object-fit: contain; background: var(--well); border-radius: 3px; border: 1px solid var(--hairline); }
  .card-body { padding: 10px 12px 12px; display: flex; flex-direction: column; gap: 5px; flex: 1; }
  .card-zh { font-weight: 600; font-size: 14px; color: var(--ink); line-height: 1.3; }
  .card-en { font-size: 11px; color: var(--quiet); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .card-meta { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; margin-top: auto; padding-top: 6px; }

  /* Asset Grid */
  .asset-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(176px, 1fr)); gap: 10px; }
  .acard { background: var(--surface); border: 1px solid var(--hairline); border-radius: 6px; overflow: hidden; display: flex; flex-direction: column; }
  .acard-img { height: 128px; background: var(--well); display: flex; align-items: center; justify-content: center; padding: 6px; border-bottom: 1px solid var(--hairline); }
  .acard-img img { max-width: 100%; max-height: 100%; object-fit: contain; }
  .acard-body { padding: 7px 8px; font-size: 11px; display: flex; flex-direction: column; gap: 3px; }
  .acard-doc { font-weight: 600; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; cursor: pointer; }
  .acard-doc:hover { color: var(--accent); text-decoration: underline; }

  /* Contact Sheets */
  .sheet-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 12px; }
  .sheet-card { background: var(--surface); border: 1px solid var(--hairline); border-radius: 8px; overflow: hidden; cursor: pointer; }
  .sheet-card img { width: 100%; height: 210px; object-fit: cover; display: block; border-bottom: 1px solid var(--hairline); }
  .sheet-meta { padding: 8px 10px; font-size: 12px; }

  /* Drawer */
  .drawer-backdrop { position: fixed; inset: 0; background: rgba(20, 25, 24, 0.36); z-index: 50; display: none; justify-content: flex-end; }
  .drawer-backdrop.open { display: flex; }
  .drawer { width: min(780px, 95vw); height: 100vh; background: var(--surface); border-left: 1px solid var(--hairline); overflow-y: auto; padding: 20px 24px 40px; }
  .drawer-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; border-bottom: 1px solid var(--hairline); padding-bottom: 12px; margin-bottom: 16px; }
  .drawer-title { font-family: var(--serif); font-size: 22px; font-weight: 700; margin: 0; }
  .btn { background: var(--surface); border: 1px solid var(--hairline); border-radius: 6px; padding: 5px 10px; font-size: 12px; cursor: pointer; }
  .btn:hover { border-color: var(--accent); color: var(--accent); }
  .btn-primary { background: var(--accent); border-color: var(--accent); color: #FFFFFF; }
  .btn-primary:hover { color: #FFFFFF; opacity: 0.92; }

  .sec-block { margin-bottom: 18px; }
  .sec-h { font-size: 12px; font-weight: 700; color: var(--quiet); margin: 0 0 8px; border-bottom: 1px solid var(--hairline); padding-bottom: 4px; }
  .anchor-list { margin: 0; padding-left: 18px; font-size: 13px; color: var(--ink); }
  .anchor-list li { margin-bottom: 3px; }
  .sub-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 8px; }
  .sub-card { border: 1px solid var(--hairline); border-radius: 6px; padding: 8px; background: var(--canvas); display: flex; flex-direction: column; gap: 4px; cursor: pointer; text-align: left; }
  .sub-card:hover { border-color: var(--accent-border); background: #FAFBF9; }
  .sub-card.active { border-color: var(--accent); background: var(--accent-soft); }
  .sub-card img { width: 100%; height: 84px; object-fit: contain; background: var(--surface); border-radius: 4px; border: 1px solid var(--hairline); }
  .sub-empty { width: 100%; height: 84px; display: flex; align-items: center; justify-content: center; background: var(--surface); border-radius: 4px; border: 1px dashed var(--hairline); font-size: 11px; color: var(--quiet); font-family: var(--mono); }
  .link-btn { background: none; border: 0; padding: 0; color: var(--ink); text-decoration: underline; cursor: pointer; font-size: 11px; }
  .link-btn:hover { color: var(--accent); }
  .acard-img.clickable { cursor: zoom-in; }

  .pager { display: flex; align-items: center; justify-content: center; gap: 10px; margin-top: 16px; font-size: 12px; color: var(--quiet); }
  .two-col { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
  .empty-state { padding: 36px 20px; text-align: center; color: var(--quiet); background: var(--surface); border: 1px solid var(--hairline); border-radius: 8px; font-size: 13px; }
  .lightbox { position: fixed; inset: 0; background: rgba(20, 25, 24, 0.84); z-index: 80; display: none; align-items: center; justify-content: center; padding: 24px; }
  .lightbox.open { display: flex; }
  .lightbox img { max-width: 96vw; max-height: 90vh; object-fit: contain; background: #FFFFFF; border-radius: 6px; }

  @media (max-width: 960px) {
    .app { grid-template-columns: 1fr; }
    .rail { position: static; height: auto; border-right: none; border-bottom: 1px solid var(--hairline); }
    .stat-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .two-col { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<div class="app">
  <aside class="rail" id="rail"></aside>
  <main class="main" id="main"></main>
</div>

<div class="drawer-backdrop" id="drawer-backdrop">
  <div class="drawer" id="drawer"></div>
</div>

<div class="lightbox" id="lightbox">
  <img id="lightbox-img" alt="联系表预览" />
</div>

<script src="data.js"></script>
<script src="shards/gallery_assets.js"></script>
<script>
(() => {
  "use strict";
  const D = window.IP_FLYWHEEL_GALLERY;
  const EMBEDDED_THUMBS = window.__EMBEDDED_THUMBS__ || Object.create(null);
  const MEDIA_BASE = window.__MEDIA_BASE__ || "";
  const IS_STANDALONE = Boolean(window.__IS_STANDALONE__);
  function resolveMedia(u) {
    if (!u) return "";
    if (EMBEDDED_THUMBS[u]) return EMBEDDED_THUMBS[u];
    if (/^(data:|https?:|file:|\\/)/i.test(u)) return u;
    return MEDIA_BASE + u;
  }
  function resolveFullMedia(u) {
    if (!u) return "";
    if (/^(data:|https?:|file:|\\/)/i.test(u)) return u;
    return MEDIA_BASE ? (MEDIA_BASE + u) : (EMBEDDED_THUMBS[u] || u);
  }
  window.__imgErr = function(img, raw) {
    if (!img) return;
    if (raw && !img.dataset.fb && EMBEDDED_THUMBS[raw]) {
      img.dataset.fb = "1";
      img.src = EMBEDDED_THUMBS[raw];
      return;
    }
    const span = document.createElement("span");
    span.className = "card-empty";
    span.textContent = "暂无预览";
    img.replaceWith(span);
  };
  if (!D) {
    document.getElementById("main").innerHTML = '<div class="empty-state">未找到 data.js，请先运行 build_gallery.py。</div>';
    return;
  }

  const ALL_CORE_ASSETS = Array.isArray(window.IP_FLYWHEEL_GALLERY_ASSETS)
    ? window.IP_FLYWHEEL_GALLERY_ASSETS
    : (D.assets || []);
  const SUMMARY = D.summary || {};
  const INV = SUMMARY.actual_inventory || { islands: [], aux_pools: [], brand_sectors: [], packs: [], status_totals: {} };
  const ARCH = SUMMARY.architecture || {};
  const CAT_LABELS = D.category_labels || {};
  const SEC_LABELS = D.industry_sector_labels || {};
  const MACROS = D.macros || [];
  const REDIRECTS = D.doc_redirects || {};
  const AUX_SHARDS = D.aux_shards || [];

  const MACRO_BY_ID = new Map();
  const SUB_BY_ID = new Map();
  const DOC_META = new Map();
  for (const m of MACROS) {
    MACRO_BY_ID.set(m.id, m);
    DOC_META.set(m.id, { zh: m.zh, en: m.en, cat: m.cat, macro: m.id });
    for (const s of (m.subs || [])) {
      SUB_BY_ID.set(s.id, { ...s, parent: m.id });
      DOC_META.set(s.id, { zh: s.zh || m.zh, en: s.en || m.en, cat: m.cat, macro: m.id });
    }
  }

  const ASSETS_BY_ID = new Map();
  const ASSETS_BY_DOC = new Map();
  for (const a of ALL_CORE_ASSETS) {
    if (!ASSETS_BY_ID.has(a.id)) ASSETS_BY_ID.set(a.id, a);
    const key = a.doc || "";
    if (!ASSETS_BY_DOC.has(key)) ASSETS_BY_DOC.set(key, []);
    ASSETS_BY_DOC.get(key).push(a);
  }

  const PACK_TITLES = {
    base: ["base", "主库基础层"],
    server_docs_v1: ["v1.0", "服务端文档与映射"],
    pokemon_index_v1: ["v1.0", "宝可梦全国图鉴"],
    scoped_ips_v1_2: ["v1.2", "重点名单 IP 补图"],
    media_depth_v1_3: ["v1.3", "影视动漫游戏深度补图"],
    brand_visual_v1_3: ["v1.3", "品牌视觉参考（首批）"],
    brand_visual_v1_4: ["v1.4", "品牌视觉参考（二批）"],
    media_anchors_v1_4: ["v1.4", "媒体阵营与符号锚点"],
    media_expand_v1_5: ["v1.5", "影视动漫游戏扩池"],
    media_expand_v1_6: ["v1.6", "头部动漫与重点模板深扩"],
    media_expand_v1_6_1: ["v1.6.1", "八大薄弱模板专项补厚"],
    eval_51_expand_v1_7_3: ["v1.7.3", "51 评测模板与十大体育联盟扩充"],
    wave1_expand_v2_0_0: ["v2.0.0", "第一波大扩充（名人 / 高校 / 薄弱媒体）"],
    brand_expand_v2_0_1: ["v2.0.1", "第二波消费品牌主攻扩充"],
    brand_audit_v2_0_2: ["v2.0.2", "品牌审核修订"],
    brand_candidates_v2_0_2: ["v2.0.2", "外置原图品牌候选"],
    cross_ip_cleanup_v2_0_3: ["v2.0.3", "跨 IP 错挂专项清洗"],
    tplv6_expand_v2_0_4: ["v2.0.4", "tplv6 外置原图扩充"],
    name_audit_and_expand_v2_0_5: ["v2.0.5", "名称碰撞抽查清洗与锚定补图"],
  };
  function parsePackDisplay(packId) {
    if (PACK_TITLES[packId]) {
      return { ver: PACK_TITLES[packId][0], title: PACK_TITLES[packId][1], slug: packId };
    }
    const m = String(packId || "").match(/^(.*?)_v(\\d+(?:_\\d+)*)$/);
    if (m) {
      const nums = m[2].replace(/_/g, ".");
      const ver = nums.includes(".") ? "v" + nums : "v" + nums + ".0";
      return { ver, title: m[1].replace(/_/g, " "), slug: packId };
    }
    return { ver: "—", title: String(packId || ""), slug: packId };
  }

  const STATUS_META = {
    match: { label: "match 已核验", short: "已核验", color: "#1B4332" },
    auto_candidate: { label: "auto_candidate 候选", short: "候选", color: "#1D4ED8" },
    pending_visual_review: { label: "pending 待目审", short: "待目审", color: "#9A3412" },
    rerouted: { label: "rerouted 已改挂", short: "已改挂", color: "#6D28D9" },
    discarded: { label: "discarded 已剔除", short: "已剔除", color: "#9F1239" },
  };

  const state = {
    tab: "inventory",
    wbTab: "assets",
    islandQ: "",
    islandStatus: "all",
    islandSort: "active_desc",
    islandSec: "all",
    islandEra: "all",
    islandPage: 1,
    assetQ: "",
    assetPack: "all",
    assetSt: "all",
    assetRepo: "all",
    assetExt: "all",
    assetPage: 1,
    sheetQ: "",
    sheetGroup: "all",
    covQ: "",
    tplSlice: "all_active",
    tplCat: "all",
    tplQ: "",
    auxLoaded: {},
    auxQ: "",
    auxPage: 1,
    dlcLoaded: false,
    dlcTab: "summary",
    dlcQ: "",
    drawerDoc: null,
    drawerSubId: null,
    drawerSubQ: "",
    drawerSubExpanded: false,
    drawerAssetScope: "direct",
  };
  let isComposing = false;
  document.addEventListener("compositionstart", () => { isComposing = true; });
  document.addEventListener("compositionend", () => { isComposing = false; renderKeepFocus(); });
  function renderKeepFocus() {
    if (isComposing) return;
    const ae = document.activeElement;
    const id = ae && ae.id ? ae.id : null;
    const start = ae && typeof ae.selectionStart === "number" ? ae.selectionStart : null;
    const end = ae && typeof ae.selectionEnd === "number" ? ae.selectionEnd : null;
    if (state.drawerDoc && id === "drawer-sub-q") {
      renderDrawer();
    } else {
      render();
    }
    if (id) {
      const next = document.getElementById(id);
      if (next) {
        next.focus();
        if (start !== null && typeof next.setSelectionRange === "function") {
          try { next.setSelectionRange(start, end === null ? start : end); } catch (_) {}
        }
      }
    }
  }

  function esc(v) {
    return String(v == null ? "" : v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function fmt(n) {
    return Number(n || 0).toLocaleString("en-US");
  }
  function statusTag(st) {
    const m = STATUS_META[st] || { label: st || "unknown", short: st || "unknown" };
    const cls = STATUS_META[st] ? `b-${st}` : "b-neutral";
    return `<span class="badge ${cls}">${esc(m.short)}</span>`;
  }
  function resolveDocId(id) {
    let cur = id;
    const seen = new Set();
    while (REDIRECTS[cur] && !seen.has(cur)) {
      seen.add(cur);
      cur = REDIRECTS[cur];
    }
    return cur;
  }

  function loadShardScript(url, shardId, cb) {
    if (window.IP_FLYWHEEL_SHARDS && window.IP_FLYWHEEL_SHARDS[shardId]) {
      cb(window.IP_FLYWHEEL_SHARDS[shardId]);
      return;
    }
    const s = document.createElement("script");
    s.src = url;
    s.onload = () => cb((window.IP_FLYWHEEL_SHARDS || {})[shardId] || null);
    s.onerror = () => cb(null);
    document.head.appendChild(s);
  }

  function setTab(tab, opts) {
    state.tab = tab;
    state.islandPage = 1;
    if (opts && opts.islandSec !== undefined) state.islandSec = opts.islandSec;
    if (opts && opts.assetPack !== undefined) state.assetPack = opts.assetPack;
    if (opts && opts.assetSt !== undefined) state.assetSt = opts.assetSt;
    if (opts && opts.wbTab !== undefined) state.wbTab = opts.wbTab;
    render();
    window.scrollTo({ top: 0, behavior: "auto" });
  }

  function renderRail() {
    const rail = document.getElementById("rail");
    const islands = INV.islands || [];
    const auxPools = INV.aux_pools || [];
    const tplCov = D.template_coverage || [];
    const tplActiveCnt = tplCov.filter(r => r.status === "active").length;
    const covTabs = [
      tplCov.length ? { id: "cov:templates", label: "审核模板覆盖对照", cnt: tplActiveCnt } : null,
      D.sch_coverage ? { id: "cov:sch", label: "SCH 官方名录对照", cnt: (D.sch_coverage.ips || []).length } : null,
      D.game_coverage ? { id: "cov:game", label: "游戏名录对照", cnt: (D.game_coverage.ips || []).length } : null,
      D.anime_coverage ? { id: "cov:anime", label: "动漫名录对照", cnt: (D.anime_coverage.ips || []).length } : null,
      D.mega_coverage ? { id: "cov:mega", label: "厂牌大 IP 对照", cnt: (D.mega_coverage.ips || []).length } : null,
    ].filter(Boolean);
    const dlcBadgeCnt = D.dlc_mount && D.dlc_mount.summary
      ? ((D.dlc_mount.summary.tpl_relation_map || {}).total_tpl_entries ?? (D.dlc_mount.summary.dlc_v1_0 || {}).created_docs)
      : undefined;

    const btn = (id, label, cnt) =>
      `<button class="nav-btn ${state.tab === id ? "active" : ""}" data-tab="${esc(id)}"><span>${esc(label)}</span>${cnt !== undefined ? `<span class="cnt">${fmt(cnt)}</span>` : ""}</button>`;

    rail.innerHTML = `
      <div>
        <h1 class="brand-title">IP Flywheel</h1>
        <p class="brand-sub">档案标本索引与实况台账</p>
      </div>
      <div class="nav-group">
        <div class="nav-label">总览</div>
        ${btn("inventory", "实况清单总览", SUMMARY.docs_core_macro)}
      </div>
      <div class="nav-group">
        <div class="nav-label">7 大核心知识岛</div>
        ${islands.map(r => btn(r.tab, r.title, r.macros)).join("")}
      </div>
      ${covTabs.length ? `<div class="nav-group"><div class="nav-label">客观名录对照</div>${covTabs.map(t => btn(t.id, t.label, t.cnt)).join("")}</div>` : ""}
      <div class="nav-group">
        <div class="nav-label">独立副池</div>
        ${auxPools.map(p => btn(p.tab, p.title, p.macros)).join("")}
      </div>
      <div class="nav-group">
        <div class="nav-label">检索与映射</div>
        ${btn("workbench", "资产与关系检索", SUMMARY.assets_total ?? ALL_CORE_ASSETS.length)}
        ${D.dlc_mount && D.dlc_mount.available ? btn("dlc_mount", "DLC 服务端映射", dlcBadgeCnt) : ""}
      </div>
      <div class="rail-footer">
        <div><button class="rail-link" style="background:none;border:0;padding:0;cursor:pointer" data-tab="cov:templates">清单核验报告 ↗</button></div>
        <div style="margin-top:6px" class="mono">v2.0.5 · 快照 ${(SUMMARY.snapshot_id || "—").slice(0, 12)}</div>
      </div>
    `;
    rail.querySelectorAll("[data-tab]").forEach(el => {
      el.addEventListener("click", () => {
        const next = el.getAttribute("data-tab");
        if (next.startsWith("island:") && next !== state.tab) {
          state.islandSec = "all";
          state.islandEra = "all";
          state.islandQ = "";
        }
        setTab(next);
      });
    });
  }

  function renderInventory() {
    const st = INV.status_totals || {};
    const islands = INV.islands || [];
    const sectors = INV.brand_sectors || [];
    const auxPools = INV.aux_pools || [];
    const packs = INV.packs || [];
    const snapId = SUMMARY.snapshot_id || "—";
    const vaultId = ARCH.asset_snapshot || "—";

    const statusCards = [
      { k: "match", label: "match 已核验", v: st.match || 0 },
      { k: "auto_candidate", label: "auto_candidate 候选", v: st.auto_candidate || 0 },
      { k: "pending_visual_review", label: "pending 待目审", v: st.pending_visual_review || 0 },
      { k: "rerouted", label: "rerouted 已改挂", v: st.rerouted || 0 },
      { k: "discarded", label: "discarded 已剔除", v: st.discarded || 0 },
    ];

    return `
      <div class="page-head">
        <div>
          <h2 class="page-title">实况清单总览</h2>
          <p class="page-sub">当前快照真实资产与文档台账，所有计数直接自快照实时汇总。</p>
        </div>
      </div>
      <div class="id-strip">
        <span>快照 ID</span><span class="id-chip">${esc(snapId)}</span>
        <span>资产仓 ID</span><span class="id-chip">${esc(vaultId)}</span>
        <span>核心宏观文档</span><span class="id-chip">${fmt(SUMMARY.docs_core_macro)}</span>
        <span>子模块文档</span><span class="id-chip">${fmt(SUMMARY.docs_submodule)}</span>
        <span>有效资产总数</span><span class="id-chip">${fmt((st.match || 0) + (st.auto_candidate || 0) + (st.pending_visual_review || 0) + (st.rerouted || 0))}</span>
      </div>
      <div class="stat-row">
        ${statusCards.map(c => `
          <button class="stat-card" data-jump-st="${esc(c.k)}">
            <span class="stat-label"><span class="stat-dot" style="background:${STATUS_META[c.k].color}"></span>${esc(c.label)}</span>
            <span class="stat-val">${fmt(c.v)}</span>
          </button>
        `).join("")}
      </div>

      <section class="panel">
        <div class="panel-head">
          <h3 class="panel-title">7 大核心知识岛</h3>
          <span class="panel-note">点击任意行进入对应岛屿检索</span>
        </div>
        <div class="tbl-wrap">
          <table class="ledger">
            <thead>
              <tr>
                <th>知识岛</th><th class="num">宏观文档</th><th class="num">子模块</th><th class="num">有图文档</th>
                <th class="num">≥100图</th><th class="num">64–99</th><th class="num">1–63</th><th class="num">0图</th>
                <th class="num">已核验(SHA去重)</th><th class="num">候选(SHA去重)</th><th class="num">待目审</th><th class="num">有效合计</th>
              </tr>
            </thead>
            <tbody>
              ${islands.map(r => `
                <tr class="clickable" data-jump-tab="${esc(r.tab)}">
                  <td><strong>${esc(r.title)}</strong><div class="mono" style="font-size:11px;color:var(--quiet)">${esc(r.id)}</div></td>
                  <td class="num">${fmt(r.macros)}</td><td class="num">${fmt(r.submodules)}</td><td class="num">${fmt(r.pictured_macros)}</td>
                  <td class="num">${fmt(r.ge_100)}</td><td class="num">${fmt(r.b_64_99)}</td><td class="num">${fmt(r.b_1_63)}</td><td class="num">${fmt(r.zero_img)}</td>
                  <td class="num">${fmt(r.unique_match)}</td><td class="num">${fmt(r.unique_auto)}</td><td class="num">${fmt(r.unique_pending)}</td><td class="num"><strong>${fmt(r.unique_active)}</strong></td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </section>

      <div class="two-col">
        <section class="panel">
          <div class="panel-head">
            <h3 class="panel-title">9 大品牌行业切片</h3>
            <span class="panel-note">点击行按行业筛选品牌岛</span>
          </div>
          <div class="tbl-wrap">
            <table class="ledger">
              <thead><tr><th>行业</th><th class="num">品牌数</th><th class="num">有图品牌</th><th class="num">已核验</th><th class="num">候选</th></tr></thead>
              <tbody>
                ${sectors.map(s => `
                  <tr class="clickable" data-jump-sec="${esc(s.id)}">
                    <td>${esc(s.label)}</td>
                    <td class="num">${fmt(s.macros)}</td>
                    <td class="num">${fmt(s.pictured_macros)}</td>
                    <td class="num">${fmt(s.unique_match)}</td>
                    <td class="num">${fmt(s.unique_auto)}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <h3 class="panel-title">2 个独立副池</h3>
            <span class="panel-note">按需延迟加载分片</span>
          </div>
          <div class="tbl-wrap">
            <table class="ledger">
              <thead><tr><th>副池</th><th class="num">宏观文档</th><th class="num">资产条目</th></tr></thead>
              <tbody>
                ${auxPools.map(p => `
                  <tr class="clickable" data-jump-tab="${esc(p.tab)}">
                    <td><strong>${esc(p.title)}</strong><div class="mono" style="font-size:11px;color:var(--quiet)">${esc(p.id)}</div></td>
                    <td class="num">${fmt(p.macros)}</td>
                    <td class="num">${fmt(p.assets_total)}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <section class="panel">
        <div class="panel-head">
          <h3 class="panel-title">资产来源包台账 (origin_pack)</h3>
          <span class="panel-note">点击任意行按来源包检索资产</span>
        </div>
        <div class="tbl-wrap">
          <table class="ledger">
            <thead>
              <tr>
                <th style="width:88px">版本</th><th>来源包标题</th><th class="num">总条目</th><th class="num">match</th>
                <th class="num">auto_candidate</th><th class="num">pending_visual_review</th>
                <th class="num">rerouted</th><th class="num">discarded</th>
              </tr>
            </thead>
            <tbody>
              ${packs.map(p => {
                const info = parsePackDisplay(p.id);
                return `
                <tr class="clickable" data-jump-pack="${esc(p.id)}">
                  <td style="white-space:nowrap"><span class="badge b-neutral mono">${esc(info.ver)}</span></td>
                  <td><strong>${esc(info.title)}</strong><span class="mono" style="font-size:11px;color:var(--quiet);margin-left:8px">${esc(info.slug)}</span></td>
                  <td class="num">${fmt(p.total)}</td>
                  <td class="num">${fmt(p.match)}</td>
                  <td class="num">${fmt(p.auto_candidate)}</td>
                  <td class="num">${fmt(p.pending_visual_review)}</td>
                  <td class="num">${fmt(p.rerouted)}</td>
                  <td class="num">${fmt(p.discarded)}</td>
                </tr>
              `;
              }).join("")}
            </tbody>
          </table>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <h3 class="panel-title">跨 IP 重定位与新类发现台账 (reroute_log)</h3>
          <span class="panel-note">共 ${fmt((D.reroutes || []).length)} 条记录 · 点击新归属跳转对应实体</span>
        </div>
        <div class="tbl-wrap">
          <table class="ledger">
            <thead>
              <tr>
                <th>资产 ID</th><th>原归属</th><th>新归属</th><th style="width:92px">类型</th><th>来源包</th><th>原因</th>
              </tr>
            </thead>
            <tbody>
              ${(D.reroutes || []).length === 0 ? `<tr><td colspan="6" class="empty-cell">暂无重定位记录</td></tr>` : (D.reroutes || []).slice().reverse().map(r => `
                <tr>
                  <td class="mono" style="font-size:11px">${esc(r.asset_id || "")}</td>
                  <td class="mono" style="font-size:11px;color:var(--quiet)">${esc(r.from_doc_id || "")}</td>
                  <td><button type="button" class="link-btn mono" data-open-doc="${esc(r.to_doc_id || "")}">${esc(r.to_doc_id || "")}</button></td>
                  <td>${r.created_new_doc ? `<span class="badge b-rerouted">新类</span>` : `<span class="badge b-neutral">归入已有类</span>`}</td>
                  <td class="mono" style="font-size:11px">${esc(r.origin_pack || "base")}</td>
                  <td style="font-size:12px">${esc(r.reason || "")}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </section>
    `;
  }

  function renderIsland(islandId) {
    const title = CAT_LABELS[islandId] || islandId;
    const allInIsland = MACROS.filter(m => m.cat === islandId);
    const q = state.islandQ.trim().toLowerCase();

    let list = allInIsland.filter(m => {
      if (islandId === "brand_trademark" && state.islandSec !== "all" && m.sec !== state.islandSec) return false;
      if (islandId === "media_anime_game" && state.islandEra !== "all" && !(m.cols || []).includes(state.islandEra)) return false;
      if (state.islandStatus === "has_active" && !(m.active_assets > 0)) return false;
      if (state.islandStatus === "has_match" && !(m.verified_assets > 0)) return false;
      if (state.islandStatus === "has_auto" && !(m.auto_assets > 0)) return false;
      if (state.islandStatus === "has_pending" && !(m.pending_assets > 0 || m.has_pending)) return false;
      if (state.islandStatus === "zero" && (m.active_assets > 0)) return false;
      if (q) {
        const hay = [m.id, m.zh, m.en, ...(m.al || [])].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (state.islandSort === "active_desc") list.sort((a, b) => (b.active_assets || 0) - (a.active_assets || 0) || (b.verified_assets || 0) - (a.verified_assets || 0));
    else if (state.islandSort === "verified_desc") list.sort((a, b) => (b.verified_assets || 0) - (a.verified_assets || 0) || (b.active_assets || 0) - (a.active_assets || 0));
    else if (state.islandSort === "subs_desc") list.sort((a, b) => (b.c_tot || 0) - (a.c_tot || 0));
    else if (state.islandSort === "name_asc") list.sort((a, b) => String(a.zh || a.en || a.id).localeCompare(String(b.zh || b.en || b.id), "zh-Hans-CN"));

    const pageSize = 48;
    const totalPages = Math.max(1, Math.ceil(list.length / pageSize));
    if (state.islandPage > totalPages) state.islandPage = totalPages;
    const slice = list.slice((state.islandPage - 1) * pageSize, state.islandPage * pageSize);

    let chipsHtml = "";
    if (islandId === "brand_trademark") {
      chipsHtml = `<div class="chips">
        <button class="chip ${state.islandSec === "all" ? "active" : ""}" data-sec="all">全部行业 (${allInIsland.length})</button>
        ${Object.entries(SEC_LABELS).map(([k, v]) => {
          const c = allInIsland.filter(m => m.sec === k).length;
          return `<button class="chip ${state.islandSec === k ? "active" : ""}" data-sec="${esc(k)}">${esc(v)} (${c})</button>`;
        }).join("")}
      </div>`;
    } else if (islandId === "media_anime_game") {
      const eras = D.media_eras || [];
      chipsHtml = `<div class="chips">
        <button class="chip ${state.islandEra === "all" ? "active" : ""}" data-era="all">全部系列 (${allInIsland.length})</button>
        ${eras.map(e => `<button class="chip ${state.islandEra === e.key ? "active" : ""}" data-era="${esc(e.key)}">${esc(e.title)} (${(e.ids || []).length})</button>`).join("")}
      </div>`;
    }

    return `
      <div class="page-head">
        <div>
          <h2 class="page-title">${esc(title)}</h2>
          <p class="page-sub">共 ${fmt(allInIsland.length)} 个宏观条目 · 当前筛选 ${fmt(list.length)} 条</p>
        </div>
      </div>
      ${chipsHtml}
      <div class="toolbar">
        <input class="input" id="island-q" type="search" placeholder="搜索中文名 / 英文名 / 别名 / ID…" value="${esc(state.islandQ)}" />
        <select class="select" id="island-status">
          <option value="all" ${state.islandStatus === "all" ? "selected" : ""}>状态：全部</option>
          <option value="has_active" ${state.islandStatus === "has_active" ? "selected" : ""}>已有有效图</option>
          <option value="has_match" ${state.islandStatus === "has_match" ? "selected" : ""}>含已核验 match</option>
          <option value="has_auto" ${state.islandStatus === "has_auto" ? "selected" : ""}>含待审候选 auto</option>
          <option value="has_pending" ${state.islandStatus === "has_pending" ? "selected" : ""}>含待目审</option>
          <option value="zero" ${state.islandStatus === "zero" ? "selected" : ""}>无图</option>
        </select>
        <select class="select" id="island-sort">
          <option value="active_desc" ${state.islandSort === "active_desc" ? "selected" : ""}>排序：有效图总数降序</option>
          <option value="verified_desc" ${state.islandSort === "verified_desc" ? "selected" : ""}>排序：已核验图降序</option>
          <option value="subs_desc" ${state.islandSort === "subs_desc" ? "selected" : ""}>排序：角色子模块降序</option>
          <option value="name_asc" ${state.islandSort === "name_asc" ? "selected" : ""}>排序：名称排序</option>
        </select>
      </div>
      ${slice.length ? `<div class="grid">
        ${slice.map(m => {
          const strip = (m.c_prev || []).slice(0, 4);
          const v = m.verified_assets || 0;
          const au = m.auto_assets || 0;
          const act = m.active_assets || 0;
          let badges = "";
          if (act === 0) badges = `<span class="badge b-neutral">0 图</span>`;
          else {
            badges += `<span class="badge b-match">已核验 ${fmt(v)}</span>`;
            if (au > 0) badges += `<span class="badge b-auto_candidate">候选 ${fmt(au)}</span>`;
            if (m.pending_assets > 0) badges += `<span class="badge b-pending_visual_review">待目审 ${fmt(m.pending_assets)}</span>`;
          }
          if (m.c_tot > 0) badges += `<span class="badge b-neutral">子项 ${fmt(m.c_tot)}</span>`;
          return `
            <article class="card" data-open-doc="${esc(m.id)}">
              <div class="card-media">
                ${m.preview ? `<img src="${esc(resolveMedia(m.preview))}" alt="${esc(m.zh || m.en)}" loading="lazy" onerror="window.__imgErr(this,'${esc(m.preview)}')" />` : `<span class="card-empty">暂无预览</span>`}
              </div>
              ${strip.length ? `<div class="card-strip">${strip.map(p => `<img src="${esc(resolveMedia(p.url))}" alt="${esc(p.zh)}" loading="lazy" onerror="window.__imgErr(this,'${esc(p.url)}')" />`).join("")}</div>` : ""}
              <div class="card-body">
                <div class="card-zh">${esc(m.zh || m.en || m.id)}</div>
                <div class="card-en">${esc(m.en || m.id)}</div>
                <div class="card-meta">${badges}</div>
              </div>
            </article>
          `;
        }).join("")}
      </div>` : `<div class="empty-state">当前筛选条件下无匹配条目。</div>`}
      ${totalPages > 1 ? `<div class="pager">
        <button class="btn" id="ip-prev" ${state.islandPage <= 1 ? "disabled" : ""}>上一页</button>
        <span class="mono">${state.islandPage} / ${totalPages}</span>
        <button class="btn" id="ip-next" ${state.islandPage >= totalPages ? "disabled" : ""}>下一页</button>
      </div>` : ""}
    `;
  }

  function renderTemplateCoverage() {
    const allRows = D.template_coverage || [];
    const activeRows = allRows.filter(r => r.status === "active");
    const nonBroad = activeRows.filter(r => r.cat !== "broad_domain");
    const bGe100 = nonBroad.filter(r => r.active >= 100).length;
    const b64_99 = nonBroad.filter(r => r.active >= 64 && r.active <= 99).length;
    const b10_63 = nonBroad.filter(r => r.active >= 10 && r.active <= 63).length;
    const b1_9 = nonBroad.filter(r => r.active >= 1 && r.active <= 9).length;
    const b0 = nonBroad.filter(r => r.active === 0).length;
    const bBroad = activeRows.filter(r => r.cat === "broad_domain").length;

    const slices = [
      { id: "all_active", label: "全部启用" },
      { id: "eval51", label: "eval_51" },
      { id: "tplv6", label: "tplv6" },
      { id: "sports10", label: "十大体育联盟" },
      { id: "weak_0_9", label: "0–9 图薄弱" },
      { id: "mid_10_63", label: "10–63 图" },
      { id: "thick_64", label: "≥64 图" },
      { id: "quarantined", label: "已隔离" },
    ];
    const cats = [...new Set(allRows.map(r => r.cat).filter(Boolean))].sort();
    const q = state.tplQ.trim().toLowerCase();
    const filtered = allRows.filter(r => {
      if (state.tplSlice === "all_active" && r.status !== "active") return false;
      if (state.tplSlice === "eval51" && !r.is_eval51) return false;
      if (state.tplSlice === "tplv6" && !r.is_tplv6) return false;
      if (state.tplSlice === "sports10" && !r.is_sports10) return false;
      if (state.tplSlice === "weak_0_9" && (r.status !== "active" || r.cat === "broad_domain" || r.active > 9)) return false;
      if (state.tplSlice === "mid_10_63" && (r.status !== "active" || r.cat === "broad_domain" || r.active < 10 || r.active > 63)) return false;
      if (state.tplSlice === "thick_64" && (r.status !== "active" || r.cat === "broad_domain" || r.active < 64)) return false;
      if (state.tplSlice === "quarantined" && r.status !== "quarantined") return false;
      if (state.tplCat !== "all" && r.cat !== state.tplCat) return false;
      if (q && ![r.slug, r.name, r.doc_id, r.doc_zh, r.cat].join(" ").toLowerCase().includes(q)) return false;
      return true;
    }).sort((a, b) => (a.active - b.active) || a.slug.localeCompare(b.slug));

    const cards = [
      { k: "≥100", label: "≥100 图", v: bGe100 },
      { k: "64–99", label: "64–99 图", v: b64_99 },
      { k: "10–63", label: "10–63 图", v: b10_63 },
      { k: "1–9", label: "1–9 图", v: b1_9 },
      { k: "0", label: "0 图", v: b0 },
      { k: "broad", label: "broad_domain", v: bBroad },
    ];
    return `
      <div class="page-head">
        <div>
          <h2 class="page-title">审核模板覆盖对照</h2>
          <p class="page-sub">启用模板 ${fmt(activeRows.length)} · 已隔离 ${fmt(allRows.length - activeRows.length)} · 按映射文档子树唯一 active SHA-256 统计。</p>
        </div>
      </div>
      <div class="stat-row" style="grid-template-columns:repeat(6,minmax(0,1fr))">
        ${cards.map(c => `<div class="stat-card"><div class="stat-k">${esc(c.label)}</div><div class="stat-v">${fmt(c.v)}</div></div>`).join("")}
      </div>
      <div class="toolbar">
        <input class="input" id="tpl-q" type="search" placeholder="搜索模板 slug / 名称 / 文档 ID…" value="${esc(state.tplQ)}" />
        <select class="select" id="tpl-cat">
          <option value="all"${state.tplCat === "all" ? " selected" : ""}>全部分类</option>
          ${cats.map(c => `<option value="${esc(c)}"${state.tplCat === c ? " selected" : ""}>${esc(CAT_LABELS[c] || c)}</option>`).join("")}
        </select>
        <span class="panel-note">当前显示 ${fmt(filtered.length)} 条</span>
      </div>
      <div class="chip-row" style="margin-bottom:14px">
        ${slices.map(s => `<button class="chip ${state.tplSlice === s.id ? "active" : ""}" data-tpl-slice="${esc(s.id)}">${esc(s.label)}</button>`).join("")}
      </div>
      <section class="panel">
        <div class="tbl-wrap">
          <table class="ledger">
            <thead>
              <tr>
                <th>模板</th>
                <th>分类</th>
                <th>映射文档</th>
                <th class="num">match</th>
                <th class="num">auto</th>
                <th class="num">pending</th>
                <th class="num">active</th>
                <th>状态</th>
              </tr>
            </thead>
            <tbody>
              ${filtered.map(r => `
                <tr class="${r.doc_id ? "clickable" : ""}"${r.doc_id ? ` data-open-doc="${esc(r.doc_id)}"` : ""}>
                  <td><strong>${esc(r.name || r.slug)}</strong><div class="mono" style="font-size:11px;color:var(--quiet)">${esc(r.slug)}</div></td>
                  <td>${esc(CAT_LABELS[r.cat] || r.cat || "—")}</td>
                  <td>${r.doc_id ? `${esc(r.doc_zh || r.doc_id)}<div class="mono" style="font-size:11px;color:var(--quiet)">${esc(r.doc_id)}</div>` : "—"}</td>
                  <td class="num">${fmt(r.match)}</td>
                  <td class="num">${fmt(r.auto)}</td>
                  <td class="num">${fmt(r.pending)}</td>
                  <td class="num"><strong>${fmt(r.active)}</strong></td>
                  <td>${r.status === "active" ? `<span class="badge b-match">active</span>` : `<span class="badge b-discarded">quarantined</span>`}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </section>
    `;
  }

  function renderCoverage(kind) {
    const map = {
      sch: { title: "SCH 官方名录对照", data: D.sch_coverage },
      game: { title: "游戏名录对照", data: D.game_coverage },
      anime: { title: "动漫名录对照", data: D.anime_coverage },
      mega: { title: "厂牌大 IP 对照", data: D.mega_coverage },
    };
    const item = map[kind];
    if (!item || !item.data) return `<div class="empty-state">当前快照未包含该名录对照数据。</div>`;
    const q = state.covQ.trim().toLowerCase();
    const ips = (item.data.ips || []).filter(r => {
      if (!q) return true;
      return [r.doc_id, r.name, r.name_zh, r.name_en].join(" ").toLowerCase().includes(q);
    });
    return `
      <div class="page-head">
        <div>
          <h2 class="page-title">${esc(item.title)}</h2>
          <p class="page-sub">外部官方名录与当前快照文档的客观条目对齐表。</p>
        </div>
      </div>
      <div class="toolbar">
        <input class="input" id="cov-q" type="search" placeholder="搜索 IP 名称 / ID…" value="${esc(state.covQ)}" />
      </div>
      <section class="panel">
        <div class="tbl-wrap">
          <table class="ledger">
            <thead><tr><th>IP</th><th>名录范围</th><th class="num">名录总数</th><th class="num">已对齐</th><th class="num">有图</th><th class="num">缺口示例</th></tr></thead>
            <tbody>
              ${ips.map(row => (row.scopes || []).map((sc, idx) => {
                const missList = sc.missing || [];
                const missCnt = sc.missing_count ?? missList.length;
                const missTitle = missList.slice(0, 2).join("、");
                return `
                <tr class="clickable" data-open-doc="${esc(row.doc_id)}">
                  <td>${idx === 0 ? `<strong>${esc(row.name || row.name_zh || row.doc_id)}</strong><div class="mono" style="font-size:11px;color:var(--quiet)">${esc(row.doc_id)}</div>` : ""}</td>
                  <td>${esc(sc.label || sc.scope || "—")}</td>
                  <td class="num">${fmt(sc.roster_total ?? sc.total ?? 0)}</td>
                  <td class="num">${fmt(sc.linked ?? sc.matched ?? sc.aligned ?? 0)}</td>
                  <td class="num">${fmt(sc.with_image ?? sc.pictured ?? 0)}</td>
                  <td class="num" title="${esc(missTitle)}">${fmt(missCnt)}</td>
                </tr>
              `;
              }).join("")).join("")}
            </tbody>
          </table>
        </div>
      </section>
    `;
  }

  function renderAuxPool(poolId) {
    const meta = AUX_SHARDS.find(s => s.id === poolId);
    const title = CAT_LABELS[poolId] || poolId;
    if (!meta) return `<div class="empty-state">未找到副池分片：${esc(poolId)}</div>`;
    const cached = state.auxLoaded[poolId];
    if (!cached) {
      loadShardScript(meta.url, poolId, data => {
        state.auxLoaded[poolId] = data || { macros: [], assets: [] };
        if (state.tab === `aux:${poolId}`) render();
      });
      return `<div class="page-head"><h2 class="page-title">${esc(title)}</h2></div><div class="empty-state">正在加载分片 ${esc(meta.url)}…</div>`;
    }
    const macros = cached.macros || [];
    const assets = cached.assets || [];
    const q = state.auxQ.trim().toLowerCase();
    const list = macros.filter(m => !q || [m.id, m.zh, m.en, ...(m.al || [])].join(" ").toLowerCase().includes(q));
    const pageSize = 48;
    const totalPages = Math.max(1, Math.ceil(list.length / pageSize));
    if (state.auxPage > totalPages) state.auxPage = totalPages;
    const slice = list.slice((state.auxPage - 1) * pageSize, state.auxPage * pageSize);
    return `
      <div class="page-head">
        <div>
          <h2 class="page-title">${esc(title)}</h2>
          <p class="page-sub">独立副池 · 宏观文档 ${fmt(macros.length)} · 资产条目 ${fmt(assets.length)} · 当前筛选 ${fmt(list.length)} 条</p>
        </div>
      </div>
      <div class="toolbar">
        <input class="input" id="aux-q" type="search" placeholder="搜索中文名 / 英文名 / ID…" value="${esc(state.auxQ)}" />
      </div>
      ${slice.length ? `<div class="grid">
        ${slice.map(m => `
          <article class="card">
            <div class="card-media"${m.preview ? ` data-lightbox-raw="${esc(m.preview)}" style="cursor:zoom-in"` : ""}>
              ${m.preview ? `<img src="${esc(resolveMedia(m.preview))}" alt="${esc(m.zh || m.en)}" loading="lazy" onerror="window.__imgErr(this,'${esc(m.preview)}')" />` : `<span class="card-empty">暂无预览</span>`}
            </div>
            <div class="card-body">
              <div class="card-zh">${esc(m.zh || m.en || m.id)}</div>
              <div class="card-en">${esc(m.en || m.id)}</div>
              <div class="card-meta"><span class="badge b-neutral">资产 ${fmt(m.tot_assets || 0)}</span></div>
            </div>
          </article>
        `).join("")}
      </div>` : `<div class="empty-state">无匹配副池条目。</div>`}
      ${totalPages > 1 ? `<div class="pager">
        <button class="btn" id="aux-prev" ${state.auxPage <= 1 ? "disabled" : ""}>上一页</button>
        <span class="mono">${state.auxPage} / ${totalPages}</span>
        <button class="btn" id="aux-next" ${state.auxPage >= totalPages ? "disabled" : ""}>下一页</button>
      </div>` : ""}
    `;
  }

  function renderWorkbench() {
    const tabs = [
      { id: "assets", label: "全库资产" },
      { id: "sheets", label: "联系表拼图" },
      { id: "templates", label: "模板与底板映射" },
      { id: "trees", label: "专题知识树" },
      { id: "confusables", label: "易混对照" },
    ];
    let body = "";
    if (state.wbTab === "assets") body = renderWbAssets();
    else if (state.wbTab === "sheets") body = renderWbSheets();
    else if (state.wbTab === "templates") body = renderWbTemplates();
    else if (state.wbTab === "trees") body = renderWbTrees();
    else if (state.wbTab === "confusables") body = renderWbConfusables();

    return `
      <div class="page-head">
        <div>
          <h2 class="page-title">资产与关系检索</h2>
          <p class="page-sub">按来源包、核验状态、来源仓库与格式检索核心资产与知识关系。</p>
        </div>
      </div>
      <div class="subtabs">
        ${tabs.map(t => `<button class="subtab ${state.wbTab === t.id ? "active" : ""}" data-wbtab="${t.id}">${t.label}</button>`).join("")}
      </div>
      ${body}
    `;
  }

  function renderWbAssets() {
    const packs = Array.from(new Set(ALL_CORE_ASSETS.map(a => a.pack || "base"))).sort();
    const repos = Array.from(new Set(ALL_CORE_ASSETS.map(a => a.repo || "").filter(Boolean))).sort();
    const exts = Array.from(new Set(ALL_CORE_ASSETS.map(a => a.ext || "").filter(Boolean))).sort();
    const q = state.assetQ.trim().toLowerCase();

    const filtered = ALL_CORE_ASSETS.filter(a => {
      if (state.assetPack !== "all" && (a.pack || "base") !== state.assetPack) return false;
      if (state.assetSt !== "all" && a.st !== state.assetSt) return false;
      if (state.assetRepo !== "all" && a.repo !== state.assetRepo) return false;
      if (state.assetExt !== "all" && a.ext !== state.assetExt) return false;
      if (q) {
        const meta = DOC_META.get(a.doc) || {};
        const hay = [a.id, a.doc, meta.zh, meta.en, a.hint, a.repo, a.pack].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const pageSize = 60;
    const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
    if (state.assetPage > totalPages) state.assetPage = totalPages;
    const slice = filtered.slice((state.assetPage - 1) * pageSize, state.assetPage * pageSize);

    return `
      <div class="toolbar">
        <input class="input" id="a-q" type="search" placeholder="搜索资产 ID / 文档 / 提示词…" value="${esc(state.assetQ)}" />
        <select class="select" id="a-pack">
          <option value="all" ${state.assetPack === "all" ? "selected" : ""}>来源包：全部</option>
          ${packs.map(p => {
            const info = parsePackDisplay(p);
            return `<option value="${esc(p)}" ${state.assetPack === p ? "selected" : ""}>[${esc(info.ver)}] ${esc(info.title)}</option>`;
          }).join("")}
        </select>
        <select class="select" id="a-st">
          <option value="all" ${state.assetSt === "all" ? "selected" : ""}>核验状态：全部</option>
          <option value="match" ${state.assetSt === "match" ? "selected" : ""}>match 已核验</option>
          <option value="auto_candidate" ${state.assetSt === "auto_candidate" ? "selected" : ""}>auto_candidate 候选</option>
          <option value="pending_visual_review" ${state.assetSt === "pending_visual_review" ? "selected" : ""}>pending_visual_review 待目审</option>
          <option value="rerouted" ${state.assetSt === "rerouted" ? "selected" : ""}>rerouted 已改挂</option>
          <option value="discarded" ${state.assetSt === "discarded" ? "selected" : ""}>discarded 已剔除</option>
        </select>
        <select class="select" id="a-repo">
          <option value="all" ${state.assetRepo === "all" ? "selected" : ""}>来源仓库：全部</option>
          ${repos.map(r => `<option value="${esc(r)}" ${state.assetRepo === r ? "selected" : ""}>${esc(r)}</option>`).join("")}
        </select>
        <select class="select" id="a-ext">
          <option value="all" ${state.assetExt === "all" ? "selected" : ""}>格式：全部</option>
          ${exts.map(e => `<option value="${esc(e)}" ${state.assetExt === e ? "selected" : ""}>${esc(e)}</option>`).join("")}
        </select>
        <span class="mono" style="font-size:12px;color:var(--quiet)">匹配 ${fmt(filtered.length)} 条</span>
      </div>
      ${slice.length ? `<div class="asset-grid">
        ${slice.map(a => {
          const meta = DOC_META.get(a.doc) || {};
          return `
            <div class="acard">
              <div class="acard-img${a.url ? " clickable" : ""}"${a.url ? ` data-lightbox-raw="${esc(a.url)}"` : ""}>
                ${a.url ? `<img src="${esc(resolveMedia(a.url))}" alt="${esc(a.hint || a.id)}" loading="lazy" onerror="window.__imgErr(this,'${esc(a.url)}')" />` : `<span class="card-empty">${esc(a.st)}</span>`}
              </div>
              <div class="acard-body">
                <div class="acard-doc" data-open-doc="${esc(meta.macro || a.doc)}">${esc(meta.zh || a.doc || a.id)}</div>
                <div class="mono" style="color:var(--quiet)">${esc(a.pack || "base")} · ${esc(a.ext || "—")}</div>
                <div>${statusTag(a.st)}</div>
              </div>
            </div>
          `;
        }).join("")}
      </div>` : `<div class="empty-state">无匹配资产。</div>`}
      ${totalPages > 1 ? `<div class="pager">
        <button class="btn" id="ap-prev" ${state.assetPage <= 1 ? "disabled" : ""}>上一页</button>
        <span class="mono">${state.assetPage} / ${totalPages}</span>
        <button class="btn" id="ap-next" ${state.assetPage >= totalPages ? "disabled" : ""}>下一页</button>
      </div>` : ""}
    `;
  }

  function renderWbSheets() {
    const sheets = D.contact_sheets || [];
    const groups = Array.from(new Set(sheets.map(s => s.group || "未分组")));
    const q = state.sheetQ.trim().toLowerCase();
    const list = sheets.filter(s => {
      if (state.sheetGroup !== "all" && (s.group || "未分组") !== state.sheetGroup) return false;
      if (q && ![s.name, s.group].join(" ").toLowerCase().includes(q)) return false;
      return true;
    });
    return `
      <div class="toolbar">
        <input class="input" id="sheet-q" type="search" placeholder="搜索联系表文件名 / 主题…" value="${esc(state.sheetQ)}" />
        <select class="select" id="sheet-group">
          <option value="all" ${state.sheetGroup === "all" ? "selected" : ""}>主题分组：全部 (${sheets.length})</option>
          ${groups.map(g => `<option value="${esc(g)}" ${state.sheetGroup === g ? "selected" : ""}>${esc(g)}</option>`).join("")}
        </select>
      </div>
      ${list.length ? `<div class="sheet-grid">
        ${list.map(s => `
          <div class="sheet-card" data-lightbox-raw="${esc(s.url)}">
            <img src="${esc(resolveMedia(s.url))}" alt="${esc(s.name)}" loading="lazy" onerror="window.__imgErr(this,'${esc(s.url)}')" />
            <div class="sheet-meta">
              <div style="font-weight:600">${esc(s.group || "联系表")}</div>
              <div class="mono" style="font-size:11px;color:var(--quiet)">${esc(s.name)}</div>
            </div>
          </div>
        `).join("")}
      </div>` : `<div class="empty-state">无匹配联系表。</div>`}
    `;
  }

  function renderWbTemplates() {
    const tmpls = D.templates || [];
    const subs = D.substrates || [];
    return `
      <section class="panel">
        <div class="panel-head"><h3 class="panel-title">模板映射 (${fmt(tmpls.length)})</h3></div>
        <div class="tbl-wrap">
          <table class="ledger">
            <thead><tr><th>Slug</th><th>显示名</th><th>类目</th><th>状态</th><th>映射文档</th></tr></thead>
            <tbody>
              ${tmpls.slice(0, 200).map(t => `
                <tr class="${t.doc ? "clickable" : ""}" ${t.doc ? `data-open-doc="${esc(t.doc)}"` : ""}>
                  <td class="mono">${esc(t.slug)}</td>
                  <td>${esc(t.name)}</td>
                  <td>${esc(CAT_LABELS[t.cat] || t.cat)}</td>
                  <td><span class="badge ${t.status === "active" ? "b-match" : "b-neutral"}">${esc(t.status)}</span></td>
                  <td class="mono">${esc(t.doc || "—")}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </section>
      <section class="panel">
        <div class="panel-head"><h3 class="panel-title">可印刷底板 (${fmt(subs.length)})</h3></div>
        <div class="asset-grid">
          ${subs.slice(0, 80).map(s => `
            <div class="acard">
              <div class="acard-img">${s.url ? `<img src="${esc(resolveMedia(s.url))}" alt="${esc(s.id)}" loading="lazy" onerror="window.__imgErr(this,'${esc(s.url)}')" />` : `<span class="card-empty">无图</span>`}</div>
              <div class="acard-body"><div class="mono">${esc(s.id)}</div><div style="color:var(--quiet)">${esc(s.cat_zh || s.sub || "")}</div></div>
            </div>
          `).join("")}
        </div>
      </section>
    `;
  }

  function renderWbTrees() {
    const ids = D.domain_tree_ids || [];
    const trees = ids.map(id => MACRO_BY_ID.get(id)).filter(Boolean);
    return trees.length ? `<div class="grid">
      ${trees.map(m => `
        <article class="card" data-open-doc="${esc(m.id)}">
          <div class="card-media">${m.preview ? `<img src="${esc(resolveMedia(m.preview))}" alt="${esc(m.zh)}" loading="lazy" onerror="window.__imgErr(this,'${esc(m.preview)}')" />` : `<span class="card-empty">无图</span>`}</div>
          <div class="card-body">
            <div class="card-zh">${esc(m.zh || m.id)}</div>
            <div class="card-en">${esc(m.en || "")}</div>
            <div class="card-meta"><span class="badge b-neutral">子项 ${fmt((m.subs || []).length)}</span><span class="badge b-match">已核验 ${fmt(m.verified_assets || 0)}</span></div>
          </div>
        </article>
      `).join("")}
    </div>` : `<div class="empty-state">无专题知识树条目。</div>`;
  }

  function renderWbConfusables() {
    const pairs = D.confusable_pairs || [];
    return pairs.length ? `<section class="panel"><div class="tbl-wrap"><table class="ledger">
      <thead><tr><th>实体 A</th><th>实体 B</th><th>类目</th></tr></thead>
      <tbody>
        ${pairs.slice(0, 200).map(p => `
          <tr>
            <td class="clickable" data-open-doc="${esc(p.a.macro || p.a.id)}"><strong>${esc(p.a.zh || p.a.id)}</strong><div class="mono" style="font-size:11px;color:var(--quiet)">${esc(p.a.id)}</div></td>
            <td class="clickable" data-open-doc="${esc(p.b.macro || p.b.id)}"><strong>${esc(p.b.zh || p.b.id)}</strong><div class="mono" style="font-size:11px;color:var(--quiet)">${esc(p.b.id)}</div></td>
            <td>${esc(CAT_LABELS[p.a.cat] || p.a.cat)}</td>
          </tr>
        `).join("")}
      </tbody>
    </table></div></section>` : `<div class="empty-state">无易混对照记录。</div>`;
  }

  function renderDlcMount() {
    const meta = D.dlc_mount;
    if (!meta || !meta.available) return `<div class="empty-state">当前快照未挂载 DLC 服务端映射。</div>`;
    if (!state.dlcLoaded) {
      loadShardScript(meta.url, "dlc_server_docs_v1", data => {
        state.dlcLoaded = data || {};
        if (state.tab === "dlc_mount") render();
      });
      return `<div class="page-head"><h2 class="page-title">DLC 服务端映射</h2></div><div class="empty-state">正在加载分片 ${esc(meta.url)}…</div>`;
    }
    const dlc = state.dlcLoaded;
    const sum = dlc.summary || {};
    const docs = dlc.dlc_docs || [];
    const q = state.dlcQ.trim().toLowerCase();
    const filtered = docs.filter(d => !q || [d.id, d.zh, d.en, d.sid].join(" ").toLowerCase().includes(q));
    return `
      <div class="page-head">
        <div>
          <h2 class="page-title">DLC 服务端映射</h2>
          <p class="page-sub">server_docs_v1 挂载索引 · 文档 ${fmt(docs.length)}</p>
        </div>
      </div>
      <div class="toolbar">
        <input class="input" id="dlc-q" type="search" placeholder="搜索 DLC 文档 ID / 名称…" value="${esc(state.dlcQ)}" />
      </div>
      <section class="panel"><div class="tbl-wrap"><table class="ledger">
        <thead><tr><th>Doc ID</th><th>中文名</th><th>英文名</th><th>Server ID</th><th>子包</th></tr></thead>
        <tbody>
          ${filtered.slice(0, 150).map(d => `
            <tr class="clickable" data-open-doc="${esc(resolveDocId(d.id))}">
              <td class="mono">${esc(d.id)}</td>
              <td>${esc(d.zh)}</td>
              <td>${esc(d.en)}</td>
              <td class="mono">${esc(d.sid || "—")}</td>
              <td class="mono">${esc(d.pack || "—")}</td>
            </tr>
          `).join("")}
        </tbody>
      </table></div></section>
    `;
  }

  function openDocDrawer(rawId) {
    const id = resolveDocId(rawId);
    const m = MACRO_BY_ID.get(id) || (SUB_BY_ID.has(id) ? MACRO_BY_ID.get(SUB_BY_ID.get(id).parent) : null);
    if (!m) return;
    if (state.drawerDoc !== m.id) {
      state.drawerDoc = m.id;
      state.drawerSubId = SUB_BY_ID.has(id) && id !== m.id ? id : null;
      state.drawerSubQ = "";
      state.drawerSubExpanded = false;
      state.drawerAssetScope = (ASSETS_BY_DOC.get(m.id) || []).length > 0 ? "direct" : "all";
    }
    renderDrawer();
    document.getElementById("drawer-backdrop").classList.add("open");
  }

  function renderDrawer() {
    const m = MACRO_BY_ID.get(state.drawerDoc);
    if (!m) return;
    const drawer = document.getElementById("drawer");
    const subs = m.subs || [];
    const works = m.works || [];
    const conf = m.conf || [];

    const directAssets = ASSETS_BY_DOC.get(m.id) || [];
    const subAssetsAll = [];
    for (const s of subs) {
      for (const a of (ASSETS_BY_DOC.get(s.id) || [])) subAssetsAll.push(a);
    }
    let shownAssets = [];
    let assetHeading = "";
    if (state.drawerSubId) {
      const selSub = subs.find(s => s.id === state.drawerSubId);
      shownAssets = (ASSETS_BY_DOC.get(state.drawerSubId) || []).slice(0, 60);
      assetHeading = `子模块资产：${esc((selSub && (selSub.zh || selSub.en)) || state.drawerSubId)} (${fmt(shownAssets.length)})`;
    } else if (state.drawerAssetScope === "all") {
      shownAssets = [...directAssets, ...subAssetsAll].slice(0, 60);
      assetHeading = `全部资产（含子模块） (${fmt(directAssets.length + subAssetsAll.length)})`;
    } else {
      shownAssets = directAssets.slice(0, 60);
      assetHeading = `主档直挂资产 (${fmt(directAssets.length)})`;
    }

    const subQ = state.drawerSubQ.trim().toLowerCase();
    const filteredSubs = subs.filter(s => !subQ || [s.id, s.zh, s.en, s.st, ...(s.al || [])].join(" ").toLowerCase().includes(subQ));
    const displaySubs = state.drawerSubExpanded ? filteredSubs : filteredSubs.slice(0, 60);

    drawer.innerHTML = `
      <div class="drawer-head">
        <div>
          <h2 class="drawer-title">${esc(m.zh || m.en || m.id)}</h2>
          <div class="mono" style="font-size:12px;color:var(--quiet);margin-top:4px">${esc(m.id)} · ${esc(CAT_LABELS[m.cat] || m.cat)}</div>
        </div>
        <button class="btn" id="drawer-close">关闭</button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:14px">
        <span class="badge b-match">已核验 ${fmt(m.verified_assets || 0)}</span>
        <span class="badge b-auto_candidate">候选 ${fmt(m.auto_assets || 0)}</span>
        <span class="badge b-pending_visual_review">待目审 ${fmt(m.pending_assets || 0)}</span>
        <span class="badge b-neutral">有效合计 ${fmt(m.active_assets || 0)}</span>
        ${m.sec ? `<span class="badge b-neutral">${esc(SEC_LABELS[m.sec] || m.sec)}</span>` : ""}
      </div>
      ${m.sum ? `<div class="sec-block"><div class="sec-h">摘要</div><p style="margin:0;font-size:13px">${esc(m.sum)}</p></div>` : ""}
      ${(m.al || []).length ? `<div class="sec-block"><div class="sec-h">别名</div><div style="font-size:12px;color:var(--quiet)">${m.al.map(esc).join(" / ")}</div></div>` : ""}
      ${(m.anc || []).length ? `<div class="sec-block"><div class="sec-h">视觉锚点</div><ul class="anchor-list">${m.anc.map(a => `<li>${esc(a)}</li>`).join("")}</ul></div>` : ""}
      ${conf.length ? `<div class="sec-block"><div class="sec-h">易混对象</div><div style="display:flex;flex-wrap:wrap;gap:6px">${conf.map(cid => `<button class="btn" data-open-doc="${esc(cid)}">${esc((DOC_META.get(cid) || {}).zh || cid)}</button>`).join("")}</div></div>` : ""}
      ${works.length ? `<div class="sec-block"><div class="sec-h">作品树 (${fmt(works.length)})</div><div class="tbl-wrap"><table class="ledger"><thead><tr><th>作品</th><th class="num">角色</th><th class="num">有图</th></tr></thead><tbody>${works.map(w => `<tr><td>${esc(w.zh || w.en || w.id)}</td><td class="num">${fmt(w.tot)}</td><td class="num">${fmt(w.img)}</td></tr>`).join("")}</tbody></table></div></div>` : ""}
      ${subs.length ? `<div class="sec-block">
        <div class="sec-h" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <span>子模块 (${fmt(filteredSubs.length)}${subQ ? ` / ${fmt(subs.length)}` : ""})</span>
          ${subs.length > 12 ? `<input class="input" id="drawer-sub-q" type="search" placeholder="搜索子模块…" value="${esc(state.drawerSubQ)}" style="min-width:160px;padding:3px 8px;font-size:12px" />` : ""}
        </div>
        <div class="sub-grid">${displaySubs.map(s => {
          const sAssets = ASSETS_BY_DOC.get(s.id) || [];
          const activeCnt = sAssets.filter(a => a.st !== "discarded").length;
          const thumb = (s.catalog && s.catalog.local_image) || (sAssets.find(a => a.url && a.st !== "discarded") || {}).url || "";
          const isActive = state.drawerSubId === s.id;
          return `<button type="button" class="sub-card${isActive ? " active" : ""}" data-select-sub="${esc(s.id)}">
            ${thumb ? `<img src="${esc(resolveMedia(thumb))}" alt="${esc(s.zh || s.id)}" loading="lazy" onerror="window.__imgErr(this,'${esc(thumb)}')" />` : `<div class="sub-empty">无图</div>`}
            <div style="font-weight:600;font-size:12px">${esc(s.zh || s.en || s.id)}</div>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:4px">
              <span class="mono" style="font-size:10px;color:var(--quiet)">${esc(s.st || "")}</span>
              <span class="badge b-neutral">${fmt(activeCnt)} 图</span>
            </div>
          </button>`;
        }).join("")}</div>
        ${filteredSubs.length > 60 ? `<div style="margin-top:8px;text-align:center"><button type="button" class="btn" id="drawer-sub-toggle">${state.drawerSubExpanded ? "收起至前 60 项" : `展开全部 (${fmt(filteredSubs.length)})`}</button></div>` : ""}
      </div>` : ""}
      <div class="sec-block">
        <div class="sec-h" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <span>${assetHeading}</span>
          <span style="display:flex;gap:6px;align-items:center">
            ${state.drawerSubId ? `<button type="button" class="chip active" id="drawer-sub-clear">切回主档</button>` : `
              <button type="button" class="chip ${state.drawerAssetScope === "direct" ? "active" : ""}" data-asset-scope="direct">仅主档 (${fmt(directAssets.length)})</button>
              <button type="button" class="chip ${state.drawerAssetScope === "all" ? "active" : ""}" data-asset-scope="all">含子模块 (${fmt(directAssets.length + subAssetsAll.length)})</button>
            `}
          </span>
        </div>
        ${shownAssets.length ? `<div class="asset-grid">${shownAssets.map(a => `
          <div class="acard">
            <div class="acard-img${a.url ? " clickable" : ""}"${a.url ? ` data-lightbox-raw="${esc(a.url)}"` : ""}>${a.url ? `<img src="${esc(resolveMedia(a.url))}" alt="${esc(a.hint || a.id)}" loading="lazy" onerror="window.__imgErr(this,'${esc(a.url)}')" />` : `<span class="card-empty">${esc(a.st)}</span>`}</div>
            <div class="acard-body">
              <div class="mono" style="color:var(--quiet)">${esc(a.pack || "base")}</div>
              <div>${statusTag(a.st)}</div>
            </div>
          </div>
        `).join("")}</div>` : `<div class="empty-state" style="padding:18px">当前筛选范围内无挂载资产。</div>`}
      </div>
    `;
    drawer.querySelector("#drawer-close").addEventListener("click", closeDrawer);
    drawer.querySelectorAll("[data-open-doc]").forEach(el => {
      el.addEventListener("click", () => openDocDrawer(el.getAttribute("data-open-doc")));
    });
    drawer.querySelectorAll("[data-select-sub]").forEach(el => {
      el.addEventListener("click", () => {
        const sid = el.getAttribute("data-select-sub");
        state.drawerSubId = state.drawerSubId === sid ? null : sid;
        renderDrawer();
      });
    });
    const subClear = drawer.querySelector("#drawer-sub-clear");
    if (subClear) subClear.addEventListener("click", () => { state.drawerSubId = null; renderDrawer(); });
    drawer.querySelectorAll("[data-asset-scope]").forEach(el => {
      el.addEventListener("click", () => { state.drawerAssetScope = el.getAttribute("data-asset-scope"); renderDrawer(); });
    });
    const subQEl = drawer.querySelector("#drawer-sub-q");
    if (subQEl) subQEl.addEventListener("input", () => { state.drawerSubQ = subQEl.value; state.drawerSubExpanded = false; renderKeepFocus(); });
    const subToggle = drawer.querySelector("#drawer-sub-toggle");
    if (subToggle) subToggle.addEventListener("click", () => { state.drawerSubExpanded = !state.drawerSubExpanded; renderDrawer(); });
    drawer.querySelectorAll("[data-lightbox-raw]").forEach(el => {
      el.addEventListener("click", () => {
        document.getElementById("lightbox-img").src = resolveFullMedia(el.getAttribute("data-lightbox-raw"));
        document.getElementById("lightbox").classList.add("open");
      });
    });
  }

  function closeDrawer() {
    document.getElementById("drawer-backdrop").classList.remove("open");
    state.drawerDoc = null;
  }

  function render() {
    renderRail();
    const main = document.getElementById("main");
    if (state.tab === "inventory") main.innerHTML = renderInventory();
    else if (state.tab.startsWith("island:")) main.innerHTML = renderIsland(state.tab.slice(7));
    else if (state.tab === "cov:templates") main.innerHTML = renderTemplateCoverage();
    else if (state.tab.startsWith("cov:")) main.innerHTML = renderCoverage(state.tab.slice(4));
    else if (state.tab.startsWith("aux:")) main.innerHTML = renderAuxPool(state.tab.slice(4));
    else if (state.tab === "workbench") main.innerHTML = renderWorkbench();
    else if (state.tab === "dlc_mount") main.innerHTML = renderDlcMount();
    else main.innerHTML = renderInventory();
    bindMainEvents(main);
  }

  function bindMainEvents(main) {
    main.querySelectorAll("[data-jump-tab]").forEach(el => {
      el.addEventListener("click", () => setTab(el.getAttribute("data-jump-tab")));
    });
    main.querySelectorAll("[data-jump-sec]").forEach(el => {
      el.addEventListener("click", () => setTab("island:brand_trademark", { islandSec: el.getAttribute("data-jump-sec") }));
    });
    main.querySelectorAll("[data-jump-pack]").forEach(el => {
      el.addEventListener("click", () => {
        state.assetPage = 1;
        setTab("workbench", { wbTab: "assets", assetPack: el.getAttribute("data-jump-pack"), assetSt: "all" });
      });
    });
    main.querySelectorAll("[data-jump-st]").forEach(el => {
      el.addEventListener("click", () => {
        state.assetPage = 1;
        setTab("workbench", { wbTab: "assets", assetSt: el.getAttribute("data-jump-st"), assetPack: "all" });
      });
    });
    main.querySelectorAll("[data-open-doc]").forEach(el => {
      el.addEventListener("click", () => openDocDrawer(el.getAttribute("data-open-doc")));
    });
    main.querySelectorAll("[data-lightbox-raw]").forEach(el => {
      el.addEventListener("click", () => {
        document.getElementById("lightbox-img").src = resolveFullMedia(el.getAttribute("data-lightbox-raw"));
        document.getElementById("lightbox").classList.add("open");
      });
    });

    // Island controls
    const iq = main.querySelector("#island-q");
    if (iq) iq.addEventListener("input", () => { state.islandQ = iq.value; state.islandPage = 1; renderKeepFocus(); });
    const ist = main.querySelector("#island-status");
    if (ist) ist.addEventListener("change", () => { state.islandStatus = ist.value; state.islandPage = 1; render(); });
    const iso = main.querySelector("#island-sort");
    if (iso) iso.addEventListener("change", () => { state.islandSort = iso.value; state.islandPage = 1; render(); });
    main.querySelectorAll("[data-sec]").forEach(el => el.addEventListener("click", () => { state.islandSec = el.getAttribute("data-sec"); state.islandPage = 1; render(); }));
    main.querySelectorAll("[data-era]").forEach(el => el.addEventListener("click", () => { state.islandEra = el.getAttribute("data-era"); state.islandPage = 1; render(); }));
    const ipPrev = main.querySelector("#ip-prev");
    if (ipPrev) ipPrev.addEventListener("click", () => { state.islandPage--; render(); window.scrollTo(0, 0); });
    const ipNext = main.querySelector("#ip-next");
    if (ipNext) ipNext.addEventListener("click", () => { state.islandPage++; render(); window.scrollTo(0, 0); });

    // Coverage search
    const cq = main.querySelector("#cov-q");
    if (cq) cq.addEventListener("input", () => { state.covQ = cq.value; renderKeepFocus(); });
    const tq = main.querySelector("#tpl-q");
    if (tq) tq.addEventListener("input", () => { state.tplQ = tq.value; renderKeepFocus(); });
    const tc = main.querySelector("#tpl-cat");
    if (tc) tc.addEventListener("change", () => { state.tplCat = tc.value; render(); });
    main.querySelectorAll("[data-tpl-slice]").forEach(el => {
      el.addEventListener("click", () => { state.tplSlice = el.getAttribute("data-tpl-slice"); render(); });
    });

    // Aux pool controls
    const auxQ = main.querySelector("#aux-q");
    if (auxQ) auxQ.addEventListener("input", () => { state.auxQ = auxQ.value; state.auxPage = 1; renderKeepFocus(); });
    const auxPrev = main.querySelector("#aux-prev");
    if (auxPrev) auxPrev.addEventListener("click", () => { state.auxPage--; render(); window.scrollTo(0, 0); });
    const auxNext = main.querySelector("#aux-next");
    if (auxNext) auxNext.addEventListener("click", () => { state.auxPage++; render(); window.scrollTo(0, 0); });

    // Workbench controls
    main.querySelectorAll("[data-wbtab]").forEach(el => el.addEventListener("click", () => { state.wbTab = el.getAttribute("data-wbtab"); render(); }));
    const aq = main.querySelector("#a-q");
    if (aq) aq.addEventListener("input", () => { state.assetQ = aq.value; state.assetPage = 1; renderKeepFocus(); });
    const apack = main.querySelector("#a-pack");
    if (apack) apack.addEventListener("change", () => { state.assetPack = apack.value; state.assetPage = 1; render(); });
    const ast = main.querySelector("#a-st");
    if (ast) ast.addEventListener("change", () => { state.assetSt = ast.value; state.assetPage = 1; render(); });
    const arepo = main.querySelector("#a-repo");
    if (arepo) arepo.addEventListener("change", () => { state.assetRepo = arepo.value; state.assetPage = 1; render(); });
    const aext = main.querySelector("#a-ext");
    if (aext) aext.addEventListener("change", () => { state.assetExt = aext.value; state.assetPage = 1; render(); });
    const apPrev = main.querySelector("#ap-prev");
    if (apPrev) apPrev.addEventListener("click", () => { state.assetPage--; render(); window.scrollTo(0, 0); });
    const apNext = main.querySelector("#ap-next");
    if (apNext) apNext.addEventListener("click", () => { state.assetPage++; render(); window.scrollTo(0, 0); });

    const sq = main.querySelector("#sheet-q");
    if (sq) sq.addEventListener("input", () => { state.sheetQ = sq.value; renderKeepFocus(); });
    const sg = main.querySelector("#sheet-group");
    if (sg) sg.addEventListener("change", () => { state.sheetGroup = sg.value; render(); });

    const dq = main.querySelector("#dlc-q");
    if (dq) dq.addEventListener("input", () => { state.dlcQ = dq.value; renderKeepFocus(); });
  }

  document.getElementById("drawer-backdrop").addEventListener("click", e => {
    if (e.target.id === "drawer-backdrop") closeDrawer();
  });
  document.getElementById("lightbox").addEventListener("click", () => {
    document.getElementById("lightbox").classList.remove("open");
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") {
      closeDrawer();
      document.getElementById("lightbox").classList.remove("open");
    }
  });

  // Hash routing
  function applyHash() {
    const h = location.hash || "";
    if (h === "#arch" || h === "#pool-plan") {
      state.tab = "inventory";
      closeDrawer();
      render();
    } else if (h === "#workbench" || h === "#assets") {
      state.tab = "workbench";
      state.wbTab = "assets";
      closeDrawer();
      render();
    } else if (h === "#cov-templates") {
      state.tab = "cov:templates";
      closeDrawer();
      render();
    } else if (h.startsWith("#doc?")) {
      const id = new URLSearchParams(h.slice(5)).get("id");
      render();
      if (id) openDocDrawer(id);
    } else if (h.startsWith("#doc=")) {
      const id = decodeURIComponent(h.slice(5));
      render();
      if (id) openDocDrawer(id);
    } else {
      render();
    }
  }
  window.addEventListener("hashchange", applyHash);
  applyHash();
})();
</script>
</body>
</html>
"""

def run_build_gallery(
    store_dir: Path = DEFAULT_STORE_DIR,
    coding_root: Path = CODING_ROOT,
) -> dict[str, Any]:
    """Generates static offline/local HTML gallery (`store/gallery/{index.html,data.js,shards/,thumbs/,sheets/}`)."""
    paths = StorePaths(store_dir)
    gallery_dir = paths.gallery_dir
    shards_dir = gallery_dir / "shards"
    gallery_dir.mkdir(parents=True, exist_ok=True)
    shards_dir.mkdir(parents=True, exist_ok=True)

    payload, stats = build_gallery_payload(store_dir=store_dir, coding_root=coding_root)
    aux_shards_payload = payload.pop("_aux_shards_payload", {})
    shards_written: list[str] = []
    for pid, shard_obj in aux_shards_payload.items():
        shard_path = shards_dir / f"{pid}.js"
        shard_json = json.dumps(shard_obj, ensure_ascii=False, separators=(",", ":"))
        shard_path.write_text(
            "window.IP_FLYWHEEL_SHARDS = window.IP_FLYWHEEL_SHARDS || {};\n"
            f'window.IP_FLYWHEEL_SHARDS["{pid}"] = {shard_json};\n',
            encoding="utf-8",
        )
        shards_written.append(f"shards/{pid}.js")

    assets_list = payload.get("assets") or []
    assets_shard_path = shards_dir / "gallery_assets.js"
    if len(assets_list) > 2000:
        assets_json = json.dumps(assets_list, ensure_ascii=False, separators=(",", ":"))
        assets_shard_path.write_text(
            f"window.IP_FLYWHEEL_GALLERY_ASSETS = {assets_json};\n",
            encoding="utf-8",
        )
        payload["assets"] = []
    else:
        assets_shard_path.write_text(
            "window.IP_FLYWHEEL_GALLERY_ASSETS = null;\n",
            encoding="utf-8",
        )
    shards_written.append("shards/gallery_assets.js")

    data_js_path = gallery_dir / "data.js"
    html_path = paths.gallery_html

    json_str = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    data_js_path.write_text(f"window.IP_FLYWHEEL_GALLERY = {json_str};\n", encoding="utf-8")
    html_path.write_text(_HTML_TEMPLATE, encoding="utf-8")

    return {
        "gallery_html": str(html_path),
        "data_js": str(data_js_path),
        "data_js_mb": round(data_js_path.stat().st_size / (1024 * 1024), 2),
        "html_kb": round(html_path.stat().st_size / 1024, 1),
        "shards_written": shards_written,
        **stats,
    }


def export_standalone_gallery(
    store_dir: Path = DEFAULT_STORE_DIR,
    output_path: Path | None = None,
    thumb_max_px: int = 160,
    thumb_quality: int = 68,
) -> dict[str, Any]:
    """Export a single-file, zero-external-dependency static interactive gallery HTML."""
    import base64
    import io
    from PIL import Image

    paths = StorePaths(store_dir)
    gallery_dir = paths.gallery_dir
    if not (gallery_dir / "index.html").is_file() or not (gallery_dir / "data.js").is_file():
        run_build_gallery(store_dir=store_dir)

    def _safe_js(text: str) -> str:
        return text.replace("</", "<\\/")

    data_raw = (gallery_dir / "data.js").read_text(encoding="utf-8")
    payload = json.loads(data_raw.split("=", 1)[1].strip().rstrip(";"))
    payload["workbench_batches"] = []

    assets_raw = (gallery_dir / "shards" / "gallery_assets.js").read_text(encoding="utf-8")
    assets_obj = json.loads(assets_raw.split("=", 1)[1].strip().rstrip(";"))
    if isinstance(assets_obj, list):
        for a in assets_obj:
            a.pop("batch", None)

    shards_dir = gallery_dir / "shards"
    inlined_shards: list[str] = []
    for shard_name in ("public_visual_primitives.js", "dlc_server_docs_v1.js", "tech_software_icons.js"):
        sp = shards_dir / shard_name
        if sp.is_file():
            inlined_shards.append(f"<script>\n{_safe_js(sp.read_text(encoding='utf-8'))}\n</script>")

    out = output_path or (store_dir.parent / "gallery_standalone.html")
    media_base = os.path.relpath(gallery_dir.resolve(), out.parent.resolve()).replace("\\", "/") + "/"

    # Build lookup of first active non-discarded asset url per doc_id
    first_asset_url: dict[str, str] = {}
    if isinstance(assets_obj, list):
        for a in assets_obj:
            did = str(a.get("doc") or "")
            u = str(a.get("url") or "")
            if did and u and a.get("st") != "discarded" and did not in first_asset_url:
                first_asset_url[did] = u

    macro_cover_urls: set[str] = set()
    small_thumb_urls: set[str] = set()
    for m in (payload.get("macros") or []):
        prev = str(m.get("preview") or "")
        if prev:
            macro_cover_urls.add(prev)
        for cp in (m.get("c_prev") or []):
            cu = str((cp.get("url") if isinstance(cp, dict) else cp) or "")
            if cu and cu not in macro_cover_urls:
                small_thumb_urls.add(cu)
        for s in (m.get("subs") or []):
            cat_img = str(((s.get("catalog") or {}).get("local_image")) or "")
            su = cat_img or first_asset_url.get(str(s.get("id") or ""), "")
            if su and su not in macro_cover_urls:
                small_thumb_urls.add(su)

    def _encode_thumb(args: tuple[str, int, int]) -> tuple[str, str] | None:
        rel_u, max_px, qual = args
        src_p = gallery_dir / rel_u
        if not src_p.is_file():
            return None
        try:
            with Image.open(src_p) as im:
                if im.mode in ("RGBA", "LA", "P"):
                    bg = Image.new("RGB", im.size, (246, 247, 245))
                    im_c = im.convert("RGBA")
                    bg.paste(im_c, mask=im_c.split()[-1])
                    im_out = bg
                else:
                    im_out = im.convert("RGB")
                im_out.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                im_out.save(buf, format="WEBP", quality=qual)
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                return rel_u, f"data:image/webp;base64,{b64}"
        except Exception:
            return None

    jobs = [(u, thumb_max_px, thumb_quality) for u in sorted(macro_cover_urls)]
    jobs.extend((u, 96, 52) for u in sorted(small_thumb_urls))
    embedded_thumbs: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for res in pool.map(_encode_thumb, jobs):
            if res is not None:
                embedded_thumbs[res[0]] = res[1]

    html = (gallery_dir / "index.html").read_text(encoding="utf-8")
    data_js_inline = "window.IP_FLYWHEEL_GALLERY = " + _safe_js(json.dumps(payload, ensure_ascii=False, separators=(",", ":"))) + ";"
    assets_js_inline = "window.IP_FLYWHEEL_GALLERY_ASSETS = " + _safe_js(json.dumps(assets_obj, ensure_ascii=False, separators=(",", ":"))) + ";"
    thumbs_js_inline = "window.__EMBEDDED_THUMBS__ = " + _safe_js(json.dumps(embedded_thumbs, ensure_ascii=False, separators=(",", ":"))) + ";"
    media_base_inline = f"window.__MEDIA_BASE__ = {json.dumps(media_base)};"

    bundle_scripts = "\n".join([
        "<script>window.__IS_STANDALONE__ = true;</script>",
        f"<script>{media_base_inline}</script>",
        f"<script>\n{data_js_inline}\n</script>",
        f"<script>\n{assets_js_inline}\n</script>",
        f"<script>\n{thumbs_js_inline}\n</script>",
        *inlined_shards,
    ])
    html = html.replace(
        '<script src="data.js"></script>\n<script src="shards/gallery_assets.js"></script>',
        bundle_scripts,
    )
    out.write_text(html, encoding="utf-8")
    return {
        "standalone_html": str(out),
        "size_mb": round(out.stat().st_size / (1024 * 1024), 2),
        "embedded_thumbs": len(embedded_thumbs),
        "inlined_shards": len(inlined_shards),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build unified IP Flywheel Swiss Archival Light-Table Island Gallery.")
    parser.add_argument("--store-dir", type=Path, default=DEFAULT_STORE_DIR)
    parser.add_argument("--standalone", type=Path, default=None, help="Also export a single-file static interactive HTML.")
    args = parser.parse_args()
    result = run_build_gallery(store_dir=args.store_dir)
    if args.standalone is not None:
        result["standalone"] = export_standalone_gallery(store_dir=args.store_dir, output_path=args.standalone)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
