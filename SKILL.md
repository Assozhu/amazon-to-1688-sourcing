---
name: amazon-to-1688-sourcing
description: Find 1688 suppliers for Amazon ASINs via image search and backfill a spreadsheet with links, thumbnails, and status. Use when the user asks to 找1688货源, 以图搜图找货源, fill 1688 links or images into a SKU/progress sheet, or run the ASIN to 1688 sourcing workflow. Do not use for generic web browsing or non-1688 sourcing.
---

# Amazon → 1688 找货源

把一个表格里的每个 ASIN，经「亚马逊主图 → 1688 以图搜图 → 关键词打分 → 独立核对」找到 1688 货源，再回填表格的 E（链接）/F（缩略图）/G（状态）列。

不同列名或列顺序的 Excel 请走[表格列映射](references/sheet_mapping.md)（准备 → 原搜索脚本 → 审核回填）；不要猜列号。

## 在不同平台使用

WorkBuddy 和豆包工作可从技能页面导入本地包，DeepSeek Harness 可从项目技能目录加载。豆包和 DeepSeek 普通聊天也可以复核已有候选。安装步骤、可复制的任务示例和复核提示词见[三平台使用指南](references/platforms.md)。

## 触发场景
用户提到：1688 找货源、以图搜图、把 1688 链接/图片回填到 SKU 表、ASIN 转 1688 货源、选品池回填。

## 前置依赖
- Python 3.9+，安装：`python -m pip install playwright openpyxl pillow`
- 安装浏览器：`python -m playwright install chromium`（若要用系统浏览器，设 `PW_CHANNEL=msedge` 或 `chrome`）
- 首次 1688 以图搜图可能需要在弹出的浏览器里**人工登录并拖一次滑块**。
- 平台无关：脚本路径全部走命令行参数，不要写死 Windows/Mac 路径。

## 输入
- 一个 xlsx：某工作表里每行一个 SKU，含产品名、描述（其中有 `ASIN:B0XXXXXXXX` 文本）、目标列 E/F/G。
- 开始前必须和用户确认：工作表名、行范围、ASIN 所在列、E/F/G 列号、以及状态用词（本流程默认 `待定` / `否决`）。

## 标准流程
1. **抓亚马逊主图**（`scripts/amazon_images.py`）
   - 用 Playwright 渲染详情页（不要用裸 HTTP，会被 captcha 拦截）。
   - 从 `#landingImage` / `#imgTagWrapperId img` 取主图，存 `images/{行号}_{ASIN}.jpg`。
2. **1688 以图搜图**（`scripts/ali_image_search.py`）
   - 逐图上传到 1688 图像搜索页，收集**全部**结果卡片（offerId + 标题）。
   - offerId 从卡片上 `[data-extra]` 的 JSON 里取；标题取卡片 innerText。
   - 结果逐行落盘，脚本中断可续跑。
3. **关键词打分选优**
   - 用简短中文产品词（如「千斤顶支架」「硅酮胶」）对候选标题 bigram 打分，取最高分且达阈值者；同时保留 top3 供复核。
4. **独立准确性核对（必做，不可省）**
   - 将原商品描述、中文关键词和候选标题交给独立子 agent、新对话或人工复核。按品类、用途和规格判定 `match` / `partial` / `mismatch`。资料缺失、页面验证未完成时，保留该行待查。
   - 只有同品类、核心用途一致的才采纳；跨品类（如鞋套 vs 遮蔽膜、围巾 vs 羊毛碎料）一律判 mismatch。
   - 候选里若存在正确那一个（如打分把「胶嘴」排在「硅酮胶」前面），复核时应改选正确的候选 offerId。
5. **回填表格**（`scripts/fill_sheet.py`）
   - 拿到可靠货源 → E=链接，G=`待定`。
   - 已完成复核且所有候选均不符 → 清空 E，G=`否决`。尚未完成复核的行应排除在回填范围之外。
   - 原本就有有效链接、只需补图的行 → 保留原链接，只确保图片。
   - F 列内嵌缩略图（约 110px），行高约 88，F 列宽约 20。
6. **另存新文件名**（避免原表被占用/锁定），并汇报：待定/否决数量、否决行清单、`partial` 待人工确认清单。

## 反爬应对（关键，详见 references/gotchas.md）
- 1688 关键词搜索有时会**降级成无关推荐流**（搜"千斤顶支架"却返回陀螺/灯塔），不要轻信关键词搜索结果；**以图搜图更可靠**。
- 详情页/搜索页常返回滑块验证：标题含「验证码拦截」或正文含「请拖动下方滑块」。**自动拖会被识别**，必须把窗口置前让人工拖；脚本轮询等待清除后再继续。
- 验证码要用「标题/URL/正文文本」综合判断，不能只看 HTTP 状态或单一 URL 关键字。
- 亚马逊用 Playwright 渲染，裸 HTTP 会拿到 captcha 页面。

## 输出
- 新 xlsx 的可下载附件，或当前平台可打开的文件路径。
- 状态统计、否决行清单、partial 待复核清单。

## 目录
- `scripts/amazon_images.py` — 抓亚马逊主图
- `scripts/ali_image_search.py` — 1688 以图搜图 + 打分
- `scripts/fill_sheet.py` — 回填 E/F/G、内嵌缩略图
- `references/gotchas.md` — 选择器、反爬、openpyxl 超链接坑、判定标准
