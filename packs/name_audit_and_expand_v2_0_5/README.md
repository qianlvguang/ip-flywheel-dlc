# name_audit_and_expand_v2_0_5 (v2.0.5 Pure-Metadata DLC Pack — Final 2.0 Release)

- **Pack ID**: `name_audit_and_expand_v2_0_5`
- **Version**: `2.0.5` (Final 2.0 release)
- **Mode**: Pure metadata only (**0 image files** inside `IP-Flywheel-DLC`; all binaries live in `Assert/vault` under Option A).
- **Bundled Engine Overlay**: `engine_updates/v2.0.5/` (9 `ip_flywheel` files + standalone `apply_v2_0_5.py` upgrader so online `v2.0.4` environments can upgrade to `v2.0.5` using only the two public `v2.0.5` Release zips without pulling the private `ip-flywheel` repo).
- **One-command Upgrade**: `python3 -B engine_updates/v2.0.5/apply_v2_0_5.py --coding-root <CODING_ROOT> --assert-zip <assert_name_audit_v2_0_5.zip> --activate`
- **Parent Snapshot**: `d39974a74ed09579c8a93ada941eea8f5906a49faa3c21e0e249f6e872a621a3` (`v2.0.4`)
- **Final Assert Vault Snapshot**: `0735512bc4afc212a7f679565b2be2bf01f2d38da0efee6352dda2192ea03f4b` (`objects=34,727`, `sources=50,585`, `quarantine=0`)
- **Final Active `ip_flywheel` Snapshot**: `6aaaa32b4fb546d498945bc5f9194b60733ab1f08430e2166efb98435e4a22e2`

## Summary Statistics

- `assets.jsonl`: **`1,231`** added candidate images (1,305 ingested minus 74 same-pack visual/URL duplicates removed directly).
- `macros.jsonl`: **`6`** new core macro classes (`benetton`, `delorean`, `fc_twente`, `montreal_canadiens`, `mr_porter`, `rocky_horror_picture_show`).
- `asset_reassignments.jsonl`: **`29`** cross-IP reroutes (14 exclusion-triage rescues + 15 soccer balls rerouted from `yamal`/`lionel_messi` → `adidas` ×7 / `fifa_world_cup` ×8).
- `asset_exclusions.jsonl`: **`2,115`** exclusions (257 Wave 1 name-collision cleanup + 1,489 lossless `base` dedup + 42 celebrity non-person bursts + 327 cross-pack visual/URL-stem dedup).
- `asset_status_overrides.jsonl`: **`520`** high-error P1 downgrades (`match` → `auto_candidate`).
- `scope.json`: **`89`** entities.
