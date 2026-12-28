"""将基础档案和选中的 DLC 编译为共享只读快照。发布指针单独切换。"""
import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from collections import Counter
from pathlib import Path

from config import LEGACY_STORE, RUNTIME, RULE_BINDINGS_DIR
from dlc_scope import apply_scope
from schemas import file_sha256, read_jsonl, write_json_atomic, write_jsonl_atomic


BASE_FILES = ("docs.jsonl", "assets.jsonl", "substrates.jsonl",
              "templates.jsonl", "reroute_log.jsonl", "pool_plan.json", "expansion_roadmap.json",
              "breadth_backlog.json", "sch_roster_sources.json", "anime_roster_sources.json",
              "game_roster_sources.json", "mega_ip_roster_sources.json")


def digest(value):
    return hashlib.sha256((json.dumps(value, sort_keys=True, ensure_ascii=False,
                                      separators=(",", ":")) + "\n").encode()).hexdigest()


def guarded(root, name):
    p = root.resolve() / name
    if Path(name).is_absolute() or ".." in Path(name).parts or p.resolve() != p:
        raise ValueError(f"不接受外部引用 {name}")
    return p


def selected_packs(catalog, names):
    if not catalog:
        if names:
            raise ValueError("缺少 DLC 目录")
        return []
    manifest = json.loads(catalog.read_text())
    if manifest["schema"] != "flywheel.dlc.v1":
        raise ValueError("DLC schema")
    all_packs = {p["id"]: p for p in manifest["packs"]}
    if len(all_packs) != len(manifest["packs"]):
        raise ValueError("DLC ID 重复")
    requested = set(names or [k for k, v in all_packs.items() if v["kind"] != "mirror"])
    todo = list(requested)
    while todo:
        key = todo.pop()
        if key not in all_packs or all_packs[key]["kind"] == "mirror":
            raise ValueError(f"未知包或历史镜像 {key}")
        for dep in all_packs[key].get("requires", []):
            if dep not in requested:
                requested.add(dep)
                todo.append(dep)
    result, done = [], set()
    for key, meta in all_packs.items():
        if key not in requested:
            continue
        if not re.fullmatch("[a-z0-9_]+", key) or not set(meta.get("requires", [])) <= done:
            raise ValueError(f"依赖顺序或循环错误 {key}")
        folder = guarded(catalog.parent, f"packs/{key}")
        if not folder.is_dir():
            raise FileNotFoundError(folder)
        actual_files = {f.name for f in folder.iterdir() if f.suffix in {".json", ".jsonl"}}
        # 只允许声明过的关系表参与装配，避免目录里多出同名修订后被静默采纳。
        loadable = {"scope.json", "macros.jsonl", "characters.jsonl", "names.jsonl", "assets.jsonl",
                    "identity_aliases.jsonl", "asset_reassignments.jsonl", "asset_exclusions.jsonl",
                    "asset_status_overrides.jsonl", "doc_exclusions.jsonl",
                    "index.json", "art_manifest.jsonl", "dlc_docs.jsonl", "dlc_assets.jsonl",
                    "tpl_to_ip_map.jsonl", "mount_manifest.jsonl", "mount_summary.json", "dlc_backlog.json"}
        if (actual_files & loadable) - set(meta["files"]):
            raise ValueError(f"存在未被版本锁覆盖的增量文件 {key}")
        for filename, checksum in meta["files"].items():
            if file_sha256(guarded(folder, filename)) != checksum:
                raise ValueError(f"DLC 校验失败 {key}/{filename}")
        result.append((meta, folder))
        done.add(key)
    return result


class Vault:
    def __init__(self, root, version):
        if not re.fullmatch("[0-9a-f]{64}", version):
            raise ValueError("无效 Assert 版本")
        self.root = root
        folder = guarded(root, "snapshots/" + version)
        files = {n: file_sha256(guarded(folder, n)) for n in ("objects.jsonl", "sources.jsonl")}
        if digest(files) != version or json.loads((folder / "complete.json").read_text())["files"] != files:
            raise ValueError("Assert 清单与版本不符")
        self.objects = {r["sha256"]: r for r in read_jsonl(folder / "objects.jsonl")}
        self.sources = {r["path"]: r for r in read_jsonl(folder / "sources.jsonl")}
        self.checked = {}

    def locate(self, sha):
        if sha not in self.checked:
            obj = self.objects[sha]
            if obj["integrity"] not in ("parsed_svg", "decoded"):
                raise ValueError(f"隔离文件 {sha}")
            p = guarded(self.root, obj["path"])
            if p.stem != sha or file_sha256(p) != sha:
                raise ValueError(f"原图校验失败 {sha}")
            self.checked[sha] = p
        return self.checked[sha]

    def uri(self, sha):
        self.locate(sha)
        return "assert://" + self.objects[sha]["path"]


def add_catalog(folder, out, assets, docs, pack):
    index = json.loads((folder / "index.json").read_text())
    art = {r["dex_number"]: r for r in read_jsonl(folder / "art_manifest.jsonl")}
    entries = []
    for entry in index["entries"]:
        did, num = entry["doc_id"], entry["dex_number"]
        if did not in docs:
            raise ValueError(f"图鉴缺档 {did}")
        sha = art[num]["sha256"]
        names = entry["names"]
        names["zh-Hans"] = names["zh-Hans"].replace("・", "·")
        entries.append(dict(doc_id=did, number=num, group_id=entry["generation"], names=names,
                            aliases=list(dict.fromkeys([entry["server_name"], names["zh-Hans"]])),
                            local_image=f"thumbs/{sha[:16]}.webp", sha256=sha,
                            remote_image=entry["art_url"], source_url=entry["official_page"]))
        assets.append(dict(asset_id=f"ast_catalog_{sha[:16]}", mounted_doc_id=did, sha256=sha,
                           source_repo="dlc_reference_catalog", source_type="official_pokedex",
                           name_hint=names["zh-Hans"], verify_status="match", origin_pack=pack))
    write_json_atomic(out / "catalogs/pokemon.json",
                      dict(doc_id=index["ip_doc_id"], group_label="世代", entry_label="物种",
                           number_label="全国图鉴编号", groups=index["generations"], entries=entries,
                           related=index["legacy"]))


