#!/usr/bin/env python3
"""Reusable full-store same-doc visual (trimmed dHash + RGB RMSE) and responsive URL-stem deduplicator."""
import argparse
import json
import math
import pathlib
import re
from collections import Counter, defaultdict
from urllib.parse import unquote, urlparse

from PIL import Image, ImageChops

BREAKPOINT_RE = re.compile(
    r"(?:[_-](?:xxlarge|xlarge|large|largetall|medium|mediumtall|small|smalltall|xsmall|"
    r"desktop|mobile|tablet|retina|hero|thumb|thumbnail|preview|crop|cropped|cropped\d*|"
    r"original|\d+x\d*|\d+w|2x|3x|1x))+$",
    re.IGNORECASE,
)

STATUS_RANK = {"match": 4, "rerouted": 3, "auto_candidate": 2, "pending_visual_review": 1}


def read_jsonl(p: pathlib.Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []


def write_jsonl(p: pathlib.Path, rows):
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + ("\n" if rows else ""), encoding="utf-8")


def load_rgb(p: pathlib.Path) -> Image.Image:
    with Image.open(p) as im:
        if im.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            rgba = im.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[-1])
            return bg
        return im.convert("RGB")


def trim_uniform_bg(im: Image.Image, tol: int = 14) -> Image.Image:
    w, h = im.size
    if w < 16 or h < 16:
        return im
    corners = [im.getpixel((0, 0)), im.getpixel((w - 1, 0)), im.getpixel((0, h - 1)), im.getpixel((w - 1, h - 1))]
    best_bg = None
    for c in corners:
        if sum(1 for o in corners if max(abs(c[k] - o[k]) for k in range(3)) <= tol) >= 3:
            best_bg = c
            break
    if best_bg is None:
        return im
    bg = Image.new("RGB", im.size, best_bg)
    mask = ImageChops.difference(im, bg).convert("L").point(lambda v: 255 if v > tol else 0)
    bbox = mask.getbbox()
    if not bbox or (bbox[2] - bbox[0]) < 8 or (bbox[3] - bbox[1]) < 8:
        return im
    return im.crop(bbox)


def dhash_im(im: Image.Image, size: int = 8) -> int:
    g = im.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS)
    px = list(g.get_flattened_data())
    bits = 0
    for r in range(size):
        row = px[r * (size + 1):(r + 1) * (size + 1)]
        for c in range(size):
            bits = (bits << 1) | (1 if row[c] > row[c + 1] else 0)
    return bits


def rgb_vec(im: Image.Image) -> bytes:
    return im.resize((24, 24), Image.Resampling.BILINEAR).tobytes()


def rgb_rmse(b1: bytes, b2: bytes) -> float:
    return math.sqrt(sum((x - y) * (x - y) for x, y in zip(b1, b2)) / len(b1))


