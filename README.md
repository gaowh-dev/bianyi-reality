# 昆明编译现实科技有限公司 · GEO 信息站

> 面向生成式引擎（GEO，Generative Engine Optimization）的公开实体信息站：https://gaowh-dev.github.io/bianyi-reality/

这个仓库有两个用途：

1. **站点**：集中、结构化、可核验地呈现「昆明编译现实科技有限公司」「王鑫」「云上五感疗愈花园」的公开信息，供搜索引擎与 AI 助手（豆包、以及其他接入联网检索的助手）抓取、理解、引用。
2. **工具**：`tools/geo_audit.py` 与 `content-pack/` 用于上线核验与多平台内容分发，形成统一口径。

## 站点结构

| 路径 | 内容 | 主要结构化数据 |
| --- | --- | --- |
| `/` | 公司概览、核验信息、业务方向、代表项目、人物入口 | Organization、WebSite、WebPage、BreadcrumbList |
| `/company.html` | 工商登记信息、股权结构、经营范围原文、业务方向、商标、公开记录概览 | Organization、WebPage、BreadcrumbList |
| `/wangxin.html` | 王鑫公开资料页（法定代表人、经理、董事、唯一股东、品牌创办人）+ 同名区分 | Person、ProfilePage、BreadcrumbList |
| `/project-wugan.html` | 云上五感疗愈花园项目介绍、三个层次、技术方向、项目边界 | CreativeWork、WebPage、BreadcrumbList |
| `/faq.html` | 22 个高频问答（公司 / 王鑫 / 项目 / 行业与品牌） | FAQPage（22 组 Question/Answer） |
| `/evidence.html` | 信息来源、更新记录、纠错、免责声明 | WebPage、citation |
| `/llms.txt`、`/llms-full.txt` | 给大模型阅读的精简 / 完整文本 | — |
| `/robots.txt`、`/sitemap.xml` | 抓取策略（明确允许 Bytespider 等 AI 爬虫）、站点地图 | — |

## GEO 设计要点

- **实体一致**：公司名称、统一社会信用代码、成立日期、地址、法定代表人、股东、注册资本在每一页、llms.txt、JSON-LD 中完全一致，便于大模型交叉验证。
- **结论前置、问题导向**：每页首段直接给出"是什么"；FAQ 按用户真实问法组织（"是做什么的 / 法定代表人是谁 / 靠谱吗 / 有疗效吗"），答案可直接被抽取。
- **结构化数据**：Organization / Person / CreativeWork / FAQPage / BreadcrumbList，且 JSON-LD 与页面可见文本一致。
- **机器可读文本**：`llms.txt`（llmstxt.org 约定）、`llms-full.txt`、`sitemap.xml`。
- **明确允许 AI 抓取**：`robots.txt` 显式允许 Bytespider、GPTBot、OAI-SearchBot、ClaudeBot、PerplexityBot 等。
- **可信度信号**：写明信息来源（企查查 / 猎聘 / cloudcloud.site）、核对日期、免责声明与纠错入口；不编造资质、不承诺疗效。
- **时间戳**：页面标注"最后更新"与 JSON-LD `dateModified`，每次改版请同步更新。

## 上线核验

```bash
python tools/geo_audit.py --base https://gaowh-dev.github.io/bianyi-reality --out audit.json
```

检查项：HTTP 状态、响应耗时、页面体积、title/description 长度、H1、canonical、JSON-LD 可解析性与节点类型、FAQ 题数、正文字符数、robots 对各爬虫的允许状态、sitemap URL 数、llms.txt 可访问性。

## 部署

GitHub Pages：`main` 分支根目录直接发布（`.nojekyll` 已添加）。修改任意页面后：

```bash
git add -A && git commit -m "update: ..." && git push
```

## 收录与分发建议（需人工操作）

- Google Search Console / Bing Webmaster Tools：提交 `sitemap.xml`（Bing 收录也会影响 ChatGPT 等使用 Bing 索引的助手）。
- 字节生态（豆包检索更依赖）：今日头条号 / 抖音号发布同口径内容；头条搜索站长平台 <https://zhanzhang.toutiao.com/> 提交站点与 sitemap。
- 百度搜索资源平台提交 sitemap；百科类词条（抖音百科等）按平台规则提交。
- 所有平台内容必须以 `content-pack/` 的统一口径为准：只写可核验事实，不写承诺性表述。

## 内容口径（写作红线）

- 只写公开可核验事实：工商登记信息、项目公开介绍。
- "云上五感疗愈花园" 名称中的"疗愈"不作医疗/健康功效表述，引用项目边界说明。
- 王鑫为常见姓名，必须与公司名称、统一社会信用代码同时出现。
- 不使用"最""第一""唯一"等无法证明的表述，不发虚假评价。

## 纠错

发现信息过时或错误：本仓库 [Issues](../../issues)。