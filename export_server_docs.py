"""导出经过筛选的服务端 DLC，保留可迁移的资产路径。"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def save_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def save_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def export(source: Path, target: Path, coding_root: Path) -> None:
    if target.exists():
        raise FileExistsError(f"请指定一个新的输出目录，便于核对发布差异：{target}")
    manifest = jsonl(source / "mount_manifest.jsonl")
    relationships = jsonl(source / "tpl_to_ip_map.jsonl")
    docs = jsonl(source / "dlc_docs.jsonl")
    assets = [asset for asset in jsonl(source / "dlc_assets.jsonl") if asset.get("verify_status") == "match"]
    backlog = json.loads((source / "dlc_backlog.json").read_text(encoding="utf-8"))
    summary = json.loads((source / "mount_summary.json").read_text(encoding="utf-8"))
    tpl_fields = ("tpl_doc_id", "tpl_name", "source_prefix", "target_doc_id", "target_name_zh", "target_category", "match_method")
    manifest_fields = ("server_doc_id", "source_prefix", "name", "mount_status", "target_doc_id",
                       "target_category", "match_via", "dlc_pack", "has_image")
    if len(manifest) != summary["source_total_rows"]:
        raise ValueError("发布清单条数与审计概要不一致")
    if len(relationships) != summary["tpl_relation_map"]["total_tpl_entries"]:
        raise ValueError("模板映射条数与审计概要不一致")
    targets = {doc["doc_id"]: set(doc["mounted_asset_ids"]) for doc in docs}
    if len(targets) != len(docs) or len(assets) != summary["dlc_v1_0"]["verified_assets"]:
        raise ValueError("DLC 档案或已核验资产与概要不一致")
    if any(str(doc.get("summary_text") or "").lstrip().startswith("模板原文") for doc in docs):
        raise ValueError("发现模板原文记录")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".export_", dir=target.parent) as tmp:
        stage = Path(tmp) / "pack"
        stage.mkdir()
        packaged = []
        for asset in assets:
            src = (coding_root / asset["rel_path"]).resolve()
            relative = src.relative_to(source.resolve())
            if relative.parts[0] != "crawled" or asset["asset_id"] not in targets[asset["mounted_doc_id"]]:
                raise ValueError(f"无效资产挂载：{asset['asset_id']}")
            if hashlib.sha256(src.read_bytes()).hexdigest() != asset["sha256"]:
                raise ValueError(f"资产内容校验失败：{src.name}")
            copied = stage / relative
            copied.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, copied)
            row = dict(asset)
            row.pop("rel_path")
            row["pack_rel_path"] = relative.as_posix()
            packaged.append(row)
        relations = [{k: row[k] for k in tpl_fields} for row in relationships]
        save_jsonl(stage / "dlc_docs.jsonl", docs)
        save_jsonl(stage / "dlc_assets.jsonl", packaged)
        save_jsonl(stage / "tpl_to_ip_map.jsonl", relations)
        save_json(stage / "tpl_to_ip_map.json", {row["tpl_doc_id"]: row for row in relations})
        save_jsonl(stage / "mount_manifest.jsonl", [{k: row[k] for k in manifest_fields if k in row} for row in manifest])
        save_json(stage / "dlc_backlog.json", {
            key: {"count": group["count"], "items": [
                {"server_doc_id": row["server_doc_id"], "name": row["name"]} for row in group["items"]
            ]} for key, group in backlog.items()
        })
        save_json(stage / "mount_summary.json", summary)
        stage.rename(target)
    print(f"已导出 {len(docs)} 个档案、{len(assets)} 张核验图、{len(relations)} 条模板关系。")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--coding-root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    export(args.source.resolve(), args.target.resolve(), args.coding_root.resolve())


if __name__ == "__main__":
    main()
