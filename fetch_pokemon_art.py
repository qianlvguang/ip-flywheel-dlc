#!/usr/bin/env python3
"""恢复本地宝可梦图鉴缓存并校验发布清单中的原图哈希。"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
from urllib.request import Request, urlopen
import time

from PIL import Image

from build_pokemon_index import OFFICIAL_ART, PACK, read_jsonl


def recover(cache: Path, row: dict) -> tuple[int, str]:
    number = row["dex_number"]
    url = f"{OFFICIAL_ART}{number:03d}.png"
    filename = f"{number:04d}.png"
    if row["source_url"] != url or row["pack_rel_path"] != f"art_cache/{filename}":
        raise ValueError(f"原图来源或包路径与图鉴编号不一致 {number}")
    path = cache / filename
    if path.is_file() and sha256(path.read_bytes()).hexdigest() == row["sha256"]:
        return number, ""
    failure = ""
    for retry in range(3):
        try:
            request = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "image/png"})
            with urlopen(request, timeout=16) as response:
                data = response.read(3_000_001)
            if sha256(data).hexdigest() != row["sha256"]:
                return number, "官网素材与当前版本的登记哈希不同"
            with Image.open(BytesIO(data)) as image:
                image.load()
                if image.format != "PNG" or image.size != (row["width"], row["height"]):
                    return number, "图像格式或尺寸不一致"
            stage = path.with_name(f".{path.name}.{os.getpid()}.tmp")
            stage.write_bytes(data)
            stage.replace(path)
            return number, ""
        except (OSError, ValueError) as exc:
            failure = str(exc)
            time.sleep((retry + 1) * 0.4)
    return number, failure


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=PACK)
    args = parser.parse_args()
    records = read_jsonl(args.pack / "art_manifest.jsonl")
    if len({row["dex_number"] for row in records}) != len(records):
        raise ValueError("图鉴原图清单出现重复编号")
    cache = args.pack / "art_cache"
    cache.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as workers:
        results = list(workers.map(lambda row: recover(cache, row), records))
    failures = [(number, reason) for number, reason in results if reason]
    print(f"已校验 {len(records) - len(failures)}/{len(records)} 张宝可梦本地图")
    for number, reason in failures:
        print(f"#{number:04d} {reason}")
    raise SystemExit(bool(failures))


if __name__ == "__main__":
    main()