def ham(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def responsive_stem(url: str) -> str:
    if not url or not url.startswith("http"):
        return ""
    u = urlparse(url)
    path = unquote(u.path)
    m = re.match(r"^(.*?)(\.[a-zA-Z0-9]{2,5})$", path)
    if not m:
        return ""
    stem = m.group(1)
    if any(x in stem.lower() for x in ("/api/", "image.php", "proxy")):
        return ""
    new_stem = BREAKPOINT_RE.sub("", stem)
    if "/thumb/" in new_stem:
        parts = new_stem.split("/")
        if len(parts) >= 2 and re.match(r"^\d+px-", parts[-1]):
            new_stem = "/".join(parts[:-1])
    new_stem = re.sub(r"[_\s]*\(cropped\d*\)$", "", new_stem, flags=re.IGNORECASE)
    return f"{u.netloc.lower()}{new_stem}"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--snapshot", required=True)
    p.add_argument("--vault-objects", required=True)
    p.add_argument("--dlc-pack", required=True)
    p.add_argument("--rgb-rmse", type=float, default=12.0)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()

    snap = pathlib.Path(args.snapshot)
    pack = pathlib.Path(args.dlc_pack)
    pack_id = pack.name
    docs = {d["doc_id"]: d for d in read_jsonl(snap / "docs.jsonl")}
    objects = {r["sha256"]: r for r in read_jsonl(pathlib.Path(args.vault_objects))}
    assets = read_jsonl(snap / "assets.jsonl")
    active = [a for a in assets if a.get("verify_status") != "discarded" and a.get("mounted_doc_id")]

    by_doc = defaultdict(list)
    for a in active:
        by_doc[a["mounted_doc_id"]].append(a)

    cache = {}

    def get_sig(sha: str):
        if sha in cache:
            return cache[sha]
        tp = snap / "gallery/thumbs" / f"{sha[:16]}.webp"
        if not tp.is_file():
            cache[sha] = None
            return None
        im = load_rgb(tp)
        tr = trim_uniform_bg(im)
        sig = (dhash_im(im), dhash_im(tr), rgb_vec(im), rgb_vec(tr), im.size, tr.size)
        cache[sha] = sig
        return sig

    def keeper_key(a: dict, sig):
        obj = objects.get(a["sha256"], {})
        ow = obj.get("width")
        oh = obj.get("height")
        ext = (a.get("ext") or "").lower()
        im_sz, tr_sz = sig[4], sig[5]
        if ow and oh:
            aspect = ow / max(1, oh)
            content_area = ow * oh * ((tr_sz[0] * tr_sz[1]) / max(1, im_sz[0] * im_sz[1]))
            clean_aspect = 1 if 0.45 <= aspect <= 2.4 else 0
        else:
            clean_aspect = 1
            content_area = 1_000_000 if ext == "svg" else (tr_sz[0] * tr_sz[1])
        pk = a.get("origin_pack") or "base"
        is_cat = 1 if pk == "pokemon_index_v1" else 0
        st_rank = STATUS_RANK.get(a.get("verify_status") or "", 0)
        is_svg_base = 1 if (pk == "base" and ext == "svg") else 0
        pk_prio = 1.0 if pk == "base" else (0.0 if pk == pack_id else 0.5)
        return (is_cat, st_rank, clean_aspect, is_svg_base, content_area, pk_prio)

    drop_self_shas = set()
    drop_hist_rows = []
    stats = Counter()
    apple_report = []

    for did, items in sorted(by_doc.items()):
        if len(items) < 2 or len(items) > 300:
            continue
        sigs = [(a, get_sig(a["sha256"]), responsive_stem(a.get("image_url") or "")) for a in items]
        n = len(sigs)
        parent = list(range(n))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(x, y):
            rx, ry = find(x), find(y)
            if rx != ry:
                parent[ry] = rx

        for i in range(n):
            ai, si, sti = sigs[i]
            if not si:
                continue
            ari = si[5][0] / max(1, si[5][1])
            for j in range(i + 1, n):
                aj, sj, stj = sigs[j]
                if not sj:
                    continue
                same_url = bool(sti and sti == stj)
                rd = ham(si[0], sj[0])
                td = ham(si[1], sj[1])
                rr = rgb_rmse(si[2], sj[2])
                tr = rgb_rmse(si[3], sj[3])
                arj = sj[5][0] / max(1, sj[5][1])
                ar = max(ari / max(0.01, arj), arj / max(0.01, ari))
                if same_url and (td <= 12 or rd <= 12 or tr <= 35.0):
                    union(i, j)
                    stats["pair_url_stem"] += 1
                elif (rd <= 2 and rr <= args.rgb_rmse) or (td <= 2 and tr <= args.rgb_rmse and ar <= 1.35):
                    union(i, j)
                    stats["pair_visual_rgb"] += 1

        groups = defaultdict(list)
        for i in range(n):
            groups[find(i)].append(sigs[i])

        for grp in groups.values():
            if len(grp) <= 1:
                continue
            grp.sort(key=lambda x: keeper_key(x[0], x[1]), reverse=True)
            winner = grp[0][0]
            if did == "apple":
                apple_report.append({
                    "keep": (winner.get("origin_pack"), winner.get("source_type"), winner.get("asset_id")),
                    "drop": [(x[0].get("origin_pack"), x[0].get("source_type"), x[0].get("asset_id")) for x in grp[1:]],
                })
            for a, _sig, _st in grp[1:]:
                pk = a.get("origin_pack") or "base"
                if pk == "pokemon_index_v1":
                    stats["skipped_pokemon_catalog"] += 1
                    continue
                if pk == pack_id:
                    drop_self_shas.add(a["sha256"])
                    stats["drop_self_pack"] += 1
                else:
                    raid = a.get("legacy_asset_id") or a["asset_id"]
                    drop_hist_rows.append({
                        "ip_doc_id": docs.get(did, {}).get("parent_doc_id") or did,
                        "from_doc_id": did,
                        "asset_id": raid,
                        "sha256": a["sha256"],
                        "source_type": a.get("source_type"),
                        "reason": f"visual_or_url_dedup:kept_{winner.get('asset_id')}",
                        "review_ref": "audit_visual_url_dedup_v2_0_5",
                    })
                    stats[f"drop_hist_{pk}"] += 1

    print(json.dumps({
        "dry_run": not args.apply,
        "stats": dict(stats),
        "drop_self_shas": len(drop_self_shas),
        "drop_hist_rows": len(drop_hist_rows),
        "apple_report": apple_report,
    }, ensure_ascii=False, indent=2))

    if not args.apply:
        return

    # 1. Remove self-pack duplicates directly from assets.jsonl
    cur_assets = read_jsonl(pack / "assets.jsonl")
    kept_assets = [r for r in cur_assets if r.get("sha256") not in drop_self_shas]
    removed_self = len(cur_assets) - len(kept_assets)

    # 2. Append historical duplicates to asset_exclusions.jsonl (idempotent, zero overlap with reroutes)
    cur_excls = read_jsonl(pack / "asset_exclusions.jsonl")
    cur_rr = read_jsonl(pack / "asset_reassignments.jsonl")
    rr_pairs = {(r["from_doc_id"], r["asset_id"]) for r in cur_rr}
    seen_excl = {(r["from_doc_id"], r["asset_id"], r.get("source_type")) for r in cur_excls}
    added_excls = 0
    for r in drop_hist_rows:
        if (r["from_doc_id"], r["asset_id"]) in rr_pairs:
            continue
        k = (r["from_doc_id"], r["asset_id"], r.get("source_type"))
        if k not in seen_excl:
            seen_excl.add(k)
            cur_excls.append(r)
            added_excls += 1

    # Safety check: zero docs drop to 0 active mounts
    excl_keys = {(r["from_doc_id"], r["asset_id"], r.get("source_type")) for r in cur_excls}
    excl_no_st = {(r["from_doc_id"], r["asset_id"]) for r in cur_excls if not r.get("source_type")}
    emptied = []
    for did, items in by_doc.items():
        rem = 0
        for a in items:
            raid = a.get("legacy_asset_id") or a["asset_id"]
            if a.get("origin_pack") == pack_id and a["sha256"] in drop_self_shas:
                continue
            if (did, raid, a.get("source_type")) in excl_keys or (did, raid) in excl_no_st or (did, raid) in rr_pairs:
                continue
            rem += 1
        if rem == 0:
            emptied.append(did)
    assert not emptied, f"Docs would drop to 0 active mounts: {emptied[:10]}"

    write_jsonl(pack / "assets.jsonl", kept_assets)
    write_jsonl(pack / "asset_exclusions.jsonl", cur_excls)

    cov = json.loads((pack / "coverage.json").read_text(encoding="utf-8"))
    cov.update({
        "total_assets_added": len(kept_assets),
        "total_exclusions": len(cur_excls),
        "visual_url_dedup_removed_self": removed_self,
        "visual_url_dedup_added_excl": added_excls,
    })
    (pack / "coverage.json").write_text(json.dumps(cov, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"APPLIED: removed_self={removed_self}, added_excls={added_excls}, final_v205_assets={len(kept_assets)}, final_excls={len(cur_excls)}")


if __name__ == "__main__":
    main()
