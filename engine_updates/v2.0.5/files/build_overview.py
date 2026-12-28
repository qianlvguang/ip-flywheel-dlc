"""为当前本机已完成迁移核验的快照生成离线导览。不读取远程数据。"""
import argparse
import base64
import json
import mimetypes
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

from config import DEFAULT_STORE_DIR, FLYWHEEL_ROOT
from lock_schema import read_knowledge_lock
from resolve_snapshot import validate
from schemas import read_jsonl

ISLAND_META = [
    ("media_anime_game", "动漫 / 游戏 / 影视", "core"),
    ("official_flag_emblem", "国旗 / 徽章 / 官方标识", "core"),
    ("brand_trademark", "商业品牌 / 商标", "core"),
    ("sports_university", "体育俱乐部 / 高校", "core"),
    ("celebrity_band_artist", "艺人 / 乐队 / 创作者", "core"),
    ("culture_art_motifs", "文化 / 艺术纹样", "core"),
    ("iconic_product_design", "经典工业产品设计", "core"),
    ("tech_software_icons", "科技 / 软件图标", "auxiliary"),
    ("public_visual_primitives", "公共视觉基元", "auxiliary"),
]


def _compute_islands(docs_list, assets):
    docs_by_id = {d["doc_id"]: d for d in docs_list}
    stats = {
        key: {
            "key": key,
            "label": label,
            "tier": tier,
            "macros": 0,
            "submodules": 0,
            "pictured_macro_ids": set(),
            "unique_match": set(),
            "unique_auto_candidate": set(),
            "unique_pending_visual_review": set(),
        }
        for key, label, tier in ISLAND_META
    }
    for d in docs_list:
        cat = d.get("category_type")
        if cat not in stats:
            continue
        if d.get("doc_level") == "macro":
            stats[cat]["macros"] += 1
        elif d.get("doc_level") == "submodule":
            stats[cat]["submodules"] += 1

    for a in assets:
        did = a.get("mounted_doc_id")
        if not did or did not in docs_by_id:
            continue
        doc = docs_by_id[did]
        cat = doc.get("category_type")
        if cat not in stats:
            continue
        row = stats[cat]
        sha = a.get("sha256")
        status = a.get("verify_status")
        if status == "match" and sha:
            row["unique_match"].add(sha)
        elif status == "auto_candidate" and sha:
            row["unique_auto_candidate"].add(sha)
        elif status == "pending_visual_review" and sha:
            row["unique_pending_visual_review"].add(sha)
        if status in ("match", "auto_candidate", "pending_visual_review"):
            macro_id = did if doc.get("doc_level") == "macro" else doc.get("parent_doc_id")
            if macro_id and macro_id in docs_by_id and docs_by_id[macro_id].get("doc_level") == "macro":
                row["pictured_macro_ids"].add(macro_id)

    result = []
    for key, _, _ in ISLAND_META:
        row = stats[key]
        result.append({
            "key": row["key"],
            "label": row["label"],
            "tier": row["tier"],
            "macros": row["macros"],
            "submodules": row["submodules"],
            "pictured_macros": len(row["pictured_macro_ids"]),
            "unique_match": len(row["unique_match"]),
            "unique_auto_candidate": len(row["unique_auto_candidate"]),
            "unique_pending_visual_review": len(row["unique_pending_visual_review"]),
        })
    return result


def _compute_packs_detail(assets, ordered_packs):
    counts = defaultdict(lambda: {
        "mounts": 0,
        "match": 0,
        "auto_candidate": 0,
        "pending_visual_review": 0,
        "rerouted": 0,
        "discarded": 0,
    })
    for a in assets:
        pack = a.get("origin_pack") or "base"
        c = counts[pack]
        c["mounts"] += 1
        status = a.get("verify_status")
        if status in c:
            c[status] += 1

    order = []
    seen = set()
    if "base" in counts:
        order.append("base")
        seen.add("base")
    for p in ordered_packs:
        if p in counts and p not in seen:
            order.append(p)
            seen.add(p)
    for p in sorted(counts):
        if p not in seen:
            order.append(p)
            seen.add(p)

    return [{"name": p, **counts[p]} for p in order]


