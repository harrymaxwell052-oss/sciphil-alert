# 科哲文献雷达 v1.2

基于 [pkui1mpression-design/Journal-alert](https://github.com/pkui1mpression-design/Journal-alert) 改造，保留上游 MIT 许可证。

## 本次更新

- 取消数值评分、分数排序和推荐等级；关键词只用于分类，不筛掉未命中论文。
- AI4MATH为首位重点专区，配置225个中英文关键词，覆盖数学、自动定理证明、Lean/Coq、形式化、数学发现、AI4S、知识生成、AI辅助科研等。
- 期刊支持多选：一个、多个或全部；所选期刊之间为“或”，与月份/主题/搜索条件之间为“且”。
- 按本站首次收录月份筛选，并与期刊和主题组合使用。这个月份不是文章出版月份。
- 一键加星，独立“我的收藏”页面。收藏保存论文完整元数据快照，文章移出历史列表后仍可阅读。
- 收藏支持JSON导出、导入合并；日期排序和主题分区保留，默认主题分区将AI4MATH放在首位。

## 使用与升级

需要Python 3.10以上，无第三方依赖。解压后双击Mac的 `update.command`。它先离线重建已有页面，再尝试联网抓取。
若无法双击，在项目目录运行：

```sh
python3 run.py --cards
python3 run.py --once --no-push
open docs/index.html
```

升级已有项目：替换 `config.json`、`run.py`、整个 `jalert/`、`update.command` 和 `.github/workflows/daily.yml`，保留你原来的 `reports/` 和 `state/`。
然后运行 `python3 run.py --cards`，旧论文会按新词表重新分类，并生成 `docs/index.html` 和 `docs/favorites.html`。
旧日报中的历史评分不改写；旧库中的字段仅为兼容保留，新版不计算或展示评分。
也可以在一个新文件夹重新运行，保留旧文件夹作备份。

## AI4MATH分类

225个关键词见 `config.json` 第一组。这是宽口径的研究关注集，追求线索召回，命中不等于论文直接研究AI4MATH，也不代表论文质量。
主要覆盖：

| 范围 | 示例 |
|---|---|
| 数学基础与哲学 | mathematics、数学、数学哲学、数学知识、数学理解、数学实践 |
| 证明和形式化 | theorem proving、autoformalization、formal verification、证明助手、数学形式化 |
| 系统和项目 | Lean、Coq、Rocq、Isabelle、mathlib、AlphaProof、AlphaGeometry、FunSearch |
| 数学发现与推理 | conjecture generation、mathematical discovery、symbolic reasoning、数学创造 |
| AI4S与科研 | AI4S、AI4Science、AI-assisted research、scientific discovery、科学智能、科研自动化 |
| 知识生成 | knowledge production、epistemic automation、知识生成方式、知识生产、人机协同科研 |

其他八类：科学解释与因果；模型、模拟与表征；证据、确证与实在论；概率与决策；人工智能哲学；技术哲学；科学技术史；科技伦理。
一篇论文可以有多标签。主色按配置中第一个命中的主题确定，不代表主题占比或质量。

## 收藏与数据

收藏在当前浏览器的当前站点/路径下保存，不上传、不跨设备同步。清理网站数据、使用隐私模式、换浏览器或改变本地文件路径可能影响持久保存。
建议定期在“我的收藏”导出JSON备份，换设备后再导入。
收藏页入口是 `index.html#favorites`；`favorites.html` 会转到这一收藏视图，以避免本地文件模式在两个HTML文件之间隔离存储。
收藏页与全部论文页共用筛选控件；导入合并不会清空现有收藏。
月筛选只能显示已有历史数据的月份，不会自动补齐之前未收录的全部期刊历史。

## 期刊与数据源

国际五刊：BJPS、Philosophy of Science、Synthese、Studies in History and Philosophy of Science、Philosophy & Technology。
默认从Crossref抓取近30天；单次最多200条，窗口超过200条时仍需要分页完善。OpenAlex默认关闭。
中文三刊使用用户提供的CNKI RSS：

- 自然辩证法通讯：https://rss.cnki.net/knavi/rss/ZRBT?pcode=CJFD,CCJD
- 自然辩证法研究：https://rss.cnki.net/knavi/rss/ZRBZ?pcode=CJFD,CCJD
- 科学技术哲学研究：https://rss.cnki.net/knavi/rss/KXBZ?pcode=CJFD,CCJD

中文源保留当前RSS条目，不用30天日期窗丢弃双月刊或无精确日期论文。缺少出版日期显示“未知”，摘要或DOI不提供时不编造。
所有源失败会返回错误并保留历史内容；个别源失败可在终端或日报的数据源状态中查看。

## 每日更新与网页部署

1. 将项目上传到你自己的GitHub仓库，包括隐藏目录 `.github/`。
2. Settings → Pages → Source选择 **GitHub Actions**。
3. Actions启用“科哲文献雷达 · 每日更新”，手动Run workflow验证。
4. 在Pages页面打开实际返回的网站地址。

工作流配置为北京时间每天07:30运行，GitHub调度可能延迟。这里提供的是配置代码，上传启用后才真正定时运行。
推送接口保留，默认关闭。当前没有替你创建GitHub仓库、发布线上站点或启用线上定时任务。

## 验证

```sh
python3 -m unittest discover -s tests -v
node --test tests/client.test.js
```

已验证旧日报兼容、取消评分、九类配色、AI4MATH关键词、中文RSS解析样例、去重、摘要完整性、全源失败保护；
以及期刊多选/月份/主题/搜索组合、收藏持久化与取消、备份格式、归档快照和页面事件。
网页交互使用离线DOM测试环境验证，真实浏览器视觉布局尚未验证。
当前开发环境无法连接外网；CNKI RSS和实际期刊抓取的实时连通性、在线部署仍需联网验证。

## 上游来源

用户于2026-11-28提供的Journal-alert-main源码压缩包。未复制上游大气环境旧日报、数据库或网站数据；许可证见LICENSE。
