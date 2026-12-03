# IP Flywheel DLC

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
