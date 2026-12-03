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
