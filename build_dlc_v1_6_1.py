#!/usr/bin/env python3
"""Build DLC 1.6.1 (`packs/media_expand_v1_6_1`):

Targeted expansion for the 8 user-requested thin templates:
  minions, monchhichi, stealabrainrot, thebadguys,
  monsterhigh, pinkpanther, spirit, scoobydoo

Uses reliable non-Fandom official/open sources:
  - TVmaze (/shows/{id}/images, /cast, and evenly-spaced /episodes stills)
  - Apple iTunes Search API (movie, tvSeason, ebook, software)
  - Steam Store API (verified exact AppIDs + storesearch for Brainrot)
  - Official HTML product galleries (monchhichi.co.jp/goods/)
  - Wikimedia Commons (categories & file search)
  - Openverse & Roblox public game thumbnails

Usage:
    python3 build_dlc_v1_6_1.py --audit-targets
    python3 build_dlc_v1_6_1.py --fetch [--only id1,id2]
    python3 build_dlc_v1_6_1.py --apply [--discard 3,17]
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
PACK_DIR = DLC_ROOT / "packs" / "media_expand_v1_6_1"
IMAGES_DIR = PACK_DIR / "images"
STAGING_PATH = DLC_ROOT / ".staging_media_v1_6_1.json"
IP_FLYWHEEL_ROOT = DLC_ROOT.parent / "ip_flywheel"
STORE_DIR = IP_FLYWHEEL_ROOT / "store"
SHEETS_DIR = STORE_DIR / "contact_sheets"

USER_AGENT = "IPFlywheelDLC/1.6.1 (+https://github.com/qianlvguang/ip-flywheel-dlc)"

TARGETS: list[dict[str, Any]] = [
    {
        "doc_id": "minions", "name_zh": "小黄人 / 神偷奶爸", "name_en": "Minions",
        "itunes_media": [
            ("Minions", ("movie", "tvSeason", "software", "ebook"), 18),
            ("Despicable Me", ("movie", "tvSeason", "software", "ebook"), 18),
            ("Minion Rush", ("software",), 6),
        ],
        "tvmaze_queries": [("Minions", 1, 10), ("Despicable Me", 1, 10)],
        "commons_categories": ["Minions (Despicable Me)", "Despicable Me"],
        "openverse": [("Minions Despicable Me", ["minion"], 10)],
    },
    {
        "doc_id": "monchhichi", "name_zh": "蒙奇奇", "name_en": "Monchhichi",
        "tvmaze_queries": [("Monchhichi Tribe", 1, 25), ("Monchhichi", 1, 15)],
        "html_pages": [
            ("https://www.monchhichi.co.jp/goods/", "Monchhichi Goods"),
            ("https://www.monchhichi.co.jp/goods/?p=2", "Monchhichi Goods P2"),
            ("https://www.monchhichi.co.jp/goods/?p=3", "Monchhichi Goods P3"),
            ("https://www.monchhichi.co.jp/news/", "Monchhichi News"),
        ],
        "itunes_media": [("Monchhichi", ("tvSeason", "ebook", "software"), 12)],
        "commons_search": [("Monchhichi", 10)],
    },
    {
        "doc_id": "stealabrainrot", "name_zh": "Steal a Brainrot", "name_en": "Steal a Brainrot",
        "steam_search": [("brainrot", ["brainrot"], 28)],
        "itunes_media": [
            ("Steal a Brainrot", ("software", "ebook"), 15),
            ("Italian Brainrot", ("software", "ebook"), 15),
        ],
        "commons_search": [("Italian brainrot", 8), ("Tralalero Tralala", 6), ("Bombardiro Crocodilo", 6)],
        "openverse": [
            ("Italian brainrot", ["brainrot"], 10),
            ("Tralalero Tralala", ["tralalero", "brainrot"], 8),
        ],
        "roblox_keywords": [("Steal a Brainrot", 16)],
    },
    {
        "doc_id": "thebadguys", "name_zh": "坏蛋联盟", "name_en": "The Bad Guys",
        "tvmaze_queries": [
            ("The Bad Guys: The Series", 1, 25),
            ("The Bad Guys: Breaking In", 1, 25),
            ("The Bad Guys", 1, 15),
        ],
        "itunes_media": [("The Bad Guys", ("movie", "tvSeason", "ebook", "software"), 28)],
        "commons_search": [("The Bad Guys DreamWorks", 8)],
        "openverse": [("The Bad Guys DreamWorks", ["bad guys"], 10)],
    },
    {
        "doc_id": "monsterhigh", "name_zh": "精灵高中", "name_en": "Monster High",
        "tvmaze_queries": [("Monster High", 2, 30)],
        "steam_appids": [2322340],
        "itunes_media": [("Monster High", ("movie", "tvSeason", "ebook", "software"), 28)],
    },
    {
        "doc_id": "pinkpanther", "name_zh": "粉红豹", "name_en": "Pink Panther",
        "tvmaze_queries": [
            ("The Pink Panther Show", 1, 20),
            ("Pink Panther and Pals", 1, 20),
            ("Pink Panther and Sons", 1, 20),
            ("The Pink Panther", 1, 15),
        ],
        "itunes_media": [("Pink Panther", ("movie", "tvSeason", "ebook", "software"), 24)],
    },
    {
        "doc_id": "spirit", "name_zh": "小马王", "name_en": "Spirit: Stallion of the Cimarron",
        "tvmaze_queries": [
            ("Spirit Riding Free", 1, 22),
            ("Spirit Riding Free: Riding Academy", 1, 18),
            ("Spirit Riding Free: Pony Tales", 1, 15),
        ],
        "steam_appids": [1270720],
        "itunes_media": [
            ("Spirit Riding Free", ("tvSeason", "ebook"), 12),
            ("Spirit Untamed", ("movie", "ebook"), 10),
            ("Spirit Stallion of the Cimarron", ("movie", "ebook"), 10),
        ],
    },
    {
        "doc_id": "scoobydoo", "name_zh": "史酷比", "name_en": "Scooby-Doo",
        "tvmaze_queries": [
            ("Scooby-Doo, Where Are You!", 1, 15),
            ("Scooby-Doo! Mystery Incorporated", 1, 15),
            ("What's New, Scooby-Doo?", 1, 15),
            ("Be Cool, Scooby-Doo!", 1, 15),
            ("Scooby-Doo and Guess Who?", 1, 15),
        ],
        "steam_appids": [294280],
        "itunes_media": [("Scooby-Doo", ("movie", "tvSeason", "ebook"), 24)],
    },
]


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return s[:40] or "char"


def _norm_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def _load_all_docs() -> dict[str, dict[str, Any]]:
    docs: dict[str, dict[str, Any]] = {}
    for p in (
        STORE_DIR / "docs.jsonl",
        DLC_ROOT / "packs" / "server_docs_v1" / "dlc_docs.jsonl",
        DLC_ROOT / "packs" / "media_expand_v1_5" / "macros.jsonl",
    ):
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                docs[r["doc_id"]] = r
    return docs


def _load_existing_submodules() -> tuple[set[str], dict[str, dict[str, str]]]:
    subs: set[str] = set()
    by_parent: dict[str, dict[str, str]] = {}

    def _add(parent: str, did: str, *names: str) -> None:
        subs.add(did)
        if not parent:
            return
        pmap = by_parent.setdefault(parent, {})
        for nm in names:
            k = _norm_key(nm)
            if k:
                pmap.setdefault(k, did)

    docs_p = STORE_DIR / "docs.jsonl"
    if docs_p.is_file():
        for line in docs_p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("doc_level") == "submodule":
                    _add(
                        r.get("ip_doc_id") or "",
                        r["doc_id"],
                        r.get("name_en") or "",
                        r.get("name_zh") or "",
                        *(r.get("aliases") or []),
                    )
    for pack_dir in sorted((DLC_ROOT / "packs").iterdir()):
        if not pack_dir.is_dir() or pack_dir.name == "media_expand_v1_6_1":
            continue
        cp = pack_dir / "characters.jsonl"
        if not cp.is_file():
            continue
        for line in cp.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                _add(
                    r.get("ip_doc_id") or "",
                    r["doc_id"],
                    r.get("name_en") or "",
                    r.get("name_zh") or "",
                    *(r.get("aliases") or []),
                )
    return subs, by_parent


def _load_existing_shas() -> set[str]:
    shas: set[str] = set()
    for pack_dir in sorted((DLC_ROOT / "packs").iterdir()):
        if not pack_dir.is_dir() or pack_dir.name == "media_expand_v1_6_1":
            continue
        ap = pack_dir / "assets.jsonl"
        if ap.is_file():
            for line in ap.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    s = json.loads(line).get("sha256")
                    if s:
                        shas.add(s)
    l1_ap = STORE_DIR / "assets.jsonl"
    if l1_ap.is_file():
        for line in l1_ap.read_text(encoding="utf-8").splitlines():
            if line.strip():
                s = json.loads(line).get("sha256")
                if s:
                    shas.add(s)
    return shas


def audit_targets() -> dict[str, Any]:
    docs = _load_all_docs()
    missing: list[str] = []
    bad_cat: list[tuple[str, str]] = []
    for t in TARGETS:
        pid = t["doc_id"]
        d = docs.get(pid)
        if not d:
            missing.append(pid)
        else:
            cat = d.get("category_type") or ""
            if cat != "media_anime_game":
                bad_cat.append((pid, cat))
    return {"targets_count": len(TARGETS), "missing": missing, "bad_cat": bad_cat}


def _http_get_bytes(url: str, timeout: int = 20, data: bytes | None = None, headers: dict[str, str] | None = None) -> bytes:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _http_get_json(url: str, timeout: int = 20, data: bytes | None = None, headers: dict[str, str] | None = None) -> Any:
    return json.loads(_http_get_bytes(url, timeout=timeout, data=data, headers=headers).decode("utf-8", errors="replace"))


def _download_to_pack(image_url: str, ip_doc_id: str, min_dim: int = 180) -> tuple[str, str, int, int] | None:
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


def _bind_char_id(ip_doc_id: str, cname: str, by_parent: dict[str, dict[str, str]]) -> tuple[str, bool]:
    pmap = by_parent.get(ip_doc_id) or {}
    k = _norm_key(cname)
    if k and k in pmap:
        return pmap[k], True
    return f"{ip_doc_id}__{_slugify(cname)}", False


# ---------------------------------------------------------------------------
# Fetchers
# ---------------------------------------------------------------------------
def _fetch_tvmaze_episodes(
    ip_doc_id: str,
    title_zh: str,
    title_en: str,
    query: str,
    max_shows: int,
    per_show_episodes: int,
    by_parent: dict[str, dict[str, str]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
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
            for row in cast[:12]:
                ch = row.get("character") or {}
                cname = (ch.get("name") or "").strip()
                cimg = ((ch.get("image") or {}).get("medium")) or ((ch.get("image") or {}).get("original")) or ""
                if not cname or not cimg.startswith("https://") or cname in seen_c:
                    continue
                seen_c.add(cname)
                sub_id, is_existing = _bind_char_id(ip_doc_id, cname, by_parent)
                if not is_existing:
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


def _fetch_itunes_media(ip_doc_id: str, title_zh: str, term: str, entities: tuple[str, ...], limit: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen_u: set[str] = set()
    req_tok = [t for t in re.findall(r"[a-z0-9]+", term.lower()) if len(t) >= 3]
    for ent in entities:
        try:
            data = _http_get_json(
                f"https://itunes.apple.com/search?term={urllib.parse.quote_plus(term)}&entity={ent}&limit=15",
                timeout=16,
            )
        except Exception:
            continue
        for r in data.get("results") or []:
            tname = (r.get("trackName") or r.get("collectionName") or "").lower()
            if req_tok and not all(t in tname for t in req_tok[:2]):
                continue
            urls: list[str] = []
            art = r.get("artworkUrl512") or r.get("artworkUrl100") or ""
            if art:
                art = re.sub(r"/\d+x\d+bb\.", "/600x600bb.", art)
                urls.append(art)
            if ent == "software":
                urls.extend(list(r.get("screenshotUrls") or [])[:4])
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


def _fetch_steam(ip_doc_id: str, title_zh: str, appids: list[int], limit: int = 18) -> list[dict[str, Any]]:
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
        for sc in (info.get("screenshots") or [])[:15]:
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


def _fetch_steam_search(ip_doc_id: str, title_zh: str, query: str, req_tokens: list[str], limit: int = 24) -> list[dict[str, Any]]:
    try:
        res = _http_get_json(
            f"https://store.steampowered.com/api/storesearch/?term={urllib.parse.quote_plus(query)}&l=english&cc=US",
            timeout=16,
        )
    except Exception:
        return []
    appids: list[int] = []
    for item in res.get("items") or []:
        nm = (item.get("name") or "").lower()
        if req_tokens and not any(t in nm for t in req_tokens):
            continue
        if item.get("id"):
            appids.append(int(item["id"]))
        if len(appids) >= 5:
            break
    return _fetch_steam(ip_doc_id, title_zh, appids, limit=limit) if appids else []


def _fetch_html_images(ip_doc_id: str, title_zh: str, page_url: str, source_name: str, limit: int = 15) -> list[dict[str, Any]]:
    try:
        html = _http_get_bytes(page_url, timeout=18).decode("utf-8", errors="replace")
    except Exception:
        return []
    raw_urls = re.findall(r'(?:src|data-src|content)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)(?:\?[^"\']*)?)["\']', html, re.I)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for u in raw_urls:
        full = urllib.parse.urljoin(page_url, u)
        if not full.startswith("https://") or full in seen:
            continue
        low = full.lower()
        if any(bad in low for bad in ("favicon", "sprite", "logo_w", "icon-", "banner_sp", "1x1", "pixel", "btn_", "arrow")):
            continue
        seen.add(full)
        out.append({
            "doc_id": ip_doc_id, "kind": "official_site", "kind_label": "官方网站视觉",
            "label": f"{title_zh} · {source_name}", "image_url": full,
            "source_url": page_url, "source_name": source_name,
        })
        if len(out) >= limit:
            break
    return out


def _fetch_commons_category(ip_doc_id: str, title_zh: str, category: str, limit: int = 8) -> list[dict[str, Any]]:
    qs = urllib.parse.urlencode({
        "action": "query", "generator": "categorymembers", "gcmtitle": f"Category:{category}",
        "gcmtype": "file", "gcmlimit": str(min(limit * 2, 24)), "prop": "imageinfo",
        "iiprop": "url|size|mime", "iiurlwidth": "960", "format": "json",
    })
    try:
        data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{qs}", timeout=18)
    except Exception:
        return []
    pages = ((data.get("query") or {}).get("pages")) or {}
    out: list[dict[str, Any]] = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        if (ii.get("mime") or "") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        u = ii.get("thumburl") or ii.get("url") or ""
        if not u.startswith("https://"):
            continue
        title = (p.get("title") or "").replace("File:", "").rsplit(".", 1)[0]
        out.append({
            "doc_id": ip_doc_id, "kind": "commons_reference", "kind_label": "Commons 参考",
            "label": f"{title_zh} · {title[:44]}", "image_url": u,
            "source_url": ii.get("descriptionurl") or "https://commons.wikimedia.org/",
            "source_name": "Wikimedia Commons",
        })
        if len(out) >= limit:
            break
    return out


def _fetch_commons_search(ip_doc_id: str, title_zh: str, query: str, limit: int = 10) -> list[dict[str, Any]]:
    qs = urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": query, "gsrnamespace": "6",
        "gsrlimit": str(min(limit * 2, 20)), "prop": "imageinfo",
        "iiprop": "url|size|mime", "iiurlwidth": "960", "format": "json",
    })
    try:
        data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{qs}", timeout=18)
    except Exception:
        return []
    pages = ((data.get("query") or {}).get("pages")) or {}
    out: list[dict[str, Any]] = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        if (ii.get("mime") or "") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        u = ii.get("thumburl") or ii.get("url") or ""
        if not u.startswith("https://"):
            continue
        title = (p.get("title") or "").replace("File:", "").rsplit(".", 1)[0]
        out.append({
            "doc_id": ip_doc_id, "kind": "commons_reference", "kind_label": "Commons 参考",
            "label": f"{title_zh} · {title[:44]}", "image_url": u,
            "source_url": ii.get("descriptionurl") or "https://commons.wikimedia.org/",
            "source_name": "Wikimedia Commons",
        })
        if len(out) >= limit:
            break
    return out


def _fetch_openverse(ip_doc_id: str, title_zh: str, query: str, req_tokens: list[str], limit: int = 10) -> list[dict[str, Any]]:
    try:
        data = _http_get_json(f"https://api.openverse.org/v1/images/?q={urllib.parse.quote_plus(query)}&page_size=20", timeout=18)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for rec in data.get("results") or []:
        u = rec.get("url") or ""
        t = (rec.get("title") or "").strip()
        if not u.startswith("https://") or ".svg" in u.lower():
            continue
        if req_tokens and not any(tok in t.lower() for tok in req_tokens):
            continue
        out.append({
            "doc_id": ip_doc_id, "kind": "visual_reference", "kind_label": "开放图库参考",
            "label": f"{title_zh} · {t[:44] or query}", "image_url": u,
            "source_url": rec.get("foreign_landing_url") or u, "source_name": "Openverse",
        })
        if len(out) >= limit:
            break
    return out


def _fetch_roblox_games(ip_doc_id: str, title_zh: str, keyword: str, limit: int = 16) -> list[dict[str, Any]]:
    try:
        data = _http_get_json(
            f"https://games.roblox.com/v1/games/list?model.keyword={urllib.parse.quote_plus(keyword)}&model.maxRows=15",
            timeout=15,
        )
    except Exception:
        return []
    games = data.get("games") or []
    uids = [str(g["universeId"]) for g in games if g.get("universeId") and "brainrot" in (g.get("name") or "").lower()]
    if not uids:
        return []
    try:
        thumbs = _http_get_json(
            f"https://thumbnails.roblox.com/v1/games/multiget/thumbnails?universeIds={','.join(uids[:12])}&countPerUniverse=3&defaults=true&size=768x432&format=Png&isCircular=false",
            timeout=15,
        )
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for entry in thumbs.get("data") or []:
        for th in entry.get("thumbnails") or []:
            u = th.get("imageUrl") or ""
            if u.startswith("https://"):
                out.append({
                    "doc_id": ip_doc_id, "kind": "gameplay_thumbnail", "kind_label": "Roblox 官方缩略图",
                    "label": f"{title_zh} · Roblox", "image_url": u,
                    "source_url": "https://www.roblox.com/games/", "source_name": "Roblox",
                })
                if len(out) >= limit:
                    return out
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


def _render_contact_sheets(items: list[dict[str, Any]], cols: int = 6, rows: int = 8, prefix: str = "dlc_v161_media_") -> list[str]:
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


def _gather_target(spec: dict[str, Any], by_parent: dict[str, dict[str, str]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pid = spec["doc_id"]
    zh = spec["name_zh"]
    en = spec["name_en"]
    cands: list[dict[str, Any]] = []
    chars: list[dict[str, Any]] = []

    for tq, max_s, per_ep in spec.get("tvmaze_queries", []):
        tc, tch = _fetch_tvmaze_episodes(pid, zh, en, tq, max_s, per_ep, by_parent)
        cands.extend(tc)
        chars.extend(tch)
    for term, ents, lim in spec.get("itunes_media", []):
        cands.extend(_fetch_itunes_media(pid, zh, term, ents, lim))
    if "steam_appids" in spec:
        cands.extend(_fetch_steam(pid, zh, spec["steam_appids"], limit=20))
    for sq, stoks, slim in spec.get("steam_search", []):
        cands.extend(_fetch_steam_search(pid, zh, sq, stoks, limit=slim))
    for purl, sname in spec.get("html_pages", []):
        cands.extend(_fetch_html_images(pid, zh, purl, sname, limit=15))
    for cat in spec.get("commons_categories", []):
        cands.extend(_fetch_commons_category(pid, zh, cat, limit=10))
    for cq, clim in spec.get("commons_search", []):
        cands.extend(_fetch_commons_search(pid, zh, cq, limit=clim))
    for oq, otoks, olim in spec.get("openverse", []):
        cands.extend(_fetch_openverse(pid, zh, oq, otoks, limit=olim))
    for rk, rlim in spec.get("roblox_keywords", []):
        cands.extend(_fetch_roblox_games(pid, zh, rk, limit=rlim))
    return cands, chars


def fetch_all(only: set[str] | None = None) -> dict[str, Any]:
    docs_all = _load_all_docs()
    existing_subs, by_parent = _load_existing_submodules()
    seen_sha = _load_existing_shas()

    assets_out: list[dict[str, Any]] = []
    chars_by_id: dict[str, dict[str, Any]] = {}
    ip_counts: dict[str, int] = {}

    if STAGING_PATH.is_file() and only:
        prev = json.loads(STAGING_PATH.read_text(encoding="utf-8"))
        for r in prev.get("assets", []):
            if (PACK_DIR / r["pack_rel_path"]).is_file():
                assets_out.append(r)
                seen_sha.add(r["sha256"])
                ip_counts[r["ip_doc_id"]] = ip_counts.get(r["ip_doc_id"], 0) + 1
        for c in prev.get("characters", []):
            chars_by_id[c["doc_id"]] = c

    for spec in TARGETS:
        pid = spec["doc_id"]
        if only and pid not in only:
            continue
        cands, chars = _gather_target(spec, by_parent)
        for ch in chars:
            if ch["doc_id"] not in existing_subs and ch["doc_id"] not in docs_all and ch["doc_id"] not in chars_by_id:
                chars_by_id[ch["doc_id"]] = ch
        for cand in cands:
            dl = _download_to_pack(cand["image_url"], pid)
            if not dl:
                continue
            digest, rel_path, w, h = dl
            if digest in seen_sha:
                if not any(a["pack_rel_path"] == rel_path for a in assets_out):
                    f = PACK_DIR / rel_path
                    if f.is_file():
                        f.unlink()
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
        time.sleep(0.1)

    for i, r in enumerate(assets_out):
        r["cell_idx"] = i

    STAGING_PATH.write_text(
        json.dumps({"assets": assets_out, "characters": list(chars_by_id.values())}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    sheets = _render_contact_sheets(assets_out)
    return {
        "total_fetched": len(assets_out),
        "characters_staged": len(chars_by_id),
        "ip_counts": ip_counts,
        "sheets": sheets,
    }


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def apply_pack(discard_indices: set[int]) -> dict[str, Any]:
    if not STAGING_PATH.is_file():
        raise FileNotFoundError(f"Missing staging file: {STAGING_PATH}")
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
        "pack_id": "media_expand_v1_6_1",
        "version": "1.6.1",
        "description": "Targeted patch pack for 8 thin templates: minions, monchhichi, stealabrainrot, thebadguys, monsterhigh, pinkpanther, spirit, scoobydoo.",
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
        "pack_id": "media_expand_v1_6_1",
        "characters_count": len(kept_chars),
        "assets_count": len(kept_assets),
        "counts_by_ip": counts,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Media Expand Pack v1.6.1 (`media_expand_v1_6_1`)\n\n",
        "> **离线随包原图**：本包所有参考图均已随仓库直接附带在 `images/` 目录中（单文件 `< 1.5 MB`），无需联网下载。\n\n",
        f"针对 8 个点名薄弱模板（`minions`、`monchhichi`、`stealabrainrot`、`thebadguys`、`monsterhigh`、`pinkpanther`、`spirit`、`scoobydoo`）专项补厚，新增 **{len(kept_chars)} 个**角色子条目，共挂载 **{len(kept_assets)} 张**经 `6×8` 拼图视觉审计的参考图。\n\n",
        "| `ip_doc_id` | 名称 | 新增参考图 |\n|---|---|---:|\n",
    ]
    for s in TARGETS:
        pid = s["doc_id"]
        lines.append(f"| `{pid}` | {s['name_zh']} | {counts.get(pid, 0)} |\n")
    (PACK_DIR / "README.md").write_text("".join(lines), encoding="utf-8")

    STAGING_PATH.unlink()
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
    parser.add_argument("--only", default="", help="Comma-separated doc_ids to re-fetch")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--discard", default="", help="Comma-separated cell_idx to discard")
    args = parser.parse_args()

    if args.audit_targets:
        print(json.dumps(audit_targets(), ensure_ascii=False, indent=2))
    elif args.fetch:
        only_set = {x.strip() for x in args.only.split(",") if x.strip()} or None
        print(json.dumps(fetch_all(only=only_set), ensure_ascii=False, indent=2))
    elif args.apply:
        discard_set = {int(x.strip()) for x in args.discard.split(",") if x.strip()}
        print(json.dumps(apply_pack(discard_set), ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
