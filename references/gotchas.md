# 1688 找货源 — 踩坑与细节

## 1688 页面选择器（会变，按需更新）
- 关键词搜索结果卡片：新版为 `div[class*="offerCard"]`（如 `offerCard--xxxx`），旧版为 `.search-offer-item`。
- 图像搜索结果卡片：每张卡上 `[data-extra]` 属性是 JSON，`JSON.parse` 后取 `offerId`。标题从卡片祖先 `innerText` 提取（含 `¥` 的那层最准）。
- 商品详情链接规范形：`https://detail.1688.com/offer/{offerId}.html`；搜索结果里的链接常是 `dj.1688.com` 跳转，需解析出 offerId。

## 反爬与验证码
- 关键词搜索直连 `https://s.1688.com/selloffer/offer_search.htm?keywords=...` 有时会返回「无关推荐流」而非真实结果——视为搜索不可用，改用图像搜索。
- 滑块验证页特征：标题 `验证码拦截`，或正文含 `请拖动下方滑块 / 请按住滑块 / 完成验证`，或 URL 含 `punish`。三者任一命中即判为拦截。
- 自动拖滑块会被判 `error:YL98I`；必须 `page.bring_to_front()` 后让人工拖，脚本每 3 秒轮询，最长等待 10–15 分钟。
- 连续大量请求会累计触发风控；建议每行之间 sleep 2–4 秒，必要时分批跑、中断续跑。

## openpyxl 关键坑
- **超链接单元格**：只设 `cell.value=None` 不会清除链接，保存后 openpyxl 会按 hyperlink 的目标把 URL 写回。必须同时 `cell.hyperlink=None`。
- 新建链接：先 `cell.hyperlink=None`，再 `cell.value=url`，再 `cell.hyperlink=Hyperlink(ref=cell.coordinate, target=url)`。
- 内嵌图片：`load_workbook` 后 `ws._images` 会保留，另存即可保住原有浮动图片；不要用 read_only 模式。
- 缩略图：`openpyxl.drawing.image.Image` + 设置 `.width/.height`（约 110px），锚定到 F 列对应行；同时把行高设 ~88、F 列宽 ~20。
- 目标文件可能被 Excel/Trae 占用，输出用新文件名。

## 判定标准（准确性核对）
| 判定 | 含义 | 处理 |
|---|---|---|
| match | 同品类、核心用途一致 | 采纳，G=待定 |
| partial | 同大类但材质/规格/结构/数量有明显差异 | 采纳但列入「待人工确认」，G=待定 |
| mismatch / reject | 跨品类或明显不是同一商品 | 不采纳，G=否决，清空 E |

典型跨品类误配（要警惕）：
- 遮蔽膜 ↔ 一次性鞋套/垃圾袋
- 羊毛碎料/垫料 ↔ 羊毛围巾/面料
- 真空拔罐器 ↔ 真空采血管
- 包包展示架 ↔ 真皮包
- 桑拿木油 ↔ 洗涤剂/油壶
- 面包虫干 ↔ 宠物保健品/手工套装
- 千斤顶支架 ↔ 手机/平板支架

## 打分阈值
- bigram 打分：命中整词 `3*len(token)`，否则按双字片段每个 +2。
- 阈值建议 ≥4 才进入优选，最终按原商品与候选的用途、规格独立复核（打分高的也可能是错的，如「胶嘴」压过「硅酮胶」）。可以使用子 agent、新对话或人工核对。

## 亚马逊
- 详情页 `https://www.amazon.com/dp/{ASIN}`，主图取 `#landingImage` 的 `data-old-hires` 或 `src`。
- 用 Playwright（带真实 UA、locale），裸 requests 会拿到 captcha。
