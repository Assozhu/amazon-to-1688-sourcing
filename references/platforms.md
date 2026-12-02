# 在 WorkBuddy、豆包和 DeepSeek 使用

在 GitHub 仓库的 [Releases](https://github.com/Assozhu/amazon-to-1688-sourcing/releases/latest) 下载附件 `amazon-to-1688-sourcing.zip`。需要本地技能目录时，解压后使用其中的 `amazon-to-1688-sourcing/` 文件夹。

## WorkBuddy 桌面版

1. 打开左侧「专家·技能·连接器」→「技能」→「添加技能」→「上传技能」，选择 `amazon-to-1688-sourcing.zip`。在「已安装」中确认 `amazon-to-1688-sourcing` 已启用。
2. 新建本地任务，选择存放选品表的工作文件夹，发下方的「找货源示例」。如果只给一个项目使用，也可以解压技能，将含 `SKILL.md` 的完整目录放在该项目的 `.codebuddy/skills/` 下。

[WorkBuddy 技能管理](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market) · [项目技能目录](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Project)

## 豆包

- **豆包工作桌面端**。在侧边栏的技能管理入口选择导入本地技能，上传 `amazon-to-1688-sourcing.zip`。新建任务，选择可访问选品表的本地电脑环境，从「更多技能」选择 `amazon-to-1688-sourcing`，再发下方示例。[豆包工作桌面端说明](https://www.feishu.cn/content/article/7677519271848610746) · [技能上传格式](https://www.feishu.cn/hc/zh-CN/articles/446245180262-%E7%AE%A1%E7%90%86%E4%BC%99%E4%BC%B4%E7%9A%84%E6%8F%92%E4%BB%B6%E5%92%8C%E6%8A%80%E8%83%BD)
- **豆包普通聊天**。若当前对话只有文字或附件入口，可直接用下方「候选复核提示词」。将商品描述和已经取得的候选标题贴进新对话即可。搜图和 Excel 回填在本地完成。

## DeepSeek

- **DeepSeek Harness**。将 ZIP 解压，在项目根目录形成 `.dsh/skills/amazon-to-1688-sourcing/SKILL.md`，同级保留 `scripts/`、`assets/` 和 `references/`。从该项目打开 Harness 会话，先让它读取此技能并列出三个脚本。会话可运行本地 Python 并打开可见浏览器时，发送下方找货源示例。[DeepSeek Harness 技能发现规则](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/skills.md)
- **DeepSeek 网页或 App**。打开新对话，粘贴「候选复核提示词」和已采集的商品资料。收到结果后按行号核对候选 ID，再交给本地脚本回填。[DeepSeek 网页入口](https://chat.deepseek.com/)

## 找货源示例

将示例中的文件名、工作表、行号和列号换成实际值。执行环境需能运行 Python 并弹出浏览器，依赖安装见 [SKILL.md](../SKILL.md)。遇到登录或验证时，由操作者在窗口中完成。

> 使用 amazon-to-1688-sourcing 处理工作目录中的「选品.xlsx」，工作表为「SKU进度总览」，只处理第 2 至 4 行。D 列的描述含 ASIN，E/F/G 分别放 1688 链接、主图缩略图和状态。已有有效链接的行只补图。请逐行复核，规格有差异的单列说明，缺图或验证未完成的行保留原值。另存为「选品-已复核.xlsx」，列出需我确认的行号和原因。

## 候选复核提示词（普通聊天可直接复制）

从原表复制行号、商品描述与关键规格，从本地 `research_result.json` 复制该行的 `keywords` 及 `top3` 中的 `id` 和 `t`（标题）。也可在 1688 手动以图搜图后提供候选。每行的商品资料与候选放在一起，保留 ID 的完整数字串。

> 请逐行复核下面的 1688 候选。先看品类和核心用途，再比材质、规格、数量，并区分整件和配件。只可选择本行提供的 ID。输出「行号｜判定｜候选 ID｜依据或缺失项」。同品类同用途且关键规格一致为 match，已确认有规格差异为 partial，全部明确不符为 mismatch；证据不足写“待补证”。后两种的候选 ID 留空。
>
> 第 ___ 行；原商品描述及规格：___；中文关键词：___。
> 候选 1 的 ID 和标题：___；候选 2 的 ID 和标题：___。

**回填示例。** 假设第 2 行选中一个已提供的 ID、第 3 行候选全部不符、第 4 行缺图。以下命令从解压后的技能目录运行，假设工作文件也在该目录。将示意 ID 换成本行的真实候选；已判定的第 2、3 行写入副本，第 4 行不在写入范围内。

```sh
python scripts/fill_sheet.py --src "选品.xlsx" --out "选品-已复核.xlsx" --sheet "SKU进度总览" --research research_result.json --start 2 --end 3 --accept 2:123456789012 --reject 3 --images-dir images
```

原脚本会处理 `--start` 到 `--end` 中的**每一行**，包括未列在 `--accept` 或 `--reject` 的行。若已复核行不连续，按连续区间分批写入，每批以刚生成的副本为输入，另存下一个副本。有原链接且只需补图的行用 `--keep 行号`。把采纳的 `partial` 随副本单列给用户核对。手工搜图时，可准备内容为 `{}` 的 `research_result.json`，用显式行号和已核对的候选 ID 回填。
