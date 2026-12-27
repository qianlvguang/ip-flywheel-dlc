# IP Flywheel DLC

## 2.0.5 当前发布（2.0 收官版）

本次 [名称碰撞审计、广度扩充与跨 IP 重定位包](packs/name_audit_and_expand_v2_0_5/README.md)（`name_audit_and_expand_v2_0_5`）作为 **2.0 收官版**，纯元数据发布（**0 张图片**）：
- **`assets.jsonl`**：净增 **`1,231` 条**目视复核候选原图（Assert 共入库 1,305 张；本包内移除 74 条视觉/URL 重复）；
- **`macros.jsonl`**：新增 **`6` 个核心主类**（`benetton`、`delorean`、`fc_twente`、`montreal_canadiens`、`mr_porter`、`rocky_horror_picture_show`）；
- **`asset_reassignments.jsonl`**：**`29` 条**跨 IP 重定位（含剔除复核回收 14 条，以及 `yamal`/`lionel_messi` → `adidas` ×7 / `fifa_world_cup` ×8）；
- **`asset_exclusions.jsonl`**：**`2,115` 条**剔除（含 Wave 1 名称碰撞清洗 257、`base` 无损去重 1,489、名人非人物误混 42、跨包视觉/响应式 URL 去重 327）；
- **`asset_status_overrides.jsonl`**：**`520` 条** P1 高误报降级（`match` → `auto_candidate`）。

