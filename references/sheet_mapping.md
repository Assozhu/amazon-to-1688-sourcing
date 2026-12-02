# 表格列映射（xlsx）

当客户表的列名、顺序、表头位置或工作表名称不同时，走映射入口。
复制 `assets/sheet_mapping.example.json` 为自己的 `mapping.json`。
只改右边的实际表头名，并填写工作表 `sheet` 和表头所在行 `header_row`。
必填：`asin`、`keywords`（本流程原来就要提供的中文搜索词）、`link`、`status`。
`product_id` 可省略，省略时以 ASIN 为商品编号；同一 ASIN 若出现于多个 SKU，须提供唯一 SKU。
`thumbnail` 可省略，省略时不嵌图。ASIN 支持纯编号或原版描述里的 `ASIN: B0...`，图片来源仍是 Amazon 主图，不读取表内图片作为搜索输入。
每个表模板保存一份配置；未确认的列不猜。表头下应是数据区域，不混放汇总行。

## 运行

1. 生成独立、固定的搜索输入。命令会显示可搜行范围；下面以 10 件商品为例。

       python scripts/sheet_mapping.py prepare --src 源表.xlsx --mapping mapping.json --run-dir run001
       python scripts/amazon_images.py --xlsx run001/search_input.xlsx --sheet SourcingInput --asin-col 1 --start 2 --end 11 --out-dir run001/images
       python scripts/ali_image_search.py --rows 2-11 --images-dir run001/images --keywords-json run001/keywords.json --out run001/research_result.json

   同一批搜索中断后重跑原命令，不重建、不排序、不编辑 run001 内的中间输入。
   新增或更换商品、搜索条件或主图时用新目录重新准备，勿把旧图片/旧结果拷进去。
   原始 Excel 可重排列和商品顺序；若换了表头则另存映射，并保留相同商品编号、ASIN 和搜索词。
2. 按现有流程独立复核候选，复制 `run001/review.example.json` 为审核文件。只列已审商品。例如：

       {
         "商品001": {"decision": "accept", "offer_id": "746594544567"},
         "商品002": {"decision": "reject"}
       }

   采纳必须指定实际核对通过的 1688 候选 ID；拒绝必须是明确的人工或独立复核决定。未审、搜索错误和缺图不自动写成否决。
3. 按商品号回填，另存为新文件：

       python scripts/sheet_mapping.py apply --src 源表.xlsx --mapping mapping.json --run-dir run001 --review review.json --out 回填结果.xlsx

   即使商品换了行，也按同一商品号写入。商品号缺失或重复、表头缺失或重复、已审商品的 ASIN 或搜索词发生变化时，报错而不是猜。映射回填不会调用旧版按范围推断否决的入口。
