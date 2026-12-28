"""核对原图唯一性、挂载完整性、发布文件和可选的旧图库逐档基线。"""
import argparse
import json
from collections import Counter
from pathlib import Path

from config import DEFAULT_STORE_DIR
from resolve_snapshot import guarded, validate
from schemas import file_sha256, read_jsonl, write_json_atomic


def js(path):
    # 读取已生成的纯数据赋值，不执行其中的 JavaScript。
    return json.loads(path.read_text().strip().splitlines()[-1].split("=", 1)[1].rstrip(";"))


def gallery(store):
    folder = store / "gallery"
    data = js(folder / "data.js")
    assets = js(folder / "shards/gallery_assets.js")
    macros = list(data["macros"])
    for ref in data["aux_shards"]:
        shard = js(guarded(folder, ref["url"]))
        assets.extend(shard["assets"])
        macros.extend(shard["macros"])
    docs = {d["id"]: d for m in macros for d in [m, *m.get("subs", [])]}
    return data, assets, docs


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(store, legacy=None, previous=None):
    if legacy and previous:
        raise ValueError("--legacy 与 --previous 不能同时指定")
    lock = validate(store)
    data, pictures, docs = gallery(store)
    assets = read_jsonl(store / "assets.jsonl")
    boards = read_jsonl(store / "substrates.jsonl")
    identities = {r["doc_id"]: r for r in read_jsonl(store / "docs.jsonl")}
    ids = {a["asset_id"]: a for a in assets}
    require(data["summary"]["snapshot_id"] == store.name, "图库与当前版本不符")
    require(len(ids) == len(assets) == len({a["mount_id"] for a in assets}), "挂载主键重复")
    require(Counter(a["id"] for a in pictures) == Counter(ids.keys()), "画廊与挂载台账不符")
    require(docs.keys() == identities.keys(), "档案 ID 丢失或多出")
    wanted = set()
    for key, d in identities.items():
        for aid in d["mounted_asset_ids"]:
            require(ids[aid]["mounted_doc_id"] == key and ids[aid]["verify_status"] != "discarded", f"错挂 {aid}")
            wanted.add(aid)
    require(wanted == {a["asset_id"] for a in assets if a["mounted_doc_id"] and a["verify_status"] != "discarded"},
            "遗漏挂载")
    require(all(r["rel_path"].startswith("assert://") and Path(r["rel_path"]).stem == r["sha256"]
                for r in assets + boards), "本地路径残留或对象哈希不一致")
    previews = set()
    for p in pictures + data["contact_sheets"] + data["substrates"]:
        url = p.get("url")
        if p.get("st") == "discarded" and not url:
            continue
        require(url and guarded(store / "gallery", url).is_file(), f"预览缺失 {p.get('id')}")
        previews.add(url)
    for d in docs.values():
        if d.get("catalog", {}).get("local_image"):
            require(d["catalog"]["local_image"] in previews, f"图鉴断链 {d['id']}")
    relations = json.loads((store / "relations/summary.json").read_text())
    require(relations["snapshot_id"] == store.name, "模板关系已过期")
    for filename, sha in relations["files"].items():
        require(file_sha256(guarded(store / "relations", filename)) == sha, "关系表内容变化")
    alias_extensions = {}
    if legacy:
        before, old, entries = gallery(legacy)
        require(docs.keys() == entries.keys(), "与旧版档案 ID 集不同")
        for did, d in docs.items():
            require(all(d.get(key) == entries[did].get(key) for key in
                        ("zh", "en", "al", "name_source", "native", "cat", "st", "sum", "anc")), f"档案变更 {did}")
            if d.get("catalog"):
                current, original = d["catalog"].get("aliases", []), entries[did]["catalog"].get("aliases", [])
                if current != original:
                    # 图鉴同时保留日文中点和中文间隔号两种精确查找形式。
                    require(current == list(dict.fromkeys(original + [n.replace("・", "·") for n in original])),
                            f"图鉴别名丢失或新增未说明别名 {did}")
                    alias_extensions[did] = list(set(current) - set(original))
                for key in ("number", "group_id", "names", "sha256", "source_url", "remote_image"):
                    require(d["catalog"].get(key) == entries[did]["catalog"].get(key), f"图鉴变更 {did}")
        for field in ("doc_redirects", "reference_urls", "reference_credits", "templates", "contact_sheets",
                      "workbench_batches", "reroutes"):
            require(before[field] == data[field], f"历史字段不一致 {field}")
        def evidence(items):
            return Counter(tuple(p.get(k) for k in ("doc", "st", "src", "batch", "page", "credit", "variant"))
                           for p in items)
        require(evidence(old) == evidence(pictures), "来源、审核、署名或归属变化")
    diff_summary = None
    comparison_mode = "exact_legacy" if legacy else ("incremental_baseline" if previous else "standalone")
    if previous:
        prev_data, prev_pics, prev_docs = gallery(previous)
        redirects = json.loads((store / "redirects.json").read_text()) if (store / "redirects.json").is_file() else {}
        excluded_doc_ids = {r["doc_id"] for r in read_jsonl(store / "doc_exclusions.jsonl")} if (store / "doc_exclusions.jsonl").is_file() else set()
        missing_docs = [did for did in prev_docs if did not in docs and redirects.get(did) not in docs and did not in excluded_doc_ids]
        require(not missing_docs, f"与上一快照相比丢失档案: {missing_docs[:5]}")
        prev_assets = {a["mount_id"]: a for a in read_jsonl(previous / "assets.jsonl")}
        cur_assets = {a["mount_id"]: a for a in assets}
        cur_discarded_sources = {a["source_id"] for a in assets if a.get("verify_status") == "discarded"}
        cur_rerouted_pairs = {
            (a["source_id"], h["from_doc_id"])
            for a in assets
            for h in (a.get("reroute_history") or [])
            if h.get("from_doc_id")
        }
        missing_mounts = [
            mid for mid, pa in prev_assets.items()
            if mid not in cur_assets
            and pa.get("source_id") not in cur_discarded_sources
            and (pa.get("source_id"), pa.get("mounted_doc_id")) not in cur_rerouted_pairs
        ]
        require(not missing_mounts, f"与上一快照相比丢失挂载: {missing_mounts[:5]}")
        if prev_data.get("workbench_batches"):
            require(len(data.get("workbench_batches", [])) >= len(prev_data["workbench_batches"]), "历史审核批次丢失")
        if prev_data.get("contact_sheets"):
            require(len(data.get("contact_sheets", [])) >= len(prev_data["contact_sheets"]), "历史联系表预览丢失")
        diff_summary = {
            "previous_snapshot": previous.name,
            "prev_docs": len(prev_docs),
            "cur_docs": len(docs),
            "added_docs": len(docs) - len(prev_docs),
            "excluded_docs": len(excluded_doc_ids),
            "prev_mounts": len(prev_assets),
            "cur_mounts": len(cur_assets),
            "added_mounts": len(cur_assets) - len(prev_assets),
            "rerouted_mounts": sum(1 for a in assets if a.get("verify_status") == "rerouted"),
            "status_changed_mounts": sum(
                1 for mid, pa in prev_assets.items()
                if (cur_assets.get(mid) or {}).get("verify_status") != pa.get("verify_status")
            ),
        }
    result = dict(snapshot_id=store.name, vault_version=lock["asset_snapshot"], docs=len(docs),
                  mounts=len(assets), unique_images=len({a["sha256"] for a in assets}), substrates=len(boards),
                  previews=len(previews), history_compared=bool(legacy or previous),
                  comparison_mode=comparison_mode, diff_summary=diff_summary,
                  credits=len(data["reference_credits"]),
                  source_urls=len(data["reference_urls"]), redirects=len(data["doc_redirects"]),
                  review_batches=len(data["workbench_batches"]), sheets=len(data["contact_sheets"]),
                  templates=len(data["templates"]), packs=dict(Counter(a["origin_pack"] for a in assets)),
                  catalog_alias_additions=alias_extensions, status=dict(Counter(a["verify_status"] for a in assets)))
    write_json_atomic(store / "release_check.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store-dir", type=Path, default=DEFAULT_STORE_DIR)
    parser.add_argument("--legacy", type=Path)
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.store_dir.resolve(), args.legacy, args.previous)))
