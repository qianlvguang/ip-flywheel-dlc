# 线上 Generation/ 与本地四仓架构对齐及迁移指挥书

> **生效日期**：2026-12-14  
> **指挥仓**：`IP-Flywheel-DLC` (`v1.7.0-catalog`)  
> **适用对象**：1号女仆（Windows 本地 + Pod `Generation/` 运维与数据管线执行侧）、主控端四仓维护者  
> **回应文档**：《IP Flywheel 架构汇报与本地化规划》（2026-12-13）

---

## 0. 总控结论与架构取舍（一页速览）

### 保留并确认的 4 项正确方向

1. **线上 `Generation/` 彻底瘦身**：剥离 `lagrange-*`、`knowledgePresentation`、`console.sh`、`*.zip`，只留「原图资产只读视图 + 生图计算服务与产物池」。
2. **文本资产彻底下沉线下**：模板 `text/`、`manifests/`、`INDEX.jsonl`、文档全部下沉本地归档与核对。
3. **`outcome/` 产物留在线上**：134,760 张生成产物（40–80 GB）留在线上，只同步索引与元数据到本地。
4. **线上参考图按实体 `doc_id` 分类绑定**：终结靠文件名/目录名猜实体的现状。

### 必须立即纠偏的 5 项架构分歧

1号女仆的汇报基于旧 `store/` 合并模式起草，但主控端四仓已于 2026-12-13 升级为**不可变快照 + 内容寻址架构**，以下 5 点必须立即对齐：

