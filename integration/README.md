# IP Flywheel Gallery 集成补丁与结构变更说明

本目录维护将 `IP-Flywheel-DLC` 各版本数据包接入私有主库 `ip_flywheel`（核心脚本 `build_gallery.py`）的 **全量补丁** 与 **逐版本增量补丁**。

---

## 一、补丁矩阵与适用基线

| 补丁文件 | 类型 | 适用基线（`ip_flywheel`） | 目标文件 | 核心作用 |
|---|---|---|---|---|
| `ip_flywheel_gallery.patch` | 全量累计补丁（1,413 行） | `dd91c5f4` / `c61e8c1b`（未接入 DLC 的基础库） | `build_gallery.py` | 一次性接入 `server_docs_v1`、`pokemon_index_v1`、`scoped_ips_v1_2`、`media_depth_v1_3`、`brand_visual_v1_3`、`brand_visual_v1_4`、`media_anchors_v1_4`、`media_expand_v1_5`、`media_expand_v1_6`、`media_expand_v1_6_1`、1.4 资产分片与 1.5 `macros.jsonl` 注入 |
| `gallery_v1_1_to_v1_2.patch` | 增量补丁 | 已应用 v1.1 补丁 | `build_gallery.py` | 接入 `scoped_ips_v1_2`（`_apply_ip_scope`、名称对照与别档重定向） |
| `gallery_v1_2_0_to_v1_2_1.patch` | 增量补丁 | 已应用 v1.2.0 补丁 | `build_gallery.py` | 补齐 24 张角色子条目卡挂载支持 |
| `gallery_v1_2_1_to_v1_3.patch` | 增量补丁 | 已应用 v1.2.1 补丁 | `build_gallery.py` | 接入 `media_depth_v1_3` 与 `brand_visual_v1_3` |
| `gallery_v1_3_to_v1_4.patch` | 增量补丁（96 行） | `6f96cd4f`（已合入 1.3 的主库） | `build_gallery.py` | 资产分片瘦身、`submodule_type` 泛化、1.4 双包挂载、1.4 审图拼图分组、`asset_exclusions.jsonl` 剔除 |
| `gallery_v1_4_to_v1_5.patch` | 增量补丁 | `e653394a`（已合入 1.4 的主库） | `build_gallery.py` | 新增 `macros.jsonl` 主条目挂载、接入 `media_expand_v1_5`、1.5 审图拼图分组 |
| `gallery_v1_5_to_v1_6.patch` | 增量补丁（23 行） | `b4e711a0`（已合入 1.5 的主库） | `build_gallery.py` | 接入 `media_expand_v1_6` 与 1.6 审图拼图分组 |
| `gallery_v1_6_0_to_v1_6_1.patch` | 增量补丁（21 行） | `2f06a3f3`（已合入 1.6.0 的主库） | `build_gallery.py` | 接入 `media_expand_v1_6_1` 与 1.6.1 审图拼图分组 |

---

## 二、`gallery_v1_3_to_v1_4.patch` 结构变更详述（4 项核心改动）

### 1. 主图库资产分片机制（`run_build_gallery` + `_HTML_TEMPLATE`）
- **背景与瓶颈**：v1.3 全量构建后，`store/gallery/data.js` 体积达到 `9.98 MB`（其中 `macros` 约 `6.41 MB`，`assets` 约 `3.62 MB`），继续叠加 v1.4 及后续 DLC 资产会突破 `10 MB` 单文件加载瓶颈。
- **分片阈值与产物**：
  - 在 `run_build_gallery()` 中检查 `len(payload.get("assets") or []) > 2000`：
    - **超过 2,000 条（生产图库）**：将 `payload["assets"]` 序列化写入 `store/gallery/shards/gallery_assets.js`（全局变量 `window.IP_FLYWHEEL_GALLERY_ASSETS = [...]`），并将 `data.js` 中的 `payload["assets"]` 置空为 `[]`。
    - **不超过 2,000 条（如 `test_flywheel.py` 迷你测试库）**：保留 `payload["assets"]` 在 `data.js` 内不拆分，同时写出哨兵文件 `window.IP_FLYWHEEL_GALLERY_ASSETS = null;`，确保前端 `<script src="shards/gallery_assets.js"></script>` 永远不会产生 404 请求，且现有单元测试无需修改。
