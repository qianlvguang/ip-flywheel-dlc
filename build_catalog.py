"""为已审核的增量目录建立元数据目录。可选输出离线纯元数据包。"""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parent
KINDS = {
    "server": ["dlc_docs.jsonl", "dlc_assets.jsonl", "tpl_to_ip_map.jsonl", "mount_manifest.jsonl",
               "mount_summary.json", "dlc_backlog.json"],
    "index": ["index.json", "art_manifest.jsonl"],
    "scope": ["scope.json", "assets.jsonl", "macros.jsonl", "characters.jsonl", "names.jsonl",
              "identity_aliases.jsonl", "asset_reassignments.jsonl", "asset_exclusions.jsonl",
              "asset_status_overrides.jsonl", "doc_exclusions.jsonl"],
    "mirror": ["manifest.jsonl"],
}


def build(root, registry, output):
    packs = []
    seen = set()
    for entry in registry:
        name, kind = entry["id"], entry["kind"]
        if not re.fullmatch("[a-z0-9_]+", name) or name in seen:
            raise ValueError(name)
        if not set(entry.get("requires", [])) <= seen:
            raise ValueError(f"{name} 请将依赖包排在前面")
        seen.add(name)
        files = {}
        for index, filename in enumerate(KINDS[kind]):
            path = root / "packs" / name / filename
            if not path.resolve().is_relative_to(root.resolve()):
                raise ValueError(name)
            if not path.exists() and kind == "scope" and index >= 2:
                continue
            files[filename] = hashlib.sha256(path.read_bytes()).hexdigest()
            if output != root and kind != "mirror":
                dst = output / "packs" / name / filename
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dst)
        if kind != "mirror" or output == root:
            packs.append({**entry, "files": files})
    (output / "catalog.json").write_text(json.dumps(
        {"schema": "flywheel.dlc.v1", "packs": packs}, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=BASE)
    args = parser.parse_args()
    dest = args.output.resolve()
    if dest != BASE:
        dest.mkdir(parents=True, exist_ok=False)
    build(BASE, json.loads((BASE / "pack_order.json").read_text()), dest)
