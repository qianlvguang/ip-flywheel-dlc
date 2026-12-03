#!/usr/bin/env python3
"""构建和渲染按全国图鉴编号组织的宝可梦索引。"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
PACK = ROOT / "packs" / "pokemon_index_v1"
SERVER_MANIFEST = ROOT / "packs" / "server_docs_v1" / "mount_manifest.jsonl"
OFFICIAL_ART = "https://www.pokemon.com/static-assets/content-assets/cms2/img/pokedex/full/"
SOURCE_TABLES = ("pokemon_species", "pokemon_species_names", "pokemon", "languages", "generations")
GEN_LABELS = ("第一世代", "第二世代", "第三世代", "第四世代", "第五世代", "第六世代", "第七世代", "第八世代", "第九世代")
LANG_ORDER = ("zh-Hans", "en", "ja", "zh-Hant", "ko", "fr", "de", "es", "es-419", "it", "ja-Latn", "ja-Hrkt")
LEGACY = {
    "ash_ketchum": (None, "human", "小智"),
    "blastoise_shiny": (9, "form", "异色水箭龟"),
    "bulbasaur_shiny": (1, "form", "异色妙蛙种子"),
    "charizard_official": (6, "image_variant", "喷火龙官方立绘"),
    "charizard_shiny_black": (6, "form", "异色喷火龙"),
    "eevee_shiny": (133, "form", "异色伊布"),
    "gengar_shiny": (94, "form", "异色耿鬼"),
    "pikachu_back_sprite": (25, "image_variant", "皮卡丘对战背影"),
    "pikachu_official": (25, "image_variant", "皮卡丘官方立绘"),
    "pikachu_pixel": (25, "image_variant", "皮卡丘像素图"),
    "pikachu_shiny": (25, "form", "异色皮卡丘"),
    "ponyta_galar": (77, "form", "小火马（伽勒尔的样子）"),
    "sceptile_mega": (254, "form", "超级蜥蜴王"),
    "伊布": (133, "alias", "伊布"),
    "喷火龙": (6, "alias", "喷火龙"),
    "宝可梦列表": (None, "collection", "宝可梦列表"),
    "宝可梦系列": (None, "collection", "宝可梦系列"),
    "皮卡丘": (25, "alias", "皮卡丘"),
}


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_table(directory: Path, name: str) -> list[dict]:
    with (directory / f"{name}.csv").open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_json(path: Path, payload: dict) -> None:
    stage = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    stage.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stage.replace(path)


def number_links(manifest: Path) -> dict[int, dict]:
    links: dict[int, dict] = {}
    ids: set[str] = set()
    for row in read_jsonl(manifest):
        if row.get("match_via") != "pokemon_dex_no":
            continue
        match = re.fullmatch(r"No\.(\d+)\s+(.+)", row["name"])
        target = row["target_doc_id"]
        if not match or not target.startswith("pokemon__") or target in ids:
            raise ValueError(f"无效或重复的宝可梦挂载记录 {row['server_doc_id']}")
        number = int(match[1])
        if number in links:
            raise ValueError(f"重复的全国图鉴编号 {number}")
        ids.add(target)
        links[number] = {"doc_id": target, "server_doc_id": row["server_doc_id"], "server_name": match[2]}
    return links


def build_index(source: Path, docs_path: Path, pack: Path) -> dict:
    rows = {name: read_table(source, name) for name in SOURCE_TABLES}
    revision = (source / "revision").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("请提供固定的 PokeAPI Git 提交")
    species = {int(r["id"]): r for r in rows["pokemon_species"]}
    links = number_links(SERVER_MANIFEST)
    generations = {int(r["id"]) for r in rows["generations"]}
    if set(species) != set(links) or generations != set(range(1, len(GEN_LABELS) + 1)):
        raise ValueError("全国图鉴分母发生变化，请先核对新增或缺失的编号")
    default_species = {r["identifier"]: int(r["species_id"]) for r in rows["pokemon"] if r["is_default"] == "1"}
    docs = {d["doc_id"]: d for d in read_jsonl(docs_path) if d.get("parent_doc_id") == "pokemon"}
    match_ids = {row["doc_id"] for row in links.values()}
    legacy_ids = {f"pokemon__{suffix}" for suffix in LEGACY}
    if set(docs) != match_ids | legacy_ids:
        raise ValueError(f"宝可梦档案尚未分类 {sorted(set(docs) ^ (match_ids | legacy_ids))}")
    lang = {r["id"]: r["identifier"] for r in rows["languages"] if r["official"] == "1"}
    lang.update({key: tag for key, value in lang.items() for tag in LANG_ORDER if tag.lower() == value.lower()})
    lang = {key: "ja-Latn" if value == "ja-roma" else value for key, value in lang.items()}
    names: dict[int, dict[str, str]] = defaultdict(dict)
    for r in rows["pokemon_species_names"]:
        if r["local_language_id"] in lang and r["name"].strip():
            names[int(r["pokemon_species_id"])][lang[r["local_language_id"]]] = r["name"]
    legacy: list[dict] = []
    for suffix, (number, kind, title) in LEGACY.items():
        doc_id = f"pokemon__{suffix}"
        legacy.append({"doc_id": doc_id, "dex_number": number, "kind": kind, "title": title})
    entries = []
    for number, r in sorted(species.items()):
        link = links[number]
        doc = docs[link["doc_id"]]
        slug = link["doc_id"].removeprefix("pokemon__").replace("_", "-")
        if slug != r["identifier"] and default_species.get(slug) != number:
            raise ValueError(f"编号与默认形态均无法核对 {number} / {doc['doc_id']}")
        localized = {tag: names[number][tag] for tag in LANG_ORDER if tag in names[number]}
        if not {"zh-Hans", "zh-Hant", "en", "ja"}.issubset(localized):
            raise ValueError(f"主要语种名称不完整 {number}")
        official_slug = r["identifier"]
        entries.append({
            **link,
            "dex_number": number,
            "generation": int(r["generation_id"]),
            "names": localized,
            "default_form_slug": slug if slug != official_slug else None,
            "art_url": f"{OFFICIAL_ART}{number:03d}.png",
            "official_page": f"https://zukan.pokemon.co.jp/detail/{number:04d}",
        })
    payload = {
        "schema_version": 1,
        "ip_doc_id": "pokemon",
        "source": {
            "official_pokedex": "https://www.pokemon.com/pokedex/",
            "dataset_revision": revision,
            "dataset_url": f"https://github.com/PokeAPI/pokeapi/tree/{quote(revision)}/data/v2/csv",
            "source_hashes": {f"{name}.csv": hashlib.sha256((source / f"{name}.csv").read_bytes()).hexdigest()
                              for name in SOURCE_TABLES},
        },
        "generations": [{"id": i, "label": label} for i, label in enumerate(GEN_LABELS, 1)],
        "entries": entries,
        "legacy": legacy,
    }
    pack.mkdir(parents=True, exist_ok=True)
    write_json(pack / "index.json", payload)
    return payload


def prepare_gallery(pack: Path, gallery: Path) -> tuple[int, int]:
    from PIL import Image

    payload = json.loads((pack / "index.json").read_text(encoding="utf-8"))
    image_manifest = pack / "art_manifest.jsonl"
    art = {row["dex_number"]: row for row in read_jsonl(image_manifest)} if image_manifest.is_file() else {}
    thumbs = gallery / "pokemon_art"
    thumbs.mkdir(parents=True, exist_ok=True)
    def thumbnail(row: dict) -> str:
        number = row["dex_number"]
        record = art.get(number)
        if not record or record["source_url"] != row["art_url"]:
            return ""
        src = (pack / record["pack_rel_path"]).resolve()
        if not src.is_relative_to(pack.resolve()) or not src.is_file():
            return ""
        if hashlib.sha256(src.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError(f"官网原图哈希有变 {src.name}")
        dest = thumbs / f"{number:04d}_{record['sha256'][:12]}.webp"
        if not dest.is_file():
            with Image.open(src) as im:
                im.thumbnail((280, 280), Image.Resampling.LANCZOS)
                staging = dest.with_name(f".{dest.name}.{os.getpid()}.tmp")
                im.save(staging, "WEBP", quality=86, method=4)
                staging.replace(dest)
        return f"pokemon_art/{dest.name}"
    with ThreadPoolExecutor(max_workers=8) as pool:
        for row, thumb in zip(payload["entries"], pool.map(thumbnail, payload["entries"]), strict=True):
            row["local_image"] = thumb
    catalogs = gallery / "entity_catalogs"
    catalogs.mkdir(exist_ok=True)
    write_json(catalogs / "pokemon.json", {
        "doc_id": payload["ip_doc_id"],
        "group_label": "世代",
        "entry_label": "物种",
        "number_label": "全国图鉴编号",
        "groups": payload["generations"],
        "entries": [{
            "doc_id": row["doc_id"],
            "number": row["dex_number"],
            "group_id": row["generation"],
            "names": {**row["names"], "zh-Hans": row["names"]["zh-Hans"].replace("・", "·")},
            "aliases": list(dict.fromkeys([row["server_name"], row["names"]["zh-Hans"]])),
            "local_image": row["local_image"],
            "sha256": art[row["dex_number"]]["sha256"] if row["local_image"] else "",
            "remote_image": row["art_url"],
            "source_url": row["official_page"],
        } for row in payload["entries"]],
        "related": payload["legacy"],
    })
    # Preserve bookmarked links to the former secondary page.
    index_page = gallery / "pokemon_index.html"
    staging = gallery / f".{index_page.name}.{os.getpid()}.tmp"
    staging.write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="0; url=index.html#pokemon">'
        '<title>宝可梦档案</title><a href="index.html#pokemon">打开宝可梦档案</a></html>\n',
        encoding="utf-8",
    )
    staging.replace(index_page)
    return len(payload["entries"]), sum(bool(row["local_image"]) for row in payload["entries"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=PACK)
    parser.add_argument("--source-dir", type=Path)
    parser.add_argument("--docs", type=Path)
    parser.add_argument("--gallery-dir", type=Path)
    args = parser.parse_args()
    if bool(args.source_dir) != bool(args.docs) or not (args.source_dir or args.gallery_dir):
        parser.error("构建索引需同时指定 --source-dir 与 --docs；准备图库可单独指定 --gallery-dir")
    if args.source_dir:
        print(f"已对齐全国图鉴 {len(build_index(args.source_dir, args.docs, args.pack)['entries'])} 个物种")
    if args.gallery_dir:
        total, local = prepare_gallery(args.pack, args.gallery_dir)
        print(f"主图库档案已准备 {total} 个物种和 {local} 张本地参考图")


if __name__ == "__main__":
    main()