- **前端加载契约（`_HTML_TEMPLATE`）**：
  - 在 `<script src="data.js"></script>` 之后紧邻引入 `<script src="shards/gallery_assets.js"></script>`。
  - 在主 IIFE 入口校验 `const G = window.IP_FLYWHEEL_GALLERY;` 之后，执行：
    ```js
    if (Array.isArray(window.IP_FLYWHEEL_GALLERY_ASSETS)) {
      G.assets = window.IP_FLYWHEEL_GALLERY_ASSETS;
    }
    ```
- **实测效果**：v1.4 全量构建（18,620 条资产）后，`store/gallery/data.js` 体积降至 **`6.66 MB`**，`shards/gallery_assets.js` 独立承载主资产列表。

### 2. 子条目类型泛化（`_apply_ip_scope`）
- **原实现限制**：v1.2 与 v1.3 的 `_apply_ip_scope()` 在读取 `characters.jsonl` 时，将所有子条目硬编码为 `"submodule_type": "character"`。
- **1.4 扩展逻辑**：
  - 读取 `row.get("submodule_type") or "character"`，并校验其属于白名单 `{"character", "faction", "symbol_element", "work_reference"}`（不合法或缺失时回退为 `"character"`）。
  - **向后兼容**：v1.2 与 v1.3 的 `characters.jsonl` 不含 `submodule_type` 字段，自动回退为 `"character"`。
  - **数据结构示例**（见 `packs/media_anchors_v1_4/characters.jsonl`）：
    ```json
    {
      "ip_doc_id": "naruto",
      "doc_id": "naruto__akatsuki_cloud",
      "submodule_type": "faction",
      "name_zh": "晓组织（红云纹样）",
      "name_en": "Akatsuki Red Cloud",
      "work": "Naruto",
      "source_url": "https://commons.wikimedia.org/wiki/Category:Naruto"
    }
    ```

### 3. 多包挂载顺序与环境变量契约（`build_gallery_payload`）
- **加载顺序**：
  1. `server_docs_v1`（通过 `_load_dlc_pack`，注入 87 个服务端新建宏实体，包括 `line_friends` 与 `gloomy_bear`）
  2. `scoped_ips_v1_2`（`IP_FLYWHEEL_SCOPE_PACK`）
  3. `media_depth_v1_3`（`IP_FLYWHEEL_MEDIA_DEPTH_PACK`）
  4. `brand_visual_v1_3`（`IP_FLYWHEEL_BRAND_VISUAL_PACK`）
  5. `brand_visual_v1_4`（`IP_FLYWHEEL_BRAND_VISUAL_V14_PACK`）
  6. `media_anchors_v1_4`（`IP_FLYWHEEL_MEDIA_ANCHORS_V14_PACK`）
- **依赖约束**：`server_docs_v1` 必须在 `media_anchors_v1_4` 之前加载，否则 `line_friends` 与 `gloomy_bear` 的父级档案尚不存在于 `docs_by_id`，会触发 `_apply_ip_scope` 的父级校验异常。
- **独立部署**：当 `IP-Flywheel-DLC` 未检出在 `ip_flywheel` 同级目录时，可通过上述环境变量显式指向对应包目录；同级目录默认自动发现。

### 4. 1.4 视觉审计拼图分组（`_sheet_group`）
- 新增两个前缀映射规则，将 `store/contact_sheets/` 下的 10 张 1.4 拼图归入独立审计分组：
  - `dlc_v14_brands_*` → `"DLC v1.4 奢侈品与腕表实体视觉核验"`
  - `dlc_v14_anchors_*` → `"DLC v1.4 媒体 IP 阵营与符号锚点核验"`

### 5. `asset_exclusions.jsonl` 声明式同名错挂清理（`_apply_ip_scope`）
- **背景**：早期从 Datawheel `simple-icons`（`source_type: "brand_icon_svg"`）按英文 slug 扁平化导入时，部分跨行业同名图标被误挂到非科技实体上（最典型如将德国快递公司 **Hermes Europe** 的 `hermes.svg` 误挂到了奢侈品牌 **Hermès 爱马仕**）。
- **幂等剔除契约**：`_apply_ip_scope()` 在 `asset_reassignments.jsonl` 之后读取各包下的 `asset_exclusions.jsonl`，若目标资产仍挂载于 `from_doc_id`，则将其从 `mounted_asset_ids` 移除并标记 `verify_status = "discarded"`（对已清理的 L1 仓库完全幂等，不会报错）。
- **1.4 全量修复清单（22 项）**：
  - **品牌（4 项，`brand_visual_v1_4/asset_exclusions.jsonl`）**：`hermes`（剔除 Hermes Europe `hermes.svg`）、`lucid`（剔除 Lucidchart `lucid.svg`）、`mega`（剔除 MEGA.nz `mega.svg`）、`pandora`（剔除 Pandora Radio `pandora.svg`）。
  - **媒体/国旗/体育/基础符号（18 项，`media_anchors_v1_4/asset_exclusions.jsonl`）**：`angry_birds__red`（Red 语言）、`brawl_stars__shelly`（Shelly 智能家居）、`dandys_world__astro`（Astro 框架）、`kirby`（Kirby CMS）、`paw_patrol__chase`（Chase 银行）、`pokemon__mantine`（Mantine UI）、`rezero__ram`（RAM 卡车）、`thomasandfriends__percy`（Percy 测试工具）、`official_bt`（英国电信 BT）、`official_dm`（dm 超市）、`official_eac`（欧亚合格标志）、`official_fi`（Google Fi）、`official_is`（Iceland Foods 超市）、`official_jo`（Air Jordan）、`official_mg`（MG 汽车）、`emoji3d_ghost`（Ghost CMS）、`emoji3d_rocket`（Rocket 框架）、`nhl__anaheim_ducks`（全日空 ANA）。

---

## 三、`ip_flywheel_gallery.patch` 累计结构参考

从基础库 `c61e8c1b` 一次性升级至 v1.5 时，全量补丁在 `build_gallery.py` 中引入以下完整链路：
1. **`_load_dlc_pack()`**：加载 `packs/server_docs_v1/` 的增量档案、参考图及 `tpl_to_ip_map.json` 映射表，写入 `shards/dlc_server_docs_v1.js`。
2. **`_load_pokemon_index()`**：加载 `packs/pokemon_index_v1/index.json`（1,025 个宝可梦全国图鉴世代与多语种索引），并在详情面板渲染世代与官网图覆盖率。
3. **`_apply_ip_scope()`**：统一处理 `scoped_ips_v1_2`、`media_depth_v1_3`、`brand_visual_v1_3`、`brand_visual_v1_4`、`media_anchors_v1_4`、`media_expand_v1_5` 六个作用域包的 JSONL 契约：
   - `characters.jsonl`（新增 `character` / `faction` / `symbol_element` / `work_reference` 子条目）
   - `asset_reassignments.jsonl`（修正跨子条目误挂载资产）
   - `identity_aliases.jsonl`（同身份别档合并与重定向映射 `doc_redirects`）
   - `names.jsonl`（规范简中/英文/原文名牌与别名清洗）
   - `assets.jsonl`（按 `sha256` 去重并生成本地缩略图）
4. **1.4 分片机制**：见第二节。

---

## 四、离线优先资产交付契约（v1.4+）

- **v1.4 原图随包随附**：针对服务器无公网或外网访问受限的场景，v1.4 的两套数据包（`brand_visual_v1_4` **275 张 / 44 MB**，`media_anchors_v1_4` **110 张 / 19 MB**，单文件均小于 2 MB）**已直接将 `images/` 原图随仓库提交**。检出 `IP-Flywheel-DLC` 后无需再联网下载，可直接离线通过 SHA-256 校验并构建主图库。
- **v1.0–v1.3 及 L1 历史原图已于 v1.6.2 全量补传**：`pokemon_index_v1`（1,025 张）、`scoped_ips_v1_2`（406 张）、`media_depth_v1_3`（2,097 张）、`brand_visual_v1_3`（238 张）及 `l1_originals_v1_6_2`（6,573 张 L1 Assert/Datawheel 原图）现已全部随仓库离线附带。
- **v1.6.3 补齐 L1 Crawled 全量原图**：`packs/l1_crawled_originals_v1_6_3/` 离线随包附带 `ip_flywheel/store/crawled/` 全部 **7,830 张（813.53 MB）** L1 原图（100% SHA-256 校验通过），使 DLC 仓库对 `ip_flywheel/store/assets.jsonl` 的 L1 原图覆盖达到 **14,403 / 14,403（100%）**。

---

## 五、服务端部署与验收命令

