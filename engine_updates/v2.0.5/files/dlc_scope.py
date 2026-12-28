"""DLC 的实体与挂载变更，供装配器及旧图库兼容入口使用。"""
import json
from pathlib import Path
from typing import Any

from schemas import file_sha256, read_jsonl


VALID_CORE_CATEGORIES = {
    "media_anime_game",
    "brand_trademark",
    "celebrity_band_artist",
    "sports_university",
    "official_flag_emblem",
    "culture_art_motifs",
    "iconic_product_design",
}


def apply_scope(
    pack: Path, docs: dict[str, dict[str, Any]], assets: list[dict[str, Any]], resolve=None,
    excluded_docs: list[dict[str, Any]] | None = None,
    reroutes: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, str], list[tuple[dict[str, Any], Path]]]:
    """Load reviewed character records, names, identity aliases, and reference images."""
    scope_path = pack / "scope.json"
    if not scope_path.is_file():
        return {}, []
    scope = json.loads(scope_path.read_text(encoding="utf-8"))
    root_ids = {row["doc_id"] for row in scope["entities"]}
    name_root_ids = root_ids | set(scope.get("role_name_scope", []))

    created_macros: set[str] = set()
    for row in read_jsonl(pack / "macros.jsonl"):
        doc_id = row["doc_id"]
        if doc_id not in root_ids or doc_id in docs or not row["source_url"].startswith("https://"):
            raise ValueError(f"Invalid or repeated DLC macro: {doc_id}")
        cat = row.get("category_type") or "media_anime_game"
        tier = row.get("pool_tier") or "core"
        if tier == "core" and cat not in VALID_CORE_CATEGORIES:
            raise ValueError(f"Invalid DLC macro category_type: {doc_id} / {cat}")
        macro_doc: dict[str, Any] = {
            "doc_id": doc_id, "parent_doc_id": None,
            "category_type": cat,
            "doc_level": "macro", "submodule_type": "", "origin": "dlc_ip_scope",
            "pool_tier": tier, "status": "active",
            "name_zh": row["name_zh"], "name_en": row["name_en"], "aliases": row.get("aliases", []),
            "summary_text": row["summary_text"], "source_name_zh": row["source_url"],
            "has_scoped_name": True, "mounted_asset_ids": [],
        }
        if row.get("industry_sector"):
            macro_doc["industry_sector"] = row["industry_sector"]
        if row.get("visual_anchors"):
            macro_doc["visual_anchors"] = row["visual_anchors"]
        docs[doc_id] = macro_doc
        created_macros.add(doc_id)

    created_chars: set[str] = set()
    for row in read_jsonl(pack / "characters.jsonl"):
        parent_id, doc_id = row["ip_doc_id"], row["doc_id"]
        parent = docs.get(parent_id)
        if (parent_id not in root_ids or not parent or parent.get("doc_level") != "macro"
                or parent.get("category_type") != "media_anime_game"
                or doc_id in docs or not doc_id.startswith(f"{parent_id}__")
                or not row["source_url"].startswith("https://")):
            raise ValueError(f"Invalid or repeated DLC character: {doc_id}")
        sub_type = row.get("submodule_type") or "character"
        if sub_type not in {"character", "faction", "symbol_element", "work_reference"}:
            sub_type = "character"
        docs[doc_id] = {
            "doc_id": doc_id, "parent_doc_id": parent_id, "category_type": parent["category_type"],
            "doc_level": "submodule", "submodule_type": sub_type, "origin": "dlc_ip_scope",
            "name_zh": row["name_zh"], "name_en": row["name_en"], "aliases": row["aliases"],
            "summary_text": row["summary_text"], "source_name_zh": row["source_url"],
            "has_scoped_name": True, "mounted_asset_ids": [],
        }
        created_chars.add(doc_id)

    def owner(doc_id: str) -> str:
        doc = docs.get(doc_id)
        return (doc.get("parent_doc_id") or doc_id) if doc else ""

    def targeted_asset(aid, source, source_type=None):
        matches = [a for a in assets if a["asset_id"] == aid and a.get("mounted_doc_id") == source]
        if len(matches) > 1 and source_type:
            matches = [a for a in matches if a.get("source_type") == source_type]
        if len(matches) > 1:
            raise ValueError(f"同一实体下有多条同 ID 的来源记录，无法自动更改 {source}/{aid}")
        if not matches:
            prior = [a for a in assets if a["asset_id"] == aid and a.get("verify_status") == "discarded"]
            if len(prior) > 1 and source_type:
                prior = [a for a in prior if a.get("source_type") == source_type]
            return prior[0] if len(prior) == 1 else None
        return matches[0]

    assignments = read_jsonl(pack / "asset_reassignments.jsonl")
    if assignments:
        for row in assignments:
            source, target = row["from_doc_id"], row["to_doc_id"]
            aid = row["asset_id"]
            asset = targeted_asset(aid, source)
            is_cross = bool(row.get("cross_ip") is True or (row.get("to_ip_doc_id") and row["to_ip_doc_id"] != row["ip_doc_id"]))
            if is_cross:
                to_ip = row.get("to_ip_doc_id") or owner(target)
                if (source == target or source not in docs or target not in docs
                        or owner(source) != row["ip_doc_id"] or owner(target) != to_ip
                        or owner(source) not in name_root_ids or owner(target) not in name_root_ids
                        or not asset or asset.get("mounted_doc_id") != source
                        or asset.get("verify_status") == "discarded"
                        or aid in docs[target].get("mounted_asset_ids", [])):
                    raise ValueError(f"Invalid cross-IP DLC asset reassignment: {aid} / {source} -> {target}")
                if not str(row.get("reason") or "").strip() or not str(row.get("review_ref") or "").strip():
                    raise ValueError(f"Cross-IP reassignment missing reason or review_ref: {aid}")
                if aid in docs[source].get("mounted_asset_ids", []):
                    docs[source]["mounted_asset_ids"].remove(aid)
                docs[target].setdefault("mounted_asset_ids", []).append(aid)
                asset["mounted_doc_id"] = target
                asset["verify_status"] = "rerouted"
                entry = {
                    "timestamp": row.get("timestamp") or f"pack:{pack.name}",
                    "asset_id": aid,
                    "from_doc_id": source,
                    "to_doc_id": target,
                    "from_ip_doc_id": row["ip_doc_id"],
                    "to_ip_doc_id": to_ip,
                    "created_new_doc": bool(row.get("created_new_doc", target in created_macros or target in created_chars)),
                    "reason": row["reason"],
                    "review_ref": row["review_ref"],
                    "origin_pack": pack.name,
                }
                asset.setdefault("reroute_history", []).append(entry)
                if reroutes is not None:
                    reroutes.append(entry)
            else:
                if (source == target or owner(source) != row["ip_doc_id"] or owner(target) != row["ip_doc_id"]
                        or owner(target) not in name_root_ids or not asset or asset.get("mounted_doc_id") != source
                        or aid not in docs[source].get("mounted_asset_ids", [])
                        or aid in docs[target].get("mounted_asset_ids", [])):
                    raise ValueError(f"Invalid DLC asset reassignment: {aid} / {source} -> {target}")
                docs[source]["mounted_asset_ids"].remove(aid)
                docs[target].setdefault("mounted_asset_ids", []).append(aid)
                asset["mounted_doc_id"] = target

    exclusions = read_jsonl(pack / "asset_exclusions.jsonl")
    if exclusions:
        for row in exclusions:
            aid, source = row["asset_id"], row["from_doc_id"]
            asset = targeted_asset(aid, source, row.get("source_type"))
            if asset and asset.get("verify_status") == "discarded":
                continue
            if not asset or asset.get("mounted_doc_id") != source:
                raise ValueError(f"排除前置条件不符 {aid}")
            if source in docs and aid in docs[source].get("mounted_asset_ids", []):
                docs[source]["mounted_asset_ids"].remove(aid)
            asset["mounted_doc_id"] = ""
            asset["verify_status"] = "discarded"

    doc_exclusions = read_jsonl(pack / "doc_exclusions.jsonl")
    if doc_exclusions:
        for row in doc_exclusions:
            did = row["doc_id"]
            if row.get("optional_source") and did not in docs:
                continue
            doc = docs.get(did)
            if not doc:
                raise ValueError(f"子档退役目标不存在: {did}")
            if doc.get("doc_level") != "submodule" or doc.get("origin") != "dlc_ip_scope":
                raise ValueError(f"仅允许退役 dlc_ip_scope 子档，禁止退役主档或基础库档案: {did}")
            if owner(did) != row["ip_doc_id"] or owner(did) not in name_root_ids:
                raise ValueError(f"子档退役归属不符: {did} / {row.get('ip_doc_id')}")
            if not str(row.get("reason") or "").strip() or not str(row.get("review_ref") or "").strip():
                raise ValueError(f"子档退役缺少 reason 或 review_ref: {did}")
            if doc.get("mounted_asset_ids") or any(
                a.get("mounted_doc_id") == did and a.get("verify_status") != "discarded" for a in assets
            ):
                raise ValueError(f"子档仍有未丢弃资产，禁止退役: {did}")
            del docs[did]
            if excluded_docs is not None:
                excluded_docs.append({**row, "origin_pack": pack.name})

    overrides = read_jsonl(pack / "asset_status_overrides.jsonl")
    if overrides:
        allowed_statuses = {"auto_candidate", "verified_visible", "verified_no_visible_mark", "pending_visual_review", "match"}
        for row in overrides:
            aid, source = row["asset_id"], row["from_doc_id"]
            new_st = row["new_verify_status"]
            if new_st not in allowed_statuses:
                raise ValueError(f"不支持的状态修订 {aid}: {new_st}")
            asset = targeted_asset(aid, source)
            if not asset or asset.get("verify_status") == "discarded" or asset.get("mounted_doc_id") != source:
                raise ValueError(f"状态修订前置条件不符 {aid} / {source}")
            if owner(source) != row["ip_doc_id"]:
                raise ValueError(f"状态修订归属不符 {aid}: {source}")
            if new_st in {"verified_visible", "match"}:
                ev = row.get("evidence") or {}
                if (ev.get("review_method") not in {"contact_sheet_human", "single_image_human"}
                        or not str(ev.get("review_ref") or "").strip()
                        or ev.get("mark_visibility") != "visible" or ev.get("entity_check") != "confirmed"):
                    raise ValueError(f"晋升缺少人工审核证据 {aid}")
            asset["verify_status"] = new_st
            if isinstance(row.get("evidence"), dict):
                prev_ev = dict(asset.get("evidence") or {})
                prev_ev.update(row["evidence"])
                asset["evidence"] = prev_ev
            if row.get("reason"):
                asset["status_override_reason"] = row["reason"]

    redirects: dict[str, str] = {}
    alias_rows = read_jsonl(pack / "identity_aliases.jsonl")
    for row in alias_rows:
        previous, canonical = row["doc_id"], row["canonical_doc_id"]
        if row.get("optional_source") and previous not in docs:
            continue
        if (previous in redirects or previous == canonical or owner(previous) not in name_root_ids
                or owner(previous) != owner(canonical) or previous in name_root_ids or canonical in name_root_ids
                or docs[previous].get("submodule_type") != docs[canonical].get("submodule_type")):
            raise ValueError(f"Invalid DLC identity alias: {previous} -> {canonical}")
        redirects[previous] = canonical
    if redirects.keys() & redirects.values():
        raise ValueError("DLC identity aliases must resolve directly to a canonical ID")
    for previous, canonical in redirects.items():
        source, target = docs[previous], docs[canonical]
        target["aliases"] = list(dict.fromkeys([
            *target.get("aliases", []), source.get("name_zh", ""), source.get("name_en", ""), previous,
            *source.get("aliases", []),
        ]))
        target["mounted_asset_ids"] = list(dict.fromkeys([
            *target.get("mounted_asset_ids", []), *source.get("mounted_asset_ids", []),
        ]))
    for a in assets:
        if a.get("mounted_doc_id") in redirects:
            a["mounted_doc_id"] = redirects[a["mounted_doc_id"]]
    for previous in redirects:
        del docs[previous]

    named: set[str] = set()
    for row in read_jsonl(pack / "names.jsonl"):
        doc_id = row["doc_id"]
        if owner(doc_id) not in name_root_ids or owner(doc_id) != row["ip_doc_id"] or doc_id in named:
            raise ValueError(f"Invalid or repeated DLC name: {doc_id}")
        named.add(doc_id)
        doc = docs[doc_id]
        doc["name_before_scope"] = doc.get("name_zh", "")
        removed_aliases = set(row.get("remove_aliases", []))
        inherited_aliases = [alias for alias in [*doc.get("aliases", []), doc.get("name_zh", ""), doc.get("name_en", "")]
                             if alias and alias not in removed_aliases]
        doc["aliases"] = list(dict.fromkeys(filter(None, [
            *inherited_aliases, *row.get("aliases", []),
        ])))
        doc["name_zh"] = row["name_zh"]
        if row.get("name_en"):
            doc["name_en"] = row["name_en"]
        if row.get("name_native"):
            doc["name_native"] = row["name_native"]
        if row.get("card_type") == "work_reference" and doc.get("submodule_type") == "character":
            doc["submodule_type"] = "work_reference"
        doc["source_name_zh"] = row.get("source_url") or doc.get("source_name_zh", "")
        doc["has_scoped_name"] = True

    local_refs: list[tuple[dict[str, Any], Path]] = []
    existing_ids = {a["asset_id"] for a in assets}
    for row in read_jsonl(pack / "assets.jsonl"):
        doc_id = redirects.get(row["doc_id"], row["doc_id"])
        digest = row["sha256"]
        asset_id = f"ast_scope_{digest[:16]}"
        source_url = row["source_url"]
        if (owner(doc_id) not in root_ids or owner(doc_id) != row["ip_doc_id"]
                or not source_url.startswith("https://") or not row["image_url"].startswith("https://")
                or asset_id in existing_ids):
            raise ValueError(f"Invalid or repeated DLC reference: {row['doc_id']} / {asset_id}")
        existing_ids.add(asset_id)
        file = resolve(digest) if resolve else (pack / row["pack_rel_path"]).resolve()
        if not resolve and not file.is_relative_to(pack.resolve()):
            raise ValueError(f"DLC reference escapes its pack: {file}")
        if not file.is_file():
            raise FileNotFoundError(file)
        if file_sha256(file) != digest:
            raise ValueError(f"DLC reference digest mismatch: {file.name}")
        verif = row.get("verification") or "auto_candidate"
        review_method = row.get("review_method")
        review_ref = row.get("review_ref")
        evidence_type = row.get("evidence_type") or row["kind"]
        if verif == "auto_candidate" or review_method == "auto_heuristic":
            st = "auto_candidate"
            evidence = {
                "integrity": "decoded",
                "entity_check": "unverified",
                "mark_visibility": "unverified",
                "evidence_type": evidence_type,
                "review_method": "auto_heuristic",
                "review_ref": None,
            }
        elif verif == "verified_visible":
            if not str(review_ref or "").strip() or review_method not in {"contact_sheet_human", "single_image_human"}:
                raise ValueError(f"verified_visible 缺少有效人工审核证据: {asset_id}")
            st = "verified_visible"
            evidence = {
                "integrity": "decoded",
                "entity_check": "confirmed",
                "mark_visibility": "visible",
                "evidence_type": evidence_type,
                "review_method": review_method,
                "review_ref": review_ref,
            }
        elif verif == "verified_no_visible_mark":
            st = "verified_no_visible_mark"
            evidence = {
                "integrity": "decoded",
                "entity_check": row.get("entity_check") or "confirmed",
                "mark_visibility": "occluded_or_none",
                "evidence_type": evidence_type,
                "review_method": review_method or "contact_sheet_human",
                "review_ref": review_ref,
            }
        elif verif == "visual_match":
            st = "match"
            evidence = {
                "integrity": "decoded",
                "entity_check": "legacy_unverified_visual_match",
                "mark_visibility": "unverified",
                "evidence_type": evidence_type,
                "review_method": "legacy_unrecorded",
                "review_ref": None,
            }
        else:
            raise ValueError(f"未知 verification 状态 {asset_id}: {verif}")
        local_refs.append(({
            "id": asset_id, "doc": doc_id, "sha256": digest, "ext": file.suffix.lstrip("."),
            "repo": "dlc_ip_scope", "st": st, "src": row["kind"], "hint": row["label"],
            "variant": row["kind_label"], "page": source_url, "image_url": row["image_url"],
            "credit": row["source_name"], "rights": row.get("rights"), "evidence": evidence,
        }, file))
    return redirects, local_refs