请直接下载轻量 Release 附件（**请勿下载 GitHub 自动生成的 `Source code (zip)`**）：
- 本仓库 Release `v2.0.5` 附件 `dlc_name_audit_and_expand_v2_0_5_metadata.zip`（`269,527` 字节，SHA-256 `3541ebc8e750921b1dad49adc46f38e8bf08d57f055f45b9c318bf3e38bf7389`）；
- 私有 [Assert Release `v2.0.5`](https://github.com/qianlvguang/Assert/releases/tag/v2.0.5) 附件 `assert_name_audit_v2_0_5.zip`（1,305 张原图 + `plan.jsonl`，约 317.1 MiB）。

对应快照：
- Assert 快照：`0735512bc4afc212a7f679565b2be2bf01f2d38da0efee6352dda2192ea03f4b`（`34,727` 对象 / `50,585` 来源 / `0` 隔离）；
- `ip_flywheel` 活跃快照：`6aaaa32b4fb546d498945bc5f9194b60733ab1f08430e2166efb98435e4a22e2`（`16,245` 文档 / `1,792` 核心主类 / `34,026` 挂载 / `pending_visual_review: 5`）。

## 2.0.4 发布

本次 [tplv6 扩充包](packs/tplv6_expand_v2_0_4/README.md) 新增 **436 条**外置原图候选（全部为 `auto_candidate`，未获训练审批），覆盖 `tplv6` 点名薄弱 IP（`vetements` +105、`stoneisland` +88、`nebraska` +68、`ninewest` +65、`on_running` +61、`oregon` +24、`scott` +20、`sandmaennchen` +3、`shein_mark` +2；`panini_0325quanliang` 因反爬 +0）。

本包仅发布纯元数据（0 张图片）。请直接下载轻量 Release 附件：
- 本仓库 Release `v2.0.4` 附件 `dlc_tplv6_expand_v2_0_4_metadata.zip`（仅元数据包）；
- 私有 [Assert Release `v2.0.4`](https://github.com/qianlvguang/Assert/releases/tag/v2.0.4) 附件 `assert_tplv6_v2_0_4.zip`（436 张原图 + `plan.jsonl`，约 121.7 MiB）。
- **请勿下载 GitHub 自动生成的 `Source code (zip)`**（其仍包含 `v1.0–v2.0.1` 历史原图）。

同步与发布命令：
```bash
/Users/nitro/Documents/Coding/ip_flywheel/.venv/bin/python ../ip_flywheel/sync_dlc_release.py --pack tplv6_expand_v2_0_4 --assert-parent 318042bcb91c1a6ca7b0436725ffa258edc1a2fc2d980f10a6f7c9ee03c9695a
/Users/nitro/Documents/Coding/ip_flywheel/.venv/bin/python ../ip_flywheel/release_snapshot.py --activate
```

## 2.0.2 发布

本次 [审核修订](packs/brand_audit_v2_0_2/README.md) 排除 22 条、降级 3,299 条。[补图候选](packs/brand_candidates_v2_0_2/README.md) 新增 1,098 条，覆盖点名的 44 个档案中的 43 个。此前空缺的 8 个档案均有候选。Benchmade 的标志命中已有原件，未重复新增。[逐项缺口](packs/brand_candidates_v2_0_2/coverage.json) 按档案去重统计，含未审核候选。

新包仅发布元数据。原件通过私有 Assert 的 v2.0.2 Release 增量交付。先按附件计划导入，再将导入后的版本作为 `--assert-parent` 传给主库 `sync_dlc_release.py --pack brand_candidates_v2_0_2`。完成候选装配后，通过主库 `release_snapshot.py` 进行历史对比和激活。所有新增记录均为 `auto_candidate`，未获训练审批。

## 历史版本与迁移说明

> **线上 `Generation/` 与本地四仓对齐指挥书**：[docs/POD_LOCAL_MIGRATION_DIRECTIVE.md](docs/POD_LOCAL_MIGRATION_DIRECTIVE.md)（`Assert v2.0.0-vault` + `ip_flywheel v2.0.0-snapshot` + `Datawheel v3.0.0-sdk` + `Pod Generation/` 迁移与协同规范，含 Pod + Windows 双端全量资产盘点指令，1号女仆与线上运维以该文档为执行准绳）。

2.0.1 及以前的部分 DLC 在 `packs/<pack_id>/` 中同时包含**参考图与结构元数据**，在 [pack_order.json](pack_order.json) 登记依赖后，运行 `python3 build_catalog.py` 更新 `catalog.json`，旧包同步时须传入父版本。

下文描述旧包与历史集成方法。旧 checkout 的补丁与同级目录硬编码仅用于历史重放，新版不需要反复打补丁。

维护 IP Flywheel 的增量档案、参考图、模板关系和训练数据契约。基础图库的 L1 快照由原工程管理。

## 服务端档案包

[packs/server_docs_v1](packs/server_docs_v1) 包含 87 个增量档案、66 张已核验参考图、7,240 条分流记录及 585 条模板关系。资产通过 pack_rel_path 引用包内原图，可随包迁移。分流台账和待补队列保留实体标识与状态。服务器原始导出、规则正文及审核摘要留在本地来源目录。

将本仓库检出为 IP Flywheel 的同级目录 IP-Flywheel-DLC 后，在 IP Flywheel 运行 build_gallery.py 即可加载增量包。其他目录名、独立部署或测试库可用环境变量 IP_FLYWHEEL_DLC_PACK 直接指向 packs/server_docs_v1。

从基础库提交 c61e8c1 新检出时，先在基础库目录应用 [图库接入补丁](integration/ip_flywheel_gallery.patch)，再重建图库。

```bash
git apply --check ../IP-Flywheel-DLC/integration/ip_flywheel_gallery.patch
git apply ../IP-Flywheel-DLC/integration/ip_flywheel_gallery.patch
python3 build_gallery.py
```

## 更新与发布

1. 在本地增量包暂存区完成挂载、来源核验和像素验收。
2. 运行 `python3 export_server_docs.py <本地已核验包> <新输出目录>`。导出器核对资产哈希和挂载归属，写出可独立加载的包。
3. 比较新旧包的档案、资产、模板关系和待补队列，用 IP Flywheel 重新构建图库并核对差异。通过后提交 packs/ 中的对应包版本。保存对应的基础库提交以便复现。
4. 指定模板的 Caption 数据格式和验收口径见 [Caption 方案](template_caption_pipeline.md)。

## 宝可梦世代图鉴

[宝可梦索引](packs/pokemon_index_v1/index.json) 按全国图鉴编号对齐 1,025 个物种及现有服务端挂载，使用首次登场世代区分第一至第九世代。名称来源锁定到上游版本，简中、繁中、英文、日文及其他已提供的语种均可检索。18 条历史档案保留处置关系，其中 3 条是同身份名称别档，8 条是形态，4 条是图像表现方式，3 条属于人类角色或合集。

本地图鉴可校验 [官网参考图清单](packs/pokemon_index_v1/art_manifest.jsonl) 并缓存原图，公开仓库携带编号、来源、哈希与相对路径。安装图库接入补丁后，在主图库打开宝可梦实体，右侧详情直接显示世代、物种有图覆盖和多语言名称。主卡和详情的核验图片数按本地有效 L1 图与 DLC 图的哈希去重。用同级目录中的数据仓库依赖环境运行下列命令。

```bash
python3 fetch_pokemon_art.py
python3 build_pokemon_index.py --gallery-dir ../ip_flywheel/store/gallery
cd ../ip_flywheel
python3 build_gallery.py
```

重建名称和世代索引时，按 index.json 的 source.dataset_revision 取得所列 CSV，将 Git SHA 写入同目录的 revision 文件。用 build_pokemon_index.py 的 --source-dir 和 --docs 参数重新对齐服务端清单与本地档案。外部链接参考 [官方全国图鉴](https://www.pokemon.com/pokedex/)。

## DLC 1.2 名单内 IP 补图、简中化和角色卡

[名单和验收结果](packs/scoped_ips_v1_2/README.md) 覆盖 33 个点名实体和宝可梦。32 个实体达到至少 48 张核验图，Oster 达到 16 张。新增 406 张参考图，统一挂回主图库现有实体详情。[图库接入补丁](integration/ip_flywheel_gallery.patch) 同时加载 34 个实体的简中标题、角色名称对照和同身份别档关系。

1.2.1 补齐这批补图对应的 24 张角色卡，66 张独立角色图均可在对应角色档案中查看。已应用 1.2.0 图库补丁的部署可使用 [1.2.1 角色卡增量补丁](integration/gallery_v1_2_0_to_v1_2_1.patch)。

公开仓库中的资产清单保存了原图地址、来源页、尺寸和 SHA-256。准备本地素材后，从基础图库目录重建。已应用 1.1 图库补丁的部署可使用 [1.1 至 1.2 增量补丁](integration/gallery_v1_1_to_v1_2.patch)。

```bash
python3 fetch_scoped_ip_art.py
python3 fetch_scoped_ip_art.py --check
cd ../ip_flywheel
python3 build_gallery.py
```

独立部署可用 IP_FLYWHEEL_SCOPE_PACK 指向本包目录。已恢复的本地图片可随目录迁移。未缓存的参考图在图库重建时暂不计数。宝可梦图鉴依旧读取已准备的 1,025 条图鉴索引。

## DLC 1.3 影视、动漫与游戏补图（本地）

[1.3 验收清单](packs/media_depth_v1_3/README.md)覆盖 68 个已补到至少 48 张图的实体。本地新增 2,097 张可溯源参考图与 377 张角色卡。主图库影视、动漫与游戏岛的 48 图覆盖达到 123 / 265（46.4%）。完成原图缓存校验后重建主图库，实体卡与详情显示补图结果。

欧冠与 UCLA 校印的归属修正已纳入 1.3。发布时先同步私有主库中的档案和资产归属，再更新 DLC 模板映射并重建主图库。[1.3 发布记录](packs/media_depth_v1_3/README.md#随-13-发布的归属修正)

1.3 复核主图库达到 48 张核验图的 123 个影视、动漫和游戏模板，以及 Oster。角色名牌沿用主图库实体详情，展示主标题、英文、原文及可考别名。[角色名牌核验](packs/media_depth_v1_3/README.md#角色名牌核验)

[品牌参考图](packs/brand_visual_v1_3/README.md)分两批为 16 个品牌新增 238 张图，涵盖包装、产品外形、标志性细节与历史设计。独立部署可用 `IP_FLYWHEEL_BRAND_VISUAL_PACK` 指定该包。

```bash
python3 fetch_scoped_ip_art.py --pack packs/media_depth_v1_3 --check
python3 fetch_scoped_ip_art.py --pack packs/brand_visual_v1_3 --check
cd ../ip_flywheel
python3 build_gallery.py
```

## DLC 1.4 品牌实体视觉、零图清理与媒体阵营/符号锚点（知识与视觉侧）

- **离线随包原图（v1.4 起）**：为避免服务器外网访问受限，1.4 两套数据包共 **385 张（约 63 MB）** 审计通过的原图已随仓库直接附带在 `packs/*/images/` 中，检出即可离线校验并构建图库（1.2 / 1.3 影视动漫游戏原图已于 **1.6.2** 补传随包）。
- **结构修正补丁详述**：完整代码改动说明（`data.js` 资产分片、`submodule_type` 泛化、多包挂载顺序、拼图分组）见 [集成补丁与结构说明](integration/README.md)。
  - [品牌实体视觉包 v1.4](packs/brand_visual_v1_4/README.md)：18 个旗舰奢侈品/时尚/腕表品牌 **275 张**实物/馆藏参考图（44 MB，环境变量 `IP_FLYWHEEL_BRAND_VISUAL_V14_PACK`）。
  - [媒体视觉锚点包 v1.4](packs/media_anchors_v1_4/README.md)：7 个长尾/零图 IP 清理 + **28 个** `faction` / `symbol_element` 子条目，共 **110 张**参考图（19 MB，环境变量 `IP_FLYWHEEL_MEDIA_ANCHORS_V14_PACK`）。
  - [1.3 至 1.4 增量补丁](integration/gallery_v1_3_to_v1_4.patch)：将 `assets`（> 2,000 条时）分片写入 `shards/gallery_assets.js`，使 `data.js` 从 `9.98 MB` 降至 `6.66 MB`；并在 `_apply_ip_scope` 中保留 `faction` / `symbol_element` 子类型。

```bash
python3 fetch_scoped_ip_art.py --pack packs/brand_visual_v1_4 --check
python3 fetch_scoped_ip_art.py --pack packs/media_anchors_v1_4 --check
cd ../ip_flywheel
python3 build_gallery.py
```

## DLC 1.5 影视动漫游戏扩池与新增项目（知识与视觉侧）

- **离线随包原图**：[媒体扩池包 v1.5](packs/media_expand_v1_5/README.md) 共 **1,067 张（约 102 MB，单文件 `< 1.5 MB`）**视觉审计通过的参考图已随仓库直接附带在 `packs/media_expand_v1_5/images/` 中，离线可用。
- **新增与补厚范围**：
  - 新增 **58 个** `media_anime_game` 主条目（涵盖动漫、游戏、特摄与潮玩）及 **427 个**角色子条目；
  - 补厚 **33 个**既有薄弱媒体 IP 与 `marvel__shield_hydra` 尾项。
- **增量补丁**：[1.4 至 1.5 增量补丁](integration/gallery_v1_4_to_v1_5.patch)（结构说明见 [integration/README.md](integration/README.md)）。

```bash
python3 fetch_scoped_ip_art.py --pack packs/media_expand_v1_5 --check
cd ../ip_flywheel
python3 build_gallery.py
```

## DLC 1.6 重点模板补厚、头部大动漫深度扩容与扩池（知识与视觉侧）

- **离线随包原图**：[媒体扩池包 v1.6](packs/media_expand_v1_6/README.md) 共 **2,185 张（约 192 MB，单文件 `< 1.5 MB`）**视觉审计通过的参考图已随仓库直接附带在 `packs/media_expand_v1_6/images/` 中，离线可用。
- **重点补厚与扩池范围**：
  - 重点补厚点名未满 48 图的重点模板（`megaman` +49、`junjiito` +42、`scoobydoo` +26、`kirby` +15、`spirit` +7、`pinkpanther` +11、`monsterhigh` +11、`monchhichi` +10、`thebadguys` +9、`thomasandfriends` +1）；
  - **16 个头部大动漫深度扩容**：`naruto`（+189）、`jojos_bizarre_adventure`（+110）、`demon_slayer`（+98）、`digimon`（+98）、`attack_on_titan`（+97）、`jujutsukaisen`（+91）、`hunter_x_hunter`（+77）、`my_hero_academia`（+76）、`gintama`（+75）、`fullmetal_alchemist`（+52）、`sailor_moon`（+50）、`frieren`（+49）、`inuyasha`（+45）、`chainsawman`（+39）、`spy_x_family`（+16）、`evangelion`（+4）；
  - 同步拉升全库薄弱影视/动漫/游戏模板，并新增 **1,256 个**角色子条目。
- **增量补丁**：[1.5 至 1.6 增量补丁](integration/gallery_v1_5_to_v1_6.patch)（结构说明见 [integration/README.md](integration/README.md)）。

```bash
python3 fetch_scoped_ip_art.py --pack packs/media_expand_v1_6 --check
cd ../ip_flywheel
python3 build_gallery.py
```

## DLC 1.6.1 八大重点薄弱模板专项补厚（知识与视觉侧）

- **离线随包原图**：[媒体补厚包 v1.6.1](packs/media_expand_v1_6_1/README.md) 共 **331 张（约 39 MB，单文件 `< 1.5 MB`）**视觉审计通过的参考图已随仓库直接附带在 `packs/media_expand_v1_6_1/images/` 中，离线可用。
- **专项补厚明细**：`scoobydoo`（+93）、`spirit`（+63）、`monsterhigh`（+62）、`thebadguys`（+35）、`stealabrainrot`（+34）、`minions`（+20）、`monchhichi`（+16）、`pinkpanther`（+8）。
- **增量补丁**：[1.6.0 至 1.6.1 增量补丁](integration/gallery_v1_6_0_to_v1_6_1.patch)（结构说明见 [integration/README.md](integration/README.md)）。

```bash
python3 fetch_scoped_ip_art.py --pack packs/media_expand_v1_6_1 --check
cd ../ip_flywheel
python3 build_gallery.py
```

## DLC 1.6.2 历史全量原图离线随包补传（v1.0–v1.3 + L1 基础原图）

- **补传范围**：将 v1.4 之前所有未随仓库上传的真实原图（不含 `1.4–1.6.1` 已上传原图，0 缩略图）全部随 `IP-Flywheel-DLC` 离线附带：
  - `packs/pokemon_index_v1/art_cache/`：**1,025 张**宝可梦官方原图（`126.6 MB`）
  - `packs/scoped_ips_v1_2/images/`：**406 张**（`66.9 MB`）
  - `packs/media_depth_v1_3/images/`：**2,097 张**（`425.0 MB`）
  - `packs/brand_visual_v1_3/images/`：**238 张**（`46.0 MB`）
  - `packs/l1_originals_v1_6_2/`：**6,573 张** L1 `Assert`（2,123）+ `Datawheel`（4,450）原图（`477.4 MB`）
- **合计补传**：**10,339 张真实原图（约 1.14 GB）**，100% SHA-256 校验通过。

## DLC 1.6.3 L1 Crawled 全量原图离线随包补传（ip_flywheel/store/crawled）

- **补传范围**：将 `ip_flywheel/store/assets.jsonl` 中来自 `ip_flywheel/store/crawled/` 的全部 **7,830 张真实原图（约 813.53 MB，0 缩略图、100% SHA-256 校验通过）** 随 [packs/l1_crawled_originals_v1_6_3/](packs/l1_crawled_originals_v1_6_3/README.md) 离线附带，保留原始子树结构（`sch_official_roster_20261201`、`character_breadth`、`wave_b1_ensemble_games_20261201`、`wave_b2_mihoyo_gacha_20261201`、`wave_b3_gacha_classic_20261201`、`wave_b4_new_games_20261201`、`wave_c1_long_anime_20261202`、`wave_c2_classic_anime_gt_20261202`、`wave_d1_ghibli_sanrio_mario_20261202`、`wave_d2_marvel_dc_20261202`、`sch_phase1_character_depth_20261201`、`sch_official_gap_fill_20261201`、`media_catalog`、`disney_works` 等 65 个子目录）。
- **全量覆盖**：与 `v1.6.2`（`l1_originals_v1_6_2`，6,573 张）合并后，`ip_flywheel/store/assets.jsonl` 全部 **14,403 张** L1 原图已 100% 离线随仓交付。

## DLC 1.7.3 51 评测模板对应实体与十大体育/足球联盟客观图扩充

- **离线随包原图**：[51 模板及体育联盟扩充包 v1.7.3](packs/eval_51_expand_v1_7_3/README.md) 共 **2,518 张（单文件 `< 1.5 MB`）**参考图已随仓库直接附带在 `packs/eval_51_expand_v1_7_3/images/` 中，离线可用。
- **扩充口径**：
  - 线上 51 个评测模板对应的 44 个实体中，30 个薄弱 IP 全部补齐（24 个常规/动漫游戏/NHL 达 `>= 100` 张唯一 `match` 图，6 个品牌/人物/高校 `junjiito`、`oster`、`wwe_wrestle`、`taylorswift`、`abba`、`ucl_wenzi` 达 `>= 64` 张）；
  - 同步补厚 **10 大体育与足球联盟**（`league_nfl`、`league_mlb`、`nba`、`premier_league`、`league_la_liga`、`league_ligue_1`、`league_serie_a`、`league_bundesliga`、`uefa_champions_league`、`fifa_world_cup`），按已有球队子档精准挂载，全部达 `>= 100` 张。
- **入库与同步**：
  ```bash
  python3 build_catalog.py
  /Users/nitro/Documents/Coding/ip_flywheel/.venv/bin/python ../ip_flywheel/sync_dlc_release.py --pack eval_51_expand_v1_7_3 --assert-parent d4654fc140bae4c401f6cd52604bb1a60c457cfcac67fa336b94899b453628c9 --activate
  ```

## DLC 2.0.0 第一波大更新（名人/乐队 + NCAA 校队/足协 + 薄弱影视动漫游戏）

- **离线随包原图**：[Wave 1 扩充包 v2.0.0](packs/wave1_expand_v2_0_0/README.md) 共 **3,225 张（单文件 `< 1.5 MB`）**参考图已随仓库直接附带在 `packs/wave1_expand_v2_0_0/images/` 中，离线可用。
- **覆盖范围**：80 个薄弱启用模板主档（31 名人/乐队/艺术家 + 25 NCAA 校队/足协/奥运 + 24 薄弱影视动漫游戏）。
- **入库与同步**：
  ```bash
  python3 build_catalog.py
  /Users/nitro/Documents/Coding/ip_flywheel/.venv/bin/python ../ip_flywheel/sync_dlc_release.py --pack wave1_expand_v2_0_0 --assert-parent 345a626e9bb60303675667afdc376676aa0f70a6b8831ef566dabb9a96d70eea --activate
  ```

## DLC 2.0.1 第二波大更新（138 个 `brand_trademark` 品牌主攻）

- **离线随包原图**：[品牌扩充包 v2.0.1](packs/brand_expand_v2_0_1/README.md) 共 **3,321 张（单文件 `< 1.5 MB`）**参考图已随仓库直接附带在 `packs/brand_expand_v2_0_1/images/` 中，离线可用。
- **覆盖范围**：对 138 个薄弱 `brand_trademark` 模板主档进行多赛道补图（115 个品牌获得净增参考图）。
- **入库与同步**：
  ```bash
  python3 build_catalog.py
  /Users/nitro/Documents/Coding/ip_flywheel/.venv/bin/python ../ip_flywheel/sync_dlc_release.py --pack brand_expand_v2_0_1 --assert-parent 81e1eaadd0da0b8cb9bced3615d2d800b1e6a6a6a31f056414c12b74ed12ff2c --activate
  ```
