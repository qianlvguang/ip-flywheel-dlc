#!/usr/bin/env python3
"""Reusable exclusion-to-reroute triage tool: prepare 5x5 contact sheets and apply visual decisions."""
import argparse
import json
import math
import os
import pathlib
import re
from collections import Counter
from typing import Any

from PIL import Image, ImageDraw, ImageFont

VALID_CORE_CATEGORIES = {
    "media_anime_game",
    "brand_trademark",
    "celebrity_band_artist",
    "sports_university",
    "official_flag_emblem",
    "culture_art_motifs",
    "iconic_product_design",
}


def read_jsonl(path: pathlib.Path) -> list[dict[str, Any]]:
    if not path or not path.is_file():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(path: pathlib.Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows)
    path.write_text(text + ("\n" if text else ""), encoding="utf-8")


def write_json(path: pathlib.Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_alias_index(docs: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Build (lowercase_term, doc_id) pairs for conservative auto-hint matching."""
    pairs = []
    seen = set()
    for d in docs:
        if d.get("doc_level") != "macro" or d.get("pool_tier") != "core":
            continue
        did = d["doc_id"]
        terms = [d.get("name_en") or "", d.get("name_zh") or "", *(d.get("aliases") or [])]
        for t in terms:
            t_clean = str(t).strip().lower()
            if len(t_clean) < 4:
                continue
            key = (t_clean, did)
            if key not in seen:
                seen.add(key)
                pairs.append(key)
    pairs.sort(key=lambda x: -len(x[0]))
    return pairs


def find_hints(text: str, orig_ip: str, alias_index: list[tuple[str, str]], limit: int = 2) -> list[str]:
    low = text.lower()
    hits = []
    for term, did in alias_index:
        if did == orig_ip:
            continue
        if term in low and did not in hits:
            hits.append(did)
            if len(hits) >= limit:
                break
    return hits


def resolve_assert_uri(uri: str, vault: pathlib.Path) -> pathlib.Path | None:
    if not uri or not uri.startswith("assert://"):
        return None
    p = vault / uri[len("assert://"):]
    return p if p.is_file() else None


def render_contact_sheets(candidates: list[dict[str, Any]], out_dir: pathlib.Path, cols: int = 5, rows: int = 5) -> int:
    sheets_dir = out_dir / "sheets"
    sheets_dir.mkdir(parents=True, exist_ok=True)
    for old in sheets_dir.glob("triage_sheet_*.jpg"):
        old.unlink()
    cell_w, cell_h = 320, 260
    hdr_h = 36
    per_sheet = cols * rows
    font = ImageFont.load_default()
    num_sheets = math.ceil(len(candidates) / per_sheet) if candidates else 0
    for s_idx in range(num_sheets):
        batch = candidates[s_idx * per_sheet:(s_idx + 1) * per_sheet]
        canvas = Image.new("RGB", (cols * cell_w, rows * cell_h), (245, 245, 242))
        draw = ImageDraw.Draw(canvas)
        for i, item in enumerate(batch):
            r, c = divmod(i, cols)
            x0, y0 = c * cell_w, r * cell_h
            draw.rectangle([x0, y0, x0 + cell_w - 2, y0 + hdr_h], fill=(32, 36, 40))
            hints = ",".join(item.get("auto_match_hints") or []) or "-"
            title = (item.get("title") or "")[:26]
            line1 = f"[#{item['idx']}] {item['orig_ip']} -> {hints}"
            line2 = f"{title}"
            draw.text((x0 + 6, y0 + 3), line1[:46], fill=(255, 232, 160), font=font)
            draw.text((x0 + 6, y0 + 19), line2[:46], fill=(230, 235, 240), font=font)
            fp = pathlib.Path(item["file_path"])
            try:
                with Image.open(fp) as im:
                    im = im.convert("RGB")
                    im.thumbnail((cell_w - 8, cell_h - hdr_h - 8))
                    px = x0 + (cell_w - im.width) // 2
                    py = y0 + hdr_h + (cell_h - hdr_h - im.height) // 2
                    canvas.paste(im, (px, py))
            except Exception as exc:
                draw.text((x0 + 10, y0 + hdr_h + 20), f"ERR: {exc}"[:36], fill=(200, 40, 40), font=font)
        canvas.save(sheets_dir / f"triage_sheet_{s_idx:02d}.jpg", quality=86)
    return num_sheets


def cmd_prepare(args: argparse.Namespace) -> None:
    snap = pathlib.Path(args.snapshot)
    vault = pathlib.Path(args.vault)
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    docs = read_jsonl(snap / "docs.jsonl")
    alias_index = build_alias_index(docs)

    skip_re = re.compile(args.skip_patterns, re.IGNORECASE) if args.skip_patterns else None
    candidates: list[dict[str, Any]] = []
    skipped = Counter()

    if args.exclusions:
        excls = read_jsonl(pathlib.Path(args.exclusions))
        excl_ids = {r["asset_id"] for r in excls}
        assets_by_id = {}
        for a in read_jsonl(snap / "assets.jsonl"):
            if a.get("asset_id") in excl_ids:
                assets_by_id[a["asset_id"]] = a
        for r in excls:
            aid = r["asset_id"]
            a = assets_by_id.get(aid)
            if not a:
                skipped["missing_asset"] += 1
                continue
            title = a.get("name_hint") or a.get("label") or ""
            url = a.get("source_url") or ""
            img_url = a.get("image_url") or url
            blob = f"{title} {url}"
            if skip_re and skip_re.search(blob):
                skipped["pattern_filtered"] += 1
                continue
            fp = resolve_assert_uri(a.get("rel_path") or "", vault)
            if not fp or fp.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
                skipped["non_image_or_missing"] += 1
                continue
            orig_ip = r.get("ip_doc_id") or r.get("from_doc_id") or ""
            candidates.append({
                "kind": "existing_exclusion",
                "orig_ip": orig_ip,
                "from_doc_id": r.get("from_doc_id") or orig_ip,
                "asset_id": aid,
                "sha256": a.get("sha256") or r.get("sha256") or "",
                "title": title,
                "source_url": url,
                "image_url": img_url,
                "source_name": a.get("credit") or a.get("source_type") or "assert_vault",
                "file_path": str(fp),
                "auto_match_hints": find_hints(blob, orig_ip, alias_index),
            })

    if args.dropped_dirs:
        for raw in args.dropped_dirs.split(","):
            wp = pathlib.Path(raw.strip())
            if not wp.is_dir():
                continue
            appr_shas = {r.get("sha256") for r in read_jsonl(wp / "approved.jsonl") if r.get("sha256")}
            for cp in sorted(wp.glob("candidates*.jsonl")):
                for r in read_jsonl(cp):
                    sha = r.get("sha256") or ""
                    if not sha or sha in appr_shas:
                        continue
                    sf = pathlib.Path(r.get("stage_file") or "")
                    if not sf.is_file() or sf.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
                        skipped["dropped_missing_file"] += 1
                        continue
                    title = str(r.get("title") or r.get("label") or r.get("product_title") or "")
                    url = str(r.get("source_url") or r.get("product_url") or "")
                    vendor = str(r.get("vendor") or r.get("source") or r.get("source_name") or wp.name)
                    blob = f"{title} {url} {vendor}"
                    if skip_re and skip_re.search(blob):
                        skipped["dropped_pattern_filtered"] += 1
                        continue
                    orig_ip = str(r.get("ip_doc_id") or r.get("ip") or "")
                    candidates.append({
                        "kind": "wave_dropped_candidate",
                        "orig_ip": orig_ip,
                        "from_doc_id": orig_ip,
                        "asset_id": "",
                        "sha256": sha,
                        "title": title,
                        "source_url": url,
                        "image_url": str(r.get("image_url") or url),
                        "source_name": vendor,
                        "width": int(r.get("width") or 0),
                        "height": int(r.get("height") or 0),
                        "file_path": str(sf),
                        "auto_match_hints": find_hints(blob, orig_ip, alias_index),
                    })

    # Deduplicate dropped candidates by sha256 while keeping all existing_exclusion rows
    seen_drop = set()
    final_cands = []
    for c in candidates:
        if c["kind"] == "wave_dropped_candidate":
            if c["sha256"] in seen_drop:
                skipped["dropped_dup_sha"] += 1
                continue
            seen_drop.add(c["sha256"])
        final_cands.append(c)

    # Sort so items with auto_match_hints come first
    final_cands.sort(key=lambda c: (0 if c["auto_match_hints"] else 1, c["kind"], c["orig_ip"], c["title"]))
    for i, c in enumerate(final_cands):
        c["idx"] = i

    write_jsonl(out_dir / "triage_candidates.jsonl", final_cands)
    n_sheets = render_contact_sheets(final_cands, out_dir)
    print(json.dumps({
        "candidates": len(final_cands),
        "existing_exclusions": sum(1 for c in final_cands if c["kind"] == "existing_exclusion"),
        "wave_dropped_candidates": sum(1 for c in final_cands if c["kind"] == "wave_dropped_candidate"),
        "sheets": n_sheets,
        "skipped": dict(skipped),
        "out_dir": str(out_dir),
    }, ensure_ascii=False))


def cmd_apply(args: argparse.Namespace) -> None:
    cands = {r["idx"]: r for r in read_jsonl(pathlib.Path(args.candidates))}
    decisions = read_jsonl(pathlib.Path(args.decisions))
    base_excls = read_jsonl(pathlib.Path(args.base_exclusions)) if args.base_exclusions else []
    docs = {d["doc_id"]: d for d in read_jsonl(pathlib.Path(args.snapshot) / "docs.jsonl")} if args.snapshot else {}
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    macros_by_id: dict[str, dict[str, Any]] = {}
    reassignments: list[dict[str, Any]] = []
    rescued_asset_ids: set[str] = set()
    salvaged_new_assets: list[dict[str, Any]] = []
    touched_existing_ips: set[str] = set()

    for dec in decisions:
        action = dec.get("action")
        if action == "discard_noise":
            continue
        idx = dec["idx"]
        cand = cands.get(idx)
        if not cand:
            raise ValueError(f"Decision idx not found in candidates: {idx}")
        reason = str(dec.get("reason") or "").strip()
        review_ref = str(dec.get("review_ref") or "").strip()
        if not reason or not review_ref:
            raise ValueError(f"Decision missing reason or review_ref: idx={idx}")

        if action == "spawn_new_class":
            nm = dec["new_macro"]
            did = nm["doc_id"]
            cat = nm.get("category_type") or "brand_trademark"
            if cat not in VALID_CORE_CATEGORIES:
                raise ValueError(f"Invalid new macro category_type: {did} / {cat}")
            if not str(nm.get("source_url") or "").startswith("https://"):
                raise ValueError(f"New macro missing https source_url: {did}")
            if did not in macros_by_id and did not in docs:
                macros_by_id[did] = {
                    "doc_id": did,
                    "category_type": cat,
                    "name_zh": nm["name_zh"],
                    "name_en": nm["name_en"],
                    "aliases": nm.get("aliases") or [],
                    "summary_text": nm.get("summary_text") or "",
                    "source_url": nm["source_url"],
                }
            target_doc = did
            created_new = True
        elif action == "reroute_existing":
            target_doc = dec["to_doc_id"]
            created_new = False
            touched_existing_ips.add(target_doc)
        else:
            raise ValueError(f"Unknown triage action: {action} (idx={idx})")

        if cand["kind"] == "existing_exclusion":
            aid = cand["asset_id"]
            if aid in rescued_asset_ids:
                continue
            rescued_asset_ids.add(aid)
            reassignments.append({
                "ip_doc_id": cand["orig_ip"],
                "to_ip_doc_id": target_doc,
                "from_doc_id": cand["from_doc_id"],
                "to_doc_id": target_doc,
                "asset_id": aid,
                "cross_ip": True,
                "created_new_doc": created_new,
                "reason": reason,
                "review_ref": review_ref,
            })
        else:
            salvaged_new_assets.append({
                "ip_doc_id": target_doc,
                "doc_id": target_doc,
                "sha256": cand["sha256"],
                "stage_file": cand["file_path"],
                "label": cand["title"] or f"{target_doc} reference",
                "source_url": cand["source_url"],
                "image_url": cand["image_url"],
                "source_name": cand["source_name"],
                "width": cand.get("width", 0),
                "height": cand.get("height", 0),
                "orig_ip": cand["orig_ip"],
                "triage_action": action,
                "review_ref": review_ref,
                "reason": reason,
            })

    pruned_excls = [r for r in base_excls if r.get("asset_id") not in rescued_asset_ids]

    # Build expansion seeds: all new macros + touched existing thin classes (<30 active mounts)
    seeds = []
    for did, m in sorted(macros_by_id.items()):
        seeds.append({
            "doc_id": did,
            "is_new_class": True,
            "category_type": m["category_type"],
            "name_zh": m["name_zh"],
            "name_en": m["name_en"],
            "current_assets": 0,
            "target_new_images": 20,
        })
    for did in sorted(touched_existing_ips):
        d = docs.get(did, {})
        cur_n = len(d.get("mounted_asset_ids") or [])
        if cur_n < 30:
            seeds.append({
                "doc_id": did,
                "is_new_class": False,
                "category_type": d.get("category_type") or "",
                "name_zh": d.get("name_zh") or did,
                "name_en": d.get("name_en") or did,
                "current_assets": cur_n,
                "target_new_images": 20,
            })

    write_jsonl(out_dir / "macros.jsonl", list(macros_by_id.values()))
    write_jsonl(out_dir / "asset_reassignments.jsonl", reassignments)
    write_jsonl(out_dir / "pruned_asset_exclusions.jsonl", pruned_excls)
    write_jsonl(out_dir / "salvaged_new_assets.jsonl", salvaged_new_assets)
    write_json(out_dir / "expansion_seeds.json", {"pack_id": args.pack_id, "seeds": seeds})

    print(json.dumps({
        "new_macros": len(macros_by_id),
        "reassignments": len(reassignments),
        "pruned_exclusions": len(pruned_excls),
        "salvaged_new_assets": len(salvaged_new_assets),
        "expansion_seeds": len(seeds),
    }, ensure_ascii=False))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    pp = sub.add_parser("prepare")
    pp.add_argument("--snapshot", required=True)
    pp.add_argument("--vault", default=os.environ.get("ASSERT_VAULT", str(pathlib.Path(__file__).resolve().parent.parent / "Assert" / "vault")))
    pp.add_argument("--exclusions", default="")
    pp.add_argument("--dropped-dirs", default="")
    pp.add_argument("--skip-patterns", default="")
    pp.add_argument("--out-dir", required=True)
    pp.set_defaults(func=cmd_prepare)

    pa = sub.add_parser("apply")
    pa.add_argument("--candidates", required=True)
    pa.add_argument("--decisions", required=True)
    pa.add_argument("--base-exclusions", default="")
    pa.add_argument("--snapshot", default="")
    pa.add_argument("--pack-id", default="name_audit_and_expand_v2_0_5")
    pa.add_argument("--out-dir", required=True)
    pa.set_defaults(func=cmd_apply)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