def assemble(args, out):
    marker = args.base / "base.lock.json"
    if marker.exists():
        info = json.loads(marker.read_text())
        files = {p.name: file_sha256(guarded(args.base, p.name)) for p in args.base.iterdir() if p != marker}
        if info["schema"] != "flywheel.base.v1" or digest(files) != info["id"] or files != info["files"]:
            raise ValueError("基础包缺文件或被修改")
        if args.bindings is None:
            args.bindings = args.base
    if args.bindings is None:
        args.bindings = RULE_BINDINGS_DIR
    db = Vault(args.vault, args.version)
    docs_list = read_jsonl(args.base / "docs.jsonl")
    docs = {d["doc_id"]: d for d in docs_list}
    assets = read_jsonl(args.base / "assets.jsonl")
    if not docs or len(docs) != len(docs_list) or not assets:
        raise ValueError("空库或基础档案重名")
    by_owner = {(a["mounted_doc_id"], a["asset_id"]) for a in assets}
    issues = [dict(doc_id=did, asset_id=aid, reason="owner_mismatch") for did, d in docs.items()
              for aid in d["mounted_asset_ids"] if (did, aid) not in by_owner]
    packs = selected_packs(args.catalog, args.pack)
    redirects = {}
    excluded_docs = []
    pack_reroutes = []
    catalog_packs = []
    for meta, folder in packs:
        name = meta["id"]
        kind = meta["kind"]
        if kind == "index":
            catalog_packs.append((folder, name))
        elif kind == "server":
            for r in read_jsonl(folder / "dlc_docs.jsonl"):
                if r["doc_id"] in docs:
                    raise ValueError(f"重复档案 {r['doc_id']}")
                docs[r["doc_id"]] = r
            for a in read_jsonl(folder / "dlc_assets.jsonl"):
                assets.append(dict(a, origin_pack=name))
            for filename in meta["files"]:
                if filename not in ("dlc_docs.jsonl", "mount_summary.json", "mount_manifest.jsonl",
                                    "tpl_to_ip_map.jsonl", "dlc_backlog.json"):
                    continue
                (out / "server").mkdir(exist_ok=True)
                shutil.copyfile(folder / filename, out / "server" / filename)
        elif kind == "scope":
            renamed, pictures = apply_scope(
                folder, docs, assets, resolve=db.locate, excluded_docs=excluded_docs, reroutes=pack_reroutes
            )
            if set(renamed) & (set(redirects) | set(redirects.values())):
                raise ValueError("重复或间接重定向")
            redirects.update(renamed)
            for pic, _ in pictures:
                assets.append(dict(asset_id=pic["id"], sha256=pic["sha256"], mounted_doc_id=pic["doc"],
                                   origin_pack=name, source_repo=pic["repo"], source_type=pic["src"],
                                   verify_status=pic["st"], name_hint=pic["hint"],
                                   declared_rights=pic.get("rights"),
                                   source_url=pic.get("page"), image_url=pic.get("image_url"),
                                   credit=pic.get("credit"), evidence=pic.get("evidence"),
                                   gallery_meta={k: pic[k] for k in ("variant", "page", "credit")}))
        else:
            raise ValueError(kind)
    for folder, name in catalog_packs:
        add_catalog(folder, out, assets, docs, name)
    for d in docs.values():
        if d.get("parent_doc_id") and d["parent_doc_id"] not in docs:
            raise ValueError(f"父档缺失 {d['doc_id']}")
        d["mounted_asset_ids"] = []
    counts = Counter(a["asset_id"] for a in assets)
    sources = {}
    all_rights_by_sha = {}
    for row in db.sources.values():
        all_rights_by_sha.setdefault(row["sha256"], set()).add(row.get("rights") or "unknown")
        if row["role"] == "dlc":
            key = row["pack"], row["sha256"]
            if key in sources:
                raise ValueError(f"同一增量内来源不唯一，请先明确挂载来源 {key}")
            sources[key] = row

    def _conservative_rights(variants):
        if "unknown" in variants:
            return "unknown"
        if "reference_only_unverified_reuse" in variants:
            return "reference_only_unverified_reuse"
        return sorted(variants)[0] if variants else "unknown"

    seen = set()
    for a in assets:
        sha, owner, aid = a["sha256"], a.get("mounted_doc_id"), a["asset_id"]
        origin = a.get("origin_pack", "base")
        source = db.sources[a["rel_path"]] if origin == "base" else sources[origin, sha]
        if source["sha256"] != sha:
            raise ValueError("来源与对象不一致")
        sid = digest([source["path"], sha])
        role = a["source_type"]
        mount = digest([owner, origin, role, sid])
        if mount in seen:
            raise ValueError(f"重复挂载 {mount}")
        seen.add(mount)
        if counts[aid] > 1:
            a["asset_id"] = f"{aid}_{mount[:12]}"
        declared = a.pop("declared_rights", None)
        assert_rights = source.get("rights") or "unknown"
        if a.get("source_repo") == "dlc_ip_scope" and declared:
            if assert_rights == "unknown" or assert_rights != declared:
                raise ValueError(f"DLC 台账用途声明与 Assert 来源不一致或丢失 {origin}/{aid}: {declared} vs {assert_rights}")
        sha_variants = all_rights_by_sha.get(sha, {assert_rights})
        effective_rights = _conservative_rights(sha_variants | {assert_rights})
        obj_integrity = db.objects[sha]["integrity"]
        ev = dict(a.get("evidence") or {
            "integrity": obj_integrity,
            "entity_check": "legacy_unrecorded",
            "mark_visibility": "unverified",
            "evidence_type": a.get("source_type") or "unclassified",
            "review_method": "legacy_unrecorded",
            "review_ref": None,
        })
        ev["integrity"] = obj_integrity
        update_fields = dict(
            legacy_asset_id=aid, mount_id=mount, origin_pack=origin, source_id=sid,
            rel_path=db.uri(sha), ext=db.locate(sha).suffix[1:],
            rights=effective_rights, effective_rights=effective_rights,
            evidence=ev, training_status="needs_approval",
        )
        if len(sha_variants) > 1:
            update_fields["source_rights_variants"] = sorted(sha_variants)
        if source.get("source") and not a.get("source_url"):
            update_fields["source_url"] = source["source"]
        if source.get("image_url") and not a.get("image_url"):
            update_fields["image_url"] = source["image_url"]
        if source.get("credit") and not a.get("credit"):
            update_fields["credit"] = source["credit"]
        a.update(**update_fields)
        if a.get("verify_status") != "discarded" and owner:
            if owner not in docs:
                raise ValueError(f"挂载目标不存在 {owner}")
            docs[owner]["mounted_asset_ids"].append(a["asset_id"])
    if len(set(a["asset_id"] for a in assets)) != len(assets):
        raise ValueError("资产 ID 冲突")
    boards = read_jsonl(args.base / "substrates.jsonl")
    for b in boards:
        source = db.sources[b["rel_path"]]
        if source["old_id"] != b["substrate_id"] or not source["quality"]["print_eligible"]:
            raise ValueError("底板选择错误")
        b.update(rel_path=db.uri(source["sha256"]), sha256=source["sha256"],
                 quality_version=source["quality_version"], source_id=digest([source["path"], source["sha256"]]))
    write_jsonl_atomic(out / "assets.jsonl", assets)
    write_jsonl_atomic(out / "docs.jsonl", docs.values())
    write_jsonl_atomic(out / "substrates.jsonl", boards)
    write_jsonl_atomic(out / "unresolved.jsonl", issues)
    write_jsonl_atomic(out / "doc_exclusions.jsonl", excluded_docs)
    write_json_atomic(out / "redirects.json", redirects)
    for filename in BASE_FILES[3:]:
        if filename == "reroute_log.jsonl" and pack_reroutes:
            base_reroutes = read_jsonl(args.base / filename) if (args.base / filename).is_file() else []
            write_jsonl_atomic(out / filename, base_reroutes + pack_reroutes)
        elif (args.base / filename).is_file():
            shutil.copyfile(args.base / filename, out / filename)
    if not (out / "templates.jsonl").is_file():
        raise ValueError("缺少模板清单")
    if args.bindings:
        bindings = read_jsonl(args.bindings / "entity_template_bindings.jsonl")
        if not bindings:
            raise ValueError("指定的 L2 绑定不存在")
        write_jsonl_atomic(out / "entity_template_bindings.jsonl", bindings)
    tpl = read_jsonl(out / "server/tpl_to_ip_map.jsonl")
    for t in tpl:
        key = t.get("target_doc_id")
        if key:
            t["target_doc_id"] = redirects.get(key, key)
            if t["target_doc_id"] not in docs:
                raise ValueError(f"模板目标缺失 {key}")
    write_jsonl_atomic(out / "effective_bindings.jsonl", tpl)
    lock = dict(schema="flywheel.knowledge.v1", asset_snapshot=args.version,
                packs=[p["id"] for p, _ in packs], packs_digest=digest([p for p, _ in packs]),
                files={str(p.relative_to(out)): file_sha256(p) for p in sorted(out.rglob("*")) if p.is_file()})
    summary = dict(snapshot_id=digest(lock), docs_total=len(docs), assets_total=len(assets),
                   unique_images=len({r["sha256"] for r in assets}), substrates_printable=len(boards),
                   unresolved=len(issues), excluded_docs=len(excluded_docs), redirects=len(redirects), objects_checked=len(db.checked),
                   templates=len(read_jsonl(out / "templates.jsonl")), dlc_bindings=len(tpl),
                   unmapped=sum(not r["target_doc_id"] for r in tpl),
                   assets_by_verify_status=dict(Counter(r["verify_status"] for r in assets)))
    write_json_atomic(out / "summary.json", summary)
    write_json_atomic(out / "knowledge.lock.json", lock)
    return summary


def validate(folder):
    lock = json.loads((folder / "knowledge.lock.json").read_text())
    if digest(lock) != folder.name:
        raise ValueError("知识版本不符")
    for path, expected in lock["files"].items():
        if file_sha256(guarded(folder, path)) != expected:
            raise ValueError(f"快照变化 {path}")
    return lock


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--base", type=Path, default=LEGACY_STORE)
    parser.add_argument("--bindings", type=Path)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--pack", action="append")
    args = parser.parse_args()
    RUNTIME.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNTIME) as tmp:
        out = Path(tmp) / "stage"
        out.mkdir()
        report = assemble(args, out)
        target = RUNTIME / report["snapshot_id"]
        if not target.exists():
            out.rename(target)
        from build_relations import build
        build(target)  # 确认快照完整并重建只读关系索引
        print(json.dumps(report))


if __name__ == "__main__":
    main()
