#!/usr/bin/env python3
"""按 DLC 清单恢复本地参考图，校验固定版本的原图内容。"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen

PACK = Path(__file__).resolve().parent / "packs" / "scoped_ips_v1_2"
MAX_BYTES = 8_000_000


def restore(pack: Path, row: dict[str, str], check_only: bool) -> str:
    destination = (pack / row["pack_rel_path"]).resolve()
    if not destination.is_relative_to(pack / "images"):
        raise ValueError(f"原图路径越界 {row['pack_rel_path']}")
    digest = row["sha256"]
    if destination.is_file() and sha256(destination.read_bytes()).hexdigest() == digest:
        return ""
    if check_only:
        return "缺图或哈希不一致"
    if not row["image_url"].startswith("https://"):
        raise ValueError(f"图源必须使用 HTTPS {row['image_url']}")
    try:
        request = Request(row["image_url"], headers={
            "User-Agent": "Mozilla/5.0 (compatible; IP Flywheel reference curator)",
        })
        with urlopen(request, timeout=30) as response:
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES or sha256(data).hexdigest() != digest:
            return "上游文件与发布版本不同"
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as stage:
            staging = Path(stage.name)
        try:
            staging.write_bytes(data)
            staging.replace(destination)
        finally:
            staging.unlink(missing_ok=True)
        return ""
    except OSError as exc:
        return str(exc)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=PACK)
    parser.add_argument("--check", action="store_true", help="只校验本地文件")
    args = parser.parse_args()
    pack = args.pack.resolve()
    with (pack / "assets.jsonl").open(encoding="utf-8") as manifest:
        rows = [json.loads(line) for line in manifest if line.strip()]
    if len({row["pack_rel_path"] for row in rows}) != len(rows):
        raise ValueError("参考图清单含重复路径")
    with ThreadPoolExecutor(max_workers=6) as workers:
        errors = list(workers.map(lambda row: restore(pack, row, args.check), rows))
    failures = 0
    for row, error in zip(rows, errors, strict=True):
        if error:
            failures += 1
            print(f"{row['ip_doc_id']} {row['pack_rel_path']} {error}")
    print(f"已校验 {len(rows) - failures}/{len(rows)} 张 DLC 参考图")
    raise SystemExit(bool(failures))


if __name__ == "__main__":
    main()
