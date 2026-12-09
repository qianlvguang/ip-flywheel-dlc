# L1 Crawled Originals Backfill Pack v1.6.3 (`l1_crawled_originals_v1_6_3`)

将 `ip_flywheel` L1 基础库 `store/assets.jsonl` 中来自 `ip_flywheel/store/crawled/` 的全部 **7,830 张**原始原图（约 **813.53 MB**，0 缩略图、0 重编码、100% SHA-256 校验通过）离线随包上传。

## 目录结构与映射

- 原图按 `ip_flywheel/store/crawled/<subpath>` 原始子树结构无损存放于 `images/<subpath>`（共 65 个子目录，涵盖 `sch_official_roster_20261201`、`character_breadth`、`wave_b1_ensemble_games_20261201`、`wave_b2_mihoyo_gacha_20261201`、`wave_b3_gacha_classic_20261201`、`wave_b4_new_games_20261201`、`wave_c1_long_anime_20261202`、`wave_c2_classic_anime_gt_20261202`、`wave_d1_ghibli_sanrio_mario_20261202`、`wave_d2_marvel_dc_20261202`、`sch_phase1_character_depth_20261201`、`sch_official_gap_fill_20261201`、`media_catalog`、`disney_works` 等）。
- [manifest.jsonl](manifest.jsonl)（7,830 行）记录每张原图的 `asset_id`、`mounted_doc_id`、`category_type`、`source_repo`、`verify_status`、`orig_rel_path`、`sha256`、`pack_rel_path`、`bytes`、`ext` 映射关系。
- 与 `v1.6.2` 的 [l1_originals_v1_6_2](../l1_originals_v1_6_2/README.md)（6,573 张 `Assert` + `Datawheel` 原图）合并后，`ip_flywheel/store/assets.jsonl` 全部 **14,403 张** L1 原图已 100% 离线随仓交付。