1. **真相源翻转**：物理原图唯一真相源为私有 `Assert` (`v2.0.0-vault`)；实体/挂载/模板关系唯一真相源为 `ip_flywheel` (`v2.0.0-snapshot`)；跨端增量交付唯一入口为 `IP-Flywheel-DLC` (`v1.7.0-catalog`)。**线上 `Generation/assert/` 只能是下游单向导出的只读投影视图，严禁反向当回写源，也严禁继续手写 `merge_dlc_*.py` 或直接改写 `store/assets.jsonl` / `store/docs.jsonl`**。
2. **内容寻址 vs 实体目录解耦**：`Assert` 底层按 SHA-256 存原字节（`assert://objects/sha256/<ab>/<cd>/<sha>.<ext>`，0400 只读），同图可挂多实体/多版本且转挂/纠错不搬文件；线上 `Generation/assert/ip/<doc_id>/` 与 `template/<slug>/` 是由冻结快照**单向投影导出**的消费视图（附 `projection.lock.json`）。
3. **补齐缺失的 `Datawheel` (`v3.0.0-sdk`) 核心位**：不能把 `imageProducer`（Qwen-Image-2.1）当孤立脚本。确立「**本地/CPU `Datawheel`（确定性贴图、Alpha 掩模 0~1000 `[ymin, xmin, ymax, xmax]` BBox 真值、可印区质检、Split 泛化隔离）** + **线上/GPU `Generation/producer/`（Qwen-Image-2.1 空白商品底图生成、冻结图案区背景/光照编辑、难例变体）**」双引擎分工，严格遵守 `Datawheel/docs/QWEN_IMAGE_2_1_PIPELINE.md` 的「模型只做底图/光照/场景，图案真值走确定性合成」铁律。
4. **禁止跨仓软链接与散落素材目录**：`Assert/scripts/asset_vault.py` 明确禁止 symlink；Windows 上大卷放在 `C:\NotebookData\ipflywheel\`，通过 `--vault`、`--base`、`--catalog`、`IP_FLYWHEEL_RUNTIME` 显式参数/环境变量接入，不建跨仓软链。线上 `imageProducer/{assets,assets_ip,assets_raster}` 须先做 SHA-256 盘点并逐步收归 `Assert` 投影。
5. **生成产物与准入红线**：`outcome/`（134,760 张）与 `caption_cpt_image.jsonl`（134,748 行）属 L3 合成衍生品，**严禁冒充实拍或标准参考图写入 `store/assets.jsonl`**；且一切进入线上生图参考或训练的图片必须通过 `ip_flywheel/admission.py` 准入与撤回门禁（剔除 `pending_visual_review`、`discarded`、`sealed`、`blocked` 及 `verify_templete` 2,641 密封评测键）。

---

## 1. 当前权威基线与四仓 + Pod 职责矩阵

| 组件 | 版本 / 提交 | 当前权威快照与规模 | 核心职责与入口 |
|---|---|---|---|
| **Assert** | `v2.0.0-vault` (`fbbfbda`) | 快照 `d4654fc140bae4c401f6cd52604bb1a60c457cfcac67fa336b94899b453628c9`（22,832 唯一对象 / 38,688 来源路径 / 2,397,549,595 字节） | 唯一物理原图与来源仓。入口：`scripts/asset_vault.py` (`ingest` / `verify` / `export`) |
| **ip_flywheel** | `v2.0.0-snapshot` (`34166561`) | 快照 `93799896045fdf71720d80300d73f4f13e5948c7fac82ecd7aeb74dffe5a6b94`（16,019 档 = 5,072 主档 + 10,947 子档；22,203 挂载 = 21,080 `match` + 1,026 待审 + 91 丢弃 + 6 转挂；21,151 唯一图；459 可印底板；352 模板族 [343 启用且全部已有 `mapped_doc_id`，9 隔离]；3,679 去重规范模板关系） | 唯一本体、实体 ID 裁决、L2 模板绑定、不可变快照装配、画廊与准入/撤回门禁。入口：`sync_dlc_release.py`、`resolve_snapshot.py`、`run_iter.py`、`admission.py`、`build_run_lock.py` |
| **Datawheel** | `v3.0.0-sdk` (`9f0a5d0`) | `datawheel-render` wheel（`engine/compositor.py`、`engine/coords.py`） | 确定性渲染 SDK、可印底板质检（`tools/build_substrate_quality.py`）、Qwen-Image-2.1 混合编辑质检门禁（`tools/qwen_image_ops.py`、`docs/QWEN_IMAGE_2_1_PIPELINE.md`）、Split 泛化隔离 |
| **IP-Flywheel-DLC** | `v1.7.0-catalog` (`97b7fc8d`) | `pack_order.json` + `catalog.json`（10 语义包 + 2 历史 L1 镜像包 `l1_originals_v1_6_2` / `l1_crawled_originals_v1_6_3`） | 跨端同步指挥总仓与增量发行包。所有新图与新关系先封装为 DLC 包再统一回流主控端 |
| **Pod `Generation/`** | 算力与只读投影节点 | 仅承载 `assert/`（只读投影视图）与 `producer/`（生图服务 + `outcome/` 134,760 产物 + `outcome_index/`） | 线上空白商品底图生成、冻结图案区背景/光照编辑、难例变体与单向投影消费 |

```mermaid
flowchart TB
    A["Assert v2.0.0-vault (唯一原图与来源仓)"] -->|"只读对象清单与文件"| K["ip_flywheel v2.0.0-snapshot (本体与不可变快照)"]
    D["IP-Flywheel-DLC v1.7.0-catalog (增量包与同步指挥)"] -->|"sync_dlc_release.py 入库"| A
    D -->|"按依赖顺序挂载"| K
    K -->|"单向只读投影 + projection.lock.json"| PA["Pod Generation/assert/ (只读参考图视图)"]
    K -->|"准入/撤回门禁 + 冻结快照"| DW["Datawheel v3.0.0-sdk (确定性贴图与真值引擎)"]
    PP["Pod Generation/producer/ (Qwen-Image-2.1 服务)"] -->|"空白商品底图"| DW
    DW -->|"合成图 + 保护掩模"| PP
    PP -->|"Edit 变体 + MAE/SSIM 门禁"| OI["outcome/ + outcome_index/ (L3 衍生品台账)"]
