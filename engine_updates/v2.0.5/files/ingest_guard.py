"""Hard gates for DLC ingestion: title alignment for AniList/Steam and placeholder rejection."""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable

KNOWN_PLACEHOLDER_SHA256S: frozenset[str] = frozenset({
    "feb60022fbe84f3c",  # AniList NO IMAGE placeholder prefix
})


def _norm(text: str) -> str:
    s = unicodedata.normalize("NFKC", str(text or "")).casefold()
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", s)


def _matches_any(candidates: Iterable[str], expected_aliases: Iterable[str]) -> bool:
    norm_cands = [_norm(c) for c in candidates if _norm(c)]
    norm_aliases = [_norm(a) for a in expected_aliases if len(_norm(a)) >= 2]
    if not norm_cands or not norm_aliases:
        return False
    for c in norm_cands:
        for a in norm_aliases:
            if a in c or c in a:
                return True
    return False


def validate_anilist_media_title(media_titles: Iterable[str], expected_aliases: Iterable[str]) -> bool:
    """Require AniList media title/synonyms to match at least one expected IP alias."""
    return _matches_any(media_titles, expected_aliases)


def validate_steam_app_title(app_name: str, expected_aliases: Iterable[str]) -> bool:
    """Require Steam app name to match at least one expected IP alias."""
    return _matches_any([app_name], expected_aliases)


def is_known_placeholder(image_url: str = "", sha256: str = "") -> bool:
    """Reject known placeholder URLs (e.g. AniList default.jpg) or known placeholder digests."""
    u = str(image_url or "").strip().lower()
    if "anilistcdn" in u and "default.jpg" in u:
        return True
    if any(tok in u for tok in ("no_image", "no-image", "placeholder")):
        return True
    s = str(sha256 or "").strip().lower()
    return any(s.startswith(pref) for pref in KNOWN_PLACEHOLDER_SHA256S)