```bash
# 1. 在 ip_flywheel 仓库应用补丁（二选一）
# 1a. 从未打过补丁的基础库（c61e8c1b）：
git apply --check ../IP-Flywheel-DLC/integration/ip_flywheel_gallery.patch
git apply ../IP-Flywheel-DLC/integration/ip_flywheel_gallery.patch

# 1b. 从已合入 v1.3 的主库（6f96cd4f）：
git apply --check ../IP-Flywheel-DLC/integration/gallery_v1_3_to_v1_4.patch
git apply ../IP-Flywheel-DLC/integration/gallery_v1_3_to_v1_4.patch

# 2. 离线校验 v1.4 原图完整性（无需公网）
python3 ../IP-Flywheel-DLC/fetch_scoped_ip_art.py --pack ../IP-Flywheel-DLC/packs/brand_visual_v1_4 --check
python3 ../IP-Flywheel-DLC/fetch_scoped_ip_art.py --pack ../IP-Flywheel-DLC/packs/media_anchors_v1_4 --check

# 3. 重建主图库并运行单元测试
python3 build_gallery.py
python3 -m unittest discover -p "test_*.py"
```

**验收标准**：`broken_active_links == 0`、`data_js_mb < 8.5`、`unittest` 全部 `OK`，`fetch_scoped_ip_art.py --check` 输出 `275/275` 与 `110/110` 校验通过。

---

## 六、`gallery_v1_4_to_v1_5.patch` 结构变更详述（DLC 1.5）

1. **新增 `macros.jsonl` 主条目注入（`_apply_ip_scope`）**
   - 在读取 `characters.jsonl` 之前，先读取可选的 `macros.jsonl`（每行包含 `doc_id`、`category_type`、`name_zh`、`name_en`、`aliases`、`summary_text`、`source_url`），校验 `doc_id in root_ids`、`doc_id not in docs` 且 `source_url.startswith("https://")`，随后以 `doc_level: "macro"`、`pool_tier: "core"`、`status: "active"`、`origin: "dlc_ip_scope"` 注入 `docs`。
   - 使 `media_expand_v1_5` 得以在不修改私有 `store/docs.jsonl` 的前提下，独立新增 58 个旗舰动漫/游戏/特摄/潮玩主条目。
2. **挂载 `media_expand_v1_5`（`build_gallery_payload`）**
   - 新增 `("IP_FLYWHEEL_MEDIA_EXPAND_V15_PACK", "media_expand_v1_5")`，离线随包附带 **1,067 张（约 102 MB）**参考图与 **427 个**角色子条目。
3. **1.5 拼图分组（`_sheet_group`）**
   - `dlc_v15_media_*` → `"DLC v1.5 影视动漫游戏扩池与新增项目核验"`。

```bash
python3 ../IP-Flywheel-DLC/fetch_scoped_ip_art.py --pack ../IP-Flywheel-DLC/packs/media_expand_v1_5 --check
# 预期输出：已校验 1067/1067 张 DLC 参考图
```

---

## 七、`gallery_v1_5_to_v1_6.patch` 结构变更详述（DLC 1.6）

1. **挂载 `media_expand_v1_6`（`build_gallery_payload`）**
   - 新增 `("IP_FLYWHEEL_MEDIA_EXPAND_V16_PACK", "media_expand_v1_6")`，离线随包附带 **2,185 张（约 192 MB）**参考图与 **1,256 个**角色子条目（含 12 个重点模板补厚、全库薄弱影视动漫游戏扩池及 16 个头部大动漫深度扩容）。
2. **1.6 拼图分组（`_sheet_group`）**
   - `dlc_v16_media_*` → `"DLC v1.6 重点模板补厚与影视动漫游戏扩池核验"`。
   - `dlc_v16_deep_*` → `"DLC v1.6 头部大动漫深度扩容核验"`。

```bash
python3 ../IP-Flywheel-DLC/fetch_scoped_ip_art.py --pack ../IP-Flywheel-DLC/packs/media_expand_v1_6 --check
# 预期输出：已校验 2185/2185 张 DLC 参考图
```

---

## 八、`gallery_v1_6_0_to_v1_6_1.patch` 结构变更详述（DLC 1.6.1）

1. **挂载 `media_expand_v1_6_1`（`build_gallery_payload`）**
   - 新增 `("IP_FLYWHEEL_MEDIA_EXPAND_V161_PACK", "media_expand_v1_6_1")`，离线随包附带 **331 张（约 39 MB）**参考图，专项补厚 `minions`、`monchhichi`、`stealabrainrot`、`thebadguys`、`monsterhigh`、`pinkpanther`、`spirit`、`scoobydoo`。
2. **1.6.1 拼图分组（`_sheet_group`）**
   - `dlc_v161_media_*` → `"DLC v1.6.1 八大重点薄弱模板专项补厚核验"`。

```bash
python3 ../IP-Flywheel-DLC/fetch_scoped_ip_art.py --pack ../IP-Flywheel-DLC/packs/media_expand_v1_6_1 --check
# 预期输出：已校验 331/331 张 DLC 参考图
```
