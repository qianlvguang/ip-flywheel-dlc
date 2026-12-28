#!/usr/bin/env python3
"""Apply IP-Flywheel v2.0.5 (engine overlay + DLC metadata + Assert originals) onto a v2.0.4 setup.

Works standalone from either:
  - an extracted `dlc_name_audit_and_expand_v2_0_5_metadata.zip`, or
  - `IP-Flywheel-DLC/engine_updates/v2.0.5/apply_v2_0_5.py`.

Uses Python 3.10+ stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.tmp.{os.getpid()}")
    shutil.copyfile(src, tmp)
    os.replace(tmp, dst)


def validate_zip_safe(zf: zipfile.ZipFile) -> None:
    for info in zf.infolist():
        name = info.filename
        if name.startswith("/") or name.startswith("\\") or ".." in Path(name).parts:
            raise ValueError(f"Refusing unsafe zip member path: {name}")


def _verify_assert_zip(zip_path: Path, expected_sha256: str) -> tuple[str, int]:
    if not zip_path.is_file():
        raise FileNotFoundError(f"Missing Assert zip: {zip_path}")
    actual_sha = file_sha256(zip_path)
    if expected_sha256 and actual_sha != expected_sha256:
        raise ValueError(f"Assert zip SHA-256 mismatch: {actual_sha} != {expected_sha256}")
    with zipfile.ZipFile(zip_path) as zf:
        validate_zip_safe(zf)
        names = set(zf.namelist())
        if "plan.jsonl" not in names:
            raise ValueError("Assert zip missing plan.jsonl")
        rows = [json.loads(line) for line in zf.read("plan.jsonl").decode("utf-8").splitlines() if line.strip()]
        if not rows:
            raise ValueError("Assert zip plan.jsonl is empty")
        for idx, r in enumerate(rows):
            if r.get("role") != "dlc":
                raise ValueError(f"plan.jsonl row {idx} must have role='dlc', got {r.get('role')!r}")
            rel = str(r.get("path") or "")
            if rel not in names:
                raise ValueError(f"plan.jsonl row {idx} references missing file in zip: {rel}")
    return actual_sha, len(rows)


def _auto_detect_baseline(runtime: Path) -> tuple[Path, str]:
    cur_path = runtime / "current.json"
    if not cur_path.is_file():
        raise FileNotFoundError(f"Missing {cur_path}; pass --previous-snapshot and --assert-parent explicitly")
    cur = json.loads(cur_path.read_text(encoding="utf-8"))
    snap_id = cur["id"]
    prev_snap = runtime / snap_id
    lock_path = prev_snap / "knowledge.lock.json"
    if not lock_path.is_file():
        raise FileNotFoundError(f"Missing {lock_path}")
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    return prev_snap, lock["asset_snapshot"]


def _run(cmd: list[str], *, env: dict[str, str] | None = None) -> str:
    res = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(cmd)}\n{res.stderr or res.stdout}")
    return res.stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coding-root", type=Path, default=None, help="Parent dir containing ip_flywheel, IP-Flywheel-DLC, Assert")
    parser.add_argument("--flywheel-root", type=Path, default=None)
    parser.add_argument("--dlc-root", type=Path, default=None)
    parser.add_argument("--assert-root", type=Path, default=None)
    parser.add_argument("--vault", type=Path, default=None)
    parser.add_argument("--runtime", type=Path, default=None)
    parser.add_argument("--assert-zip", type=Path, default=None)
    parser.add_argument("--expected-assert-zip-sha256", default=None, help="Override expected zip SHA-256 (empty to skip)")
    parser.add_argument("--assert-parent", default=None)
    parser.add_argument("--previous-snapshot", type=Path, default=None)
    parser.add_argument("--flywheel-python", default=None)
    parser.add_argument("--assert-python", default=None)
    parser.add_argument("--skip-assert-ingest", action="store_true")
    parser.add_argument("--activate", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    overlay_dir = Path(__file__).resolve().parent
    bundle_root = overlay_dir.parents[1]
    manifest_path = overlay_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing overlay manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pack_id = manifest["pack_id"]

    coding_root = (args.coding_root or bundle_root.parent).resolve()
    flywheel_root = (args.flywheel_root or (coding_root / "ip_flywheel")).resolve()
    dlc_root = (args.dlc_root or (coding_root / "IP-Flywheel-DLC")).resolve()
    assert_root = (args.assert_root or (coding_root / "Assert")).resolve()
    vault = Path(os.environ.get("ASSERT_VAULT", "")).resolve() if (args.vault is None and os.environ.get("ASSERT_VAULT")) else (args.vault or (assert_root / "vault")).resolve()
    runtime = Path(os.environ.get("IP_FLYWHEEL_RUNTIME", "")).resolve() if (args.runtime is None and os.environ.get("IP_FLYWHEEL_RUNTIME")) else (args.runtime or (flywheel_root / "runtime")).resolve()

    fw_venv_py = flywheel_root / ".venv" / "bin" / "python"
    assert_venv_py = assert_root / ".venv" / "bin" / "python"
    flywheel_python = args.flywheel_python or (str(fw_venv_py) if fw_venv_py.is_file() else sys.executable)
    assert_python = args.assert_python or (str(assert_venv_py) if assert_venv_py.is_file() else flywheel_python)

    # 1. Verify bundled engine files
    files_root = overlay_dir / "files"
    engine_entries: list[dict[str, str]] = manifest["engine_files"]
    for entry in engine_entries:
        src = files_root / entry["rel_path"]
        if not src.is_file():
            raise FileNotFoundError(f"Missing bundled engine file: {src}")
        if file_sha256(src) != entry["sha256"]:
            raise ValueError(f"Bundled engine file checksum mismatch: {entry['rel_path']}")

    # 2. Verify bundled DLC metadata
    cat_src = bundle_root / "catalog.json"
    order_src = bundle_root / "pack_order.json"
    pack_src = bundle_root / "packs" / pack_id
    if not cat_src.is_file() or not order_src.is_file() or not pack_src.is_dir():
        raise FileNotFoundError(f"Incomplete DLC metadata bundle at {bundle_root}")
    catalog = json.loads(cat_src.read_text(encoding="utf-8"))
    pack_meta = next((p for p in catalog.get("packs", []) if p.get("id") == pack_id), None)
    if not pack_meta:
        raise ValueError(f"Pack {pack_id} not found in {cat_src}")
    for fname, expected_sha in pack_meta.get("files", {}).items():
        fpath = pack_src / fname
        if not fpath.is_file() or file_sha256(fpath) != expected_sha:
            raise ValueError(f"Pack metadata checksum mismatch: {pack_id}/{fname}")

    # 3. Resolve baseline snapshot & parent vault
    if args.previous_snapshot is None or args.assert_parent is None:
        det_prev, det_parent = _auto_detect_baseline(runtime)
        previous_snapshot = (args.previous_snapshot or det_prev).resolve()
        assert_parent = args.assert_parent or det_parent
    else:
        previous_snapshot = args.previous_snapshot.resolve()
        assert_parent = args.assert_parent

    if not (previous_snapshot / "knowledge.lock.json").is_file():
        raise FileNotFoundError(f"Missing previous knowledge.lock.json in {previous_snapshot}")

    # 4. Verify Assert zip if ingesting
    assert_zip_sha = ""
    plan_row_count = 0
    if not args.skip_assert_ingest:
        if args.assert_zip is None:
            raise ValueError("Provide --assert-zip <assert_name_audit_v2_0_5.zip> or pass --skip-assert-ingest")
        expected_zip_sha = manifest["expected_assert_zip_sha256"] if args.expected_assert_zip_sha256 is None else args.expected_assert_zip_sha256
        assert_zip_sha, plan_row_count = _verify_assert_zip(args.assert_zip.resolve(), expected_zip_sha)

    if args.dry_run:
        print(json.dumps({
            "schema": "flywheel.apply_v2_0_5.v1",
            "dry_run": True,
            "bundle_root": str(bundle_root),
            "flywheel_root": str(flywheel_root),
            "dlc_root": str(dlc_root),
            "assert_root": str(assert_root),
            "vault": str(vault),
            "runtime": str(runtime),
            "previous_snapshot": str(previous_snapshot),
            "assert_parent": assert_parent,
            "engine_files_verified": len(engine_entries),
            "assert_zip_sha256": assert_zip_sha,
            "plan_rows": plan_row_count,
        }, ensure_ascii=False, indent=2))
        return

    # 5. Copy DLC metadata into dlc_root (if running from an extracted zip dir)
    if bundle_root.resolve() != dlc_root.resolve():
        dlc_pack_dst = dlc_root / "packs" / pack_id
        for p in sorted(pack_src.rglob("*")):
            if p.is_file():
                atomic_copy(p, dlc_pack_dst / p.relative_to(pack_src))
        dlc_overlay_dst = dlc_root / "engine_updates" / manifest["release_tag"]
        for p in sorted(overlay_dir.rglob("*")):
            if p.is_file():
                atomic_copy(p, dlc_overlay_dst / p.relative_to(overlay_dir))
        atomic_copy(cat_src, dlc_root / "catalog.json")
        atomic_copy(order_src, dlc_root / "pack_order.json")

    # 6. Apply ip_flywheel engine overlay (with pre-upgrade backup)
    backup_dir = flywheel_root / ".backup_pre_v2_0_5"
    for entry in engine_entries:
        rel = entry["rel_path"]
        src = files_root / rel
        dst = flywheel_root / rel
        bkp = backup_dir / rel
        if dst.is_file() and not bkp.exists():
            atomic_copy(dst, bkp)
        atomic_copy(src, dst)
        if file_sha256(dst) != entry["sha256"]:
            raise ValueError(f"Post-write checksum mismatch for {dst}")

    # 7. Ingest Assert originals (idempotent if expected v2.0.5 snapshot already verifies)
    vault_script = assert_root / "scripts" / "asset_vault.py"
    env = {**os.environ, "IP_FLYWHEEL_RUNTIME": str(runtime), "ASSERT_VAULT": str(vault)}
    expected_v205_vault = manifest["expected_v2_0_5_vault_id"]
    if args.skip_assert_ingest:
        assert_version = assert_parent
        _run([assert_python, "-B", str(vault_script), "--vault", str(vault), "verify", assert_version], env=env)
    elif (vault / "snapshots" / expected_v205_vault).is_dir():
        _run([assert_python, "-B", str(vault_script), "--vault", str(vault), "verify", expected_v205_vault], env=env)
        assert_version = expected_v205_vault
    else:
        with tempfile.TemporaryDirectory(prefix="assert_v205_") as tmp_s:
            tmp_dir = Path(tmp_s)
            with zipfile.ZipFile(args.assert_zip.resolve()) as zf:
                validate_zip_safe(zf)
                zf.extractall(tmp_dir)
            ingest_out = _run([
                assert_python, "-B", str(vault_script),
                "--vault", str(vault),
                "ingest",
                "--plan", str(tmp_dir / "plan.jsonl"),
                "--root", str(tmp_dir),
                "--parent", assert_parent,
            ], env=env)
            assert_version = json.loads(ingest_out.strip().splitlines()[-1])["id"]
        _run([assert_python, "-B", str(vault_script), "--vault", str(vault), "verify", assert_version], env=env)

    # 8. Build & optionally activate ip_flywheel v2.0.5 snapshot
    rel_cmd = [
        flywheel_python, "-B", str(flywheel_root / "release_snapshot.py"),
        "--assert-version", assert_version,
        "--vault", str(vault),
        "--base", str(flywheel_root / "dist" / "base_v1"),
        "--catalog", str(dlc_root / "catalog.json"),
        "--runtime", str(runtime),
        "--previous", str(previous_snapshot),
    ]
    if args.activate:
        rel_cmd.append("--activate")
    rel_out = _run(rel_cmd, env=env)
    rel_res = json.loads(rel_out.strip().splitlines()[-1])

    result: dict[str, Any] = {
        "schema": "flywheel.apply_v2_0_5.v1",
        "assert_version": assert_version,
        "snapshot_id": rel_res["snapshot_id"],
        "activated": bool(rel_res.get("activated")),
        "engine_files_updated": len(engine_entries),
        "matches_expected_vault_id": assert_version == expected_v205_vault,
        "matches_expected_snapshot_id": rel_res["snapshot_id"] == manifest["expected_v2_0_5_snapshot_id"],
        "release_check": rel_res.get("release_check", {}),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