```

---

## 2. 对 1 号女仆 3 项待决策问题的正式拍板

### 决策 1：线上清理 `lagrange-*` / `knowledgePresentation` / `console.sh` / `*.zip`

- 采用 **“先隔离归档、观察 7 天、再物理删除”**：
  1. 先统一 `mv` 至 `/data/autovision-cfs/autovision-notebook/algo4/tpz/Generation/_archive_20261214/`。
  2. 停掉并确认无存活 `lagrange` 进程与 cron 任务。
  3. 观察 `producer/` 稳定运行 7 天无依赖报错后，再执行物理删除。
- `assertKnowledge/templete/*/text/`、`manifests/`、`INDEX.jsonl` 下沉线下后，**必须先与本地 `Assert/templete/`（461 原始/清洗模板 + 352 族诊断）及 `ip_flywheel` L2 `templates.jsonl` 做 diff 归档**，确认无独有信息丢失后再清理线上副本。

### 决策 2：12 个 IP 目录 216 张角色原图与现有 DLC 原图冲突规则

- **SHA-256 内容去重 + 差异打包入 DLC，严禁覆写旧图或直改 `store/assets.jsonl`**。
- 同 SHA-256 已在 `Assert` 快照 `d4654fc1...` 中 → 仅核对挂载，不重复存图。
- 新增 SHA-256 高清图 → 封装为新 DLC scope 包 `packs/pod_assert_ip_v1_7/`（含 `scope.json`、`assets.jsonl`、`images/`，`source_type: "pod_assert_ip_ref"`，优先挂载到具体角色子档 `<ip_doc_id>__<character_slug>`，暂未细分角色者可先挂主档并标记 `needs_character_split: true`），经 `ip_flywheel/sync_dlc_release.py --pack pod_assert_ip_v1_7` 入库。
- **12 个 IP 权威 `doc_id` 对照表（主库锁定，禁止自造）**：

| Pod 目录前缀 | 权威 `doc_id` | 主库当前档数（含子档） | 当前 `match` 挂载数 |
|---|---|---:|---:|
| `103_初音未来…` | `hatsune_miku` | 35 | 61 |
| `122_咒术…` | `jujutsukaisen` | 122 | 191 |
| `145_我英…` | `my_hero_academia` | 140 | 179 |
| `150_火影…` | `naruto` | 195 | 241 |
| `233_鬼灭…` | `demon_slayer` | 117 | 157 |
| `268_柯南…` | `meitanteikonan` | 31 | 48 |
| `283_Re0…` | `rezero` | 51 | 120 |
| `288_七大罪…` | `sevendeadlysins` | 46 | 85 |
| `351_死神…` | `bleach` | 107 | 240 |
| `355_电锯…` | `chainsawman` | 59 | 95 |
| `400_龙珠…` | `dragonball` | 108 | 267 |
| `523_街霸…` | `streetfighter` | 59 | 99 |

### 决策 3：线上 `outcome/` 134,760 张生成产物如何建索引

- **严禁生成 13.5 万条 `store/assets.jsonl` 记录**。
- 产物文件留在线上 `Generation/producer/outcome/`，仅建立独立衍生台账 `outcome_index/`（含 `outcome_manifest.jsonl` + `caption_cpt_image.jsonl` / `caption_cpt_pack.jsonl`）。
- `outcome_manifest.jsonl` 最小契约字段：
  `outcome_id`, `rel_path`, `sha256`, `generator` (`"qwen-image-2.1"`), `source_type` (`"synthetic_qwen_edit"` / `"synthetic_qwen_t2i"`), `parent_doc_id`, `parent_asset_sha256`, `template_family_slug`, `family_id`, `seed`, `prompt_id`, `quality_bucket` (`"pass"` / `"review"` / `"reject"`), `created_at`。
- 训练消费前必须经 `ip_flywheel/admission.py` 校验，排除 `verify_templete` 2,641 密封评测键，并遵守 `family_id` 不跨 split 隔离。

---

## 3. 线上三大存量资产池的精准处置规范

1. **`assertKnowledge/templete/`（352 族，846 MB）**：
   - `ip_flywheel` 当前快照 `templates.jsonl` 已有全部 **352 个模板家族**（343 启用 / 9 隔离），且 **343 个启用模板已 100% 绑定 `mapped_doc_id`**；`Assert/templete/` 也已有 461 条清洗版模板与 352 族诊断。无需重新按文件名猜映射。
   - 先用 `templates.jsonl` 的 `(family_slug, mapped_doc_id)` 对账；`text/` 下沉后与 `Assert/templete/` diff 归档；`img/` 与 `SVG/` 按 SHA-256 与 Assert 快照 `d4654fc1...` 求差集，仅新增原图进入增补包。
2. **`assertKnowledge/assets/`（305 MB，含 `brand_logos/` 10,446 等）**：
   - 先做 SHA-256 差集（`Datawheel` 原有 3,466 Simple Icons + 200 高奢/IP + 582 旗徽 + 1,500 底板均已入 Assert Vault）。
   - **硬规则**：对 `brand_logos/` 10,446 文件中的未入库增量，**严禁按英文文件名自动挂载到 `brand_trademark` 或其他岛**（历史上 Simple Icons 同名错挂已导致爱马仕/愤怒的小鸟等 22 项污染，DLC v1.4 刚清理完毕）。未确认身份的图标先登记为独立候选清单进入 Assert 隔离/待审队列，经人审或明确映射后再入 DLC。
   - `substrates/` 12 张与 `imageProducer/` 里的底板候选，需先交给 `Datawheel/tools/build_substrate_quality.py` 跑可印性质检，再作为 `role: "substrate"` 入 Assert Vault。
3. **`imageProducer/{assets,assets_ip,assets_raster}`（172+ MB）**：
   - 先做 SHA-256 差集确认是否有独有原图；若有独有高清原图则回流 Assert，若仅为栅格化缓存则标为可重建缓存并在切换至 `Generation/assert/` 只读投影后废弃。

---

## 4. 线上 `Generation/` 目标形态与 `Datawheel` 双引擎协同规范

### Pod `Generation/` 终态目录树

```text
Generation/
├── assert/                      # 只读投影视图（严禁原地编辑或回写）
│   ├── projection.lock.json     # 锁定 assert_snapshot / flywheel_snapshot / exported_at / filter_policy
│   ├── ip/<doc_id>/             # 仅导出 verify_status == "match" 且未撤回/非 blocked 的资产
│   ├── template/<family_slug>/  # 与 templates.jsonl 绑定的模板参考图
│   └── primitives/
│       └── {brand_logos,flags,emblems,regional,substrates}/
├── producer/                    # Qwen-Image-2.1 计算服务与产物池
│   ├── img_edit_server.py
│   ├── ce_edit_server.py
│   ├── run_server.sh
│   ├── qwen_image_libs/
│   ├── runtime_cache/           # 可随时清空重建
│   ├── outcome/                 # 134,760+ 生成产物池（留在线上）
│   └── outcome_index/           # outcome_manifest.jsonl + caption_cpt_*.jsonl
└── _archive_20261214/           # 7 天过渡隔离区（旧 lagrange-* / knowledgePresentation / console.sh / *.zip / 旧 assertKnowledge）
```

### `Datawheel` (CPU/本地) ↔ `Generation/producer/` (GPU/Pod) 四通道协同契约

1. **通道 A（空白商品底板扩充）**：`producer/` 用 Qwen-Image-2.1 按 `Datawheel/docs/QWEN_IMAGE_2_1_PIPELINE.md` 生成无字/无标空白商品底图 → 无文字/无畸形过滤 → `Datawheel/tools/build_substrate_quality.py` 质检分档 → 入 `Assert` Vault（`role: "substrate"`）→ `ip_flywheel` 装配入 `substrates.jsonl`。
2. **通道 B（确定性合成真值）**：`ip_flywheel/s3_expand_datawheel.py` 从冻结快照取已准入参考图与底板，调用 `datawheel-render`（`compositor.py` + `coords.py`）产出绝对数学真值 `[ymin, xmin, ymax, xmax]`（0~1000 Alpha 掩模反算）与 Split 隔离数据。
3. **通道 C（Edit 场景/光照/遮挡增强）**：将通道 B 合成图 + 保护掩模（冻结商品主体与印花区）送 `producer/` 做背景/光照/遮挡编辑 → 强制运行 `Datawheel/tools/qwen_image_ops.py verify`（保护区 MAE/SSIM 门禁，超阈拒收）→ 写入 `outcome_index/`（标记 `synthetic_qwen_edit`，训练集生成占比受控 ≤ 20–30%）。
4. **通道 D（单向参考图投影）**：每次 `ip_flywheel` 激活新快照后，从 `Assert` Vault + 冻结快照按白名单单向导出投影包同步到 Pod `Generation/assert/`，更新 `projection.lock.json`。

---

## 5. Windows 本地化改造规范（切齐 `v2.0.0-snapshot`，废除旧 `merge_dlc_*.py`）

适配 D 盘仅剩 8 GB、C 盘剩 44 GB 的现实，同时严守**禁止跨仓软链接**原则，采用显式路径与环境变量分层：

- **`D:\Documents\Notebook\`**：仅放轻量代码仓与文本元数据（`ip_flywheel`、`IP-Flywheel-DLC`、`Assert` 代码、`Datawheel` 代码、`dist/base_v1` 24.64 MB、`catalog.json` 8.88 MB）。
- **`C:\NotebookData\ipflywheel\`**：放所有重数据卷，全部通过 CLI 参数或环境变量显式传入：
  - `C:\NotebookData\ipflywheel\vault\` → 传给 `--vault`（Assert 内容寻址原图仓）
  - `C:\NotebookData\ipflywheel\runtime\` → 设为 `IP_FLYWHEEL_RUNTIME`（`ip_flywheel` 不可变快照与画廊缩略图）
  - `C:\NotebookData\ipflywheel\outcome_index\` → 放 Pod 回传的 `outcome_manifest.jsonl`、`caption_cpt_*.jsonl` 与本地抽检画廊
  - `C:\NotebookData\ipflywheel\texts_archive\` → 放 Pod 下沉的模板 `text/`、`manifests/` 历史归档与 diff 报告

废除旧 `merge_dlc_130~161.py` 和 `merge_originals_162_163.py`，改用标准命令：

```bash
# 1. 装配并激活快照（C 盘承载重资产，D 盘只留代码与轻量元数据）
set IP_FLYWHEEL_RUNTIME=C:\NotebookData\ipflywheel\runtime
python ip_flywheel\resolve_snapshot.py ^
  --vault C:\NotebookData\ipflywheel\vault ^
  --version d4654fc140bae4c401f6cd52604bb1a60c457cfcac67fa336b94899b453628c9 ^
  --base ip_flywheel\dist\base_v1 ^
  --catalog IP-Flywheel-DLC\dist\metadata_v1\catalog.json ^
  --activate

# 2. 刷新图库与核验
python ip_flywheel\run_iter.py --build-gallery
python ip_flywheel\audit_release.py --legacy ip_flywheel\store
python Assert\scripts\asset_vault.py --vault C:\NotebookData\ipflywheel\vault verify d4654fc140bae4c401f6cd52604bb1a60c457cfcac67fa336b94899b453628c9
```

---

## 6. 给 1 号女仆的分阶段执行 Runbook（Phase 0 → Phase 5）

| 阶段 | 优先级 | 核心动作 | 验收门槛 |
|---|---|---|---|
| **Phase 0：Pod 只读盘点与进程审计** | **P0** | 扫描 `assertKnowledge/` 与 `imageProducer/{assets,assets_ip,assets_raster}` 产出 `pod_inventory_sha256.jsonl` 和 `pod_text_inventory.jsonl`；审计 `lagrange` 进程与 cron | 零修改线上文件，输出完整 4 份回执 |
| **Phase 1：SHA-256 差集对账与增补入 DLC** | **P0** | 与 Assert 快照 `d4654fc1...` 求差集，仅回传新增原图（大幅小于 1.44 GB）；12 IP 新增高清图按权威 `doc_id` 表打成 `packs/pod_assert_ip_v1_7/`；模板 `text/` 下沉后与 `Assert/templete/` 做 diff；未确认的 `brand_logos/` 增量进待审清单 | 差集无遗漏，DLC 包通过结构校验 |
| **Phase 2：主控端统一入库与快照验收** | P1 | 主控端运行 `ip_flywheel/sync_dlc_release.py --pack pod_assert_ip_v1_7 --assert-parent d4654fc140bae4c401f6cd52604bb1a60c457cfcac67fa336b94899b453628c9 --activate`，跑 `asset_vault.py verify`、`audit_release.py`、`run_iter.py --build-gallery` | `verify` 零错误，新快照激活成功 |
| **Phase 3：线上 Pod 切换与 7 天隔离** | P1 | 导出并同步 `Generation/assert/`（含 `projection.lock.json`）；切流 `Generation/producer/` 读新投影；将 `lagrange-*`、`knowledgePresentation`、`console.sh`、`*.zip` 移入 `Generation/_archive_20261214/` | `producer/` 连续 7 天稳定无报错后再物理清理 `_archive_20261214/` |
| **Phase 4：Windows 本地切齐新架构** | P1 | 拆除跨仓软链接，改用 `IP_FLYWHEEL_RUNTIME` + `--vault` 指向 `C:\NotebookData\ipflywheel\`；独立挂载 `outcome_index/`；更新本地 `README.md` | 本地 `run_iter.py --build-gallery` 与 `verify` 通过 |
| **Phase 5：`producer/` ↔ `Datawheel` Pilot 闭环** | P2 | 按 `QWEN_IMAGE_2_1_PIPELINE.md` 跑通 20–50 张空白底板生成 → 可印质检 → `datawheel-render` 合成 → 冻结图案区 Edit + 像素差门禁 | `qwen_image_ops.py verify` 通过，保护区无畸变 |

---

## 6.1 专项任务：双端全量资产盘点清单（1 号女仆优先执行）

在执行迁移前，1 号女仆需先对 **Pod 线上** 与 **Windows 本地** 做一次**零修改只读全量盘点**，确保不漏掉任何独有原图、模板、评测集或标注资产。

### A. Pod `Generation/` 七大分桶只读盘点

1. **`assertKnowledge/` 12 个 IP 目录（`103_...` ~ `523_...`）**：逐目录统计文件数、字节、唯一 SHA-256、格式分布、分辨率中位数/最小边、透明底 PNG 占比、文件名是否含角色名。
2. **`assertKnowledge/templete/`（352 族）**：按 `img/`、`SVG/`、`text/`、其他四类统计文件数、字节、唯一 SHA-256，并列出与主库 `templates.jsonl`（352 族）相比多出或缺失的 `family_slug`。
3. **`assertKnowledge/assets/`**：按子目录（`brand_logos`、`flags`、`emblems`、`regional`、`geo`、`pattern`、`substrates`、`sports_crests`、`symbols`、`manifests`）分别统计文件数、格式（SVG/PNG/WebP/JPG）、字节、唯一 SHA-256。
4. **`assertKnowledge/{workspace,ingest_staging,manifests,pipelines}/`**：扫描是否藏有未登记原图或手工标注。
5. **`imageProducer/{assets,assets_ip,assets_raster}/`**：统计文件数、字节、唯一 SHA-256，以及与 `assertKnowledge/` 的 SHA-256 重合数与净增数。
6. **`imageProducer/outcome/`（只做存在性与三方对账，不做全量 13.5 万张重算 SHA-256 避免 IO 阻塞）**：按 `creative_bench_v1*` 子目录统计实际 webp 数量与总占用 GB；完成 **`outcome/` 实盘文件数 ↔ `manifest_all_full.jsonl`（134,760）↔ `q4_caption/cpt/caption_cpt_image.jsonl`（134,748）** 三方对齐统计（匹配数、缺图行、孤儿文件数）。
7. **拟归档区（`lagrange-*`、`knowledgePresentation`、`console.sh`、`*.zip`）**：统计总占用空间，并专项排查是否藏有**仅存于此、未同步至别处**的原图、评测集或手工规则文件。

### B. Windows 本地双盘盘点（`D:\Documents\Notebook\ip-flywheel-main` + `C:\NotebookData\ipflywheel`）

1. **`store/`**：`docs.jsonl` / `assets.jsonl` 实际行数、唯一 SHA-256、有效路径与断链数、`gallery/thumbs/` 占用体积。
2. **`assets/dlc/`、`experiments/` 与 `C:\NotebookData\ipflywheel\{packs,extracted,caption_packages}\`**：逐目录统计体积与文件数，标记是否存在**仅存于 Windows 本地、尚未进入 `IP-Flywheel-DLC` 或 `Assert`** 的独有原图、脚本或标注。
3. **磁盘空间实盘账**：C 盘 / D 盘当前剩余空间及大目录 Top 10。

### C. 与主控端基线对账口径

- 核对对象：`Assert` 快照 `d4654fc140bae4c401f6cd52604bb1a60c457cfcac67fa336b94899b453628c9`（22,832 唯一对象）与 `ip_flywheel` 快照 `93799896045fdf71720d80300d73f4f13e5948c7fac82ecd7aeb74dffe5a6b94`（16,019 档 / 22,203 挂载 / 352 模板族）。
- 输出每个分桶的「已有重合数 / 净增唯一图数 / 净增体积 / 疑似重复或损坏文件数」。

---

## 7. 7 条硬红线（不可违背）

1. **禁止**直接修改 `ip_flywheel/store/docs.jsonl` / `store/assets.jsonl` 或继续使用旧 `merge_dlc_*.py`。
2. **禁止**把线上 `Generation/assert/` 当可回写源头（新增图必须走 DLC / Assert `ingest` 流程）。
3. **禁止**把 `outcome/` 134,760 张生成产物写入 `store/assets.jsonl` 或冒充实拍/标准参考图。
4. **禁止**对 `brand_logos/` 10,446 图标按英文文件名自动挂载实体。
5. **禁止**建立跨仓软链接（Windows C/D 分盘通过显式 CLI 参数和环境变量解决）。
6. **禁止**跳过 7 天 `_archive_20261214/` 隔离观察期直接 `rm -rf` 线上旧目录，或未做本地 diff 就删线上 `templete/*/text/`。
7. **禁止**未过 `ip_flywheel/admission.py` 准入/撤回门禁或未排除 `verify_templete` 2,641 密封评测键的图片进入训练/生图正样本。

---

## 8. 1 号女仆首轮执行回执清单（Phase 0/1 交付物）

请 1 号女仆在执行 Phase 0 与 Phase 1 后，返回以下 **5 份文件**：

1. `ASSET_INVENTORY_REPORT.md`：可读全量盘点总表（含 Pod 七大分桶表、Windows 本地盘点表、`outcome/` 三方对账表、拟归档区风险排查、净增差集汇总）。
2. `pod_inventory_sha256.jsonl`：每行包含 `rel_path`, `sha256`, `bytes`, `ext`, `bucket`（`assert_ip` / `template_img` / `template_svg` / `assets_generic` / `producer_assets`）, `pod_folder_hint`。
3. `pod_diff_summary.json`：与 Assert 快照 `d4654fc1...` 的重合数、净增数、净增字节数、分桶统计。
4. `pod_text_diff_report.md`：Pod `templete/*/text/` & `manifests/` 相对本地 `Assert/templete/` 与 `ip_flywheel` L2 的差异清单。
5. `pod_process_audit.txt`：`lagrange-*` / `knowledgePresentation` / `imageProducer` 当前存活进程、端口与定时任务核查结果。