def build(store, *, checks_dir=None, output=None):
    def load(path):
        return json.loads(path.read_text())

    lock = read_knowledge_lock(store)
    validate(store)
    checks = checks_dir or store.parent / "checks"
    vault = load(checks / "verified.json")
    report = load(store / "release_check.json")
    relations = load(store / "relations/summary.json")
    summary = load(store / "summary.json")
    if (vault["id"] != lock["asset_snapshot"] or not report["history_compared"] or
            any(s["snapshot_id"] != store.name for s in [report, summary, relations, load(checks / "offline.json")])):
        raise ValueError("本机验收记录与当前版本不符，请重跑离线装配、原图和图库核验")
    assets = read_jsonl(store / "assets.jsonl")
    docs_list = read_jsonl(store / "docs.jsonl")
    docs = {d["doc_id"]: d for d in docs_list}
    cases = []
    for did, title, description in [
        ("my_hero_academia__ochaco_uraraka", "丽日御茶子",
         "Ochako 与 Ochaco 两种拼写指向同一角色。模板 215 保留两条来源记录，查询时合并成一条关系。模板仍需修订。"),
        ("pokemon__pikachu", "皮卡丘",
         "主库保留物种档案，DLC 补全国图鉴第 25 号和多语名称。图鉴与历史挂载共用同一份内容，旧的归属冲突单独复核。"),
        ("marvel__蜘蛛侠", "蜘蛛侠（彼得·帕克）",
         "原先指向 Peter Parker 的清单沿重定向找到现档，旧 ID 仍可查。两张参考图各自保留来源、文件指纹和挂载记录。")]:
        linked = [a for a in assets if a.get("mounted_doc_id") == did and a["verify_status"] == "match"]
        images = [f"{store.name}/gallery/thumbs/{a['sha256'][:16]}.webp" for a in linked]
        if not linked or any(not (store.parent / img).is_file() for img in images):
            raise ValueError(f"示例图片缺失 {did}")
        cases.append(dict(id=did, title=title, desc=description, parent=docs[docs[did]["parent_doc_id"]]["name_zh"],
                          images=images, links=[dict(sha=a["sha256"], pack=a["origin_pack"]) for a in linked],
                          url=f"{store.name}/gallery/index.html#doc?id={quote(did)}"))
    pilot_path = checks / "pilot_3tpl_readiness" / "pilot_summary.json"
    pilot_data = load(pilot_path) if pilot_path.is_file() else None
    if pilot_data and pilot_data.get("snapshot_id") != store.name:
        raise ValueError(f"试点报告版本不符: {pilot_data.get('snapshot_id')} vs {store.name}")
    inv_path = store / "open_inventory_candidates.json"
    eval_lock_path = checks / "evaluation.lock.json"
    data = dict(
        vault=vault,
        report=report,
        relations=relations,
        summary=summary,
        cases=cases,
        ordered_packs=lock["ordered_packs"],
        evaluation=load(checks / "evaluation.json")["totals"],
        inventory=load(inv_path)["summary"] if inv_path.is_file() else {},
        eval_lock=load(eval_lock_path) if eval_lock_path.is_file() else None,
        islands=_compute_islands(docs_list, assets),
        packs_detail=_compute_packs_detail(assets, lock["ordered_packs"]),
    )
    template = (FLYWHEEL_ROOT / "docs/asset_refactor/overview_template.html").read_text()
    out = output or store.parent / "overview.html"
    out.write_text(template.replace("@@ID@@", store.name).replace("@@DATA@@",
                   json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")), encoding="utf-8")
    print(out)


def _inline_local_images(html, store_dir):
    snap_id = store_dir.name
    pattern = re.compile(re.escape(snap_id) + r"/gallery/thumbs/[A-Za-z0-9_.-]+\.(?:webp|png|jpe?g)")
    cache = {}

    def replace(match):
        rel = match.group(0)
        if rel not in cache:
            img_path = store_dir.parent / rel
            if img_path.is_file():
                mime = mimetypes.guess_type(img_path.name)[0] or "image/webp"
                b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
                cache[rel] = f"data:{mime};base64,{b64}"
            else:
                cache[rel] = rel
        return cache[rel]

    return pattern.sub(replace, html)


def export_standalone_overview(store_dir, checks_dir=None, output_path=None):
    store = Path(store_dir)
    base_out = store.parent / "overview.html"
    build(store, checks_dir=checks_dir, output=base_out)
    html = base_out.read_text(encoding="utf-8")
    html = html.replace(f"{store.name}/gallery/index.html", "gallery_standalone.html")
    html = html.replace("img-src 'self' file:;", "img-src 'self' file: data:;")
    html = _inline_local_images(html, store)
    out = Path(output_path) if output_path else store.parent / "overview_standalone.html"
    out.write_text(html, encoding="utf-8")
    print(out)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build offline overview HTML for IP Flywheel snapshot.")
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE_DIR)
    parser.add_argument("--checks", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--standalone", action="store_true", help="Also export overview_standalone.html with inlined images.")
    args = parser.parse_args()
    if args.standalone:
        export_standalone_overview(args.store, checks_dir=args.checks, output_path=args.output)
    else:
        build(args.store, checks_dir=args.checks, output=args.output)
