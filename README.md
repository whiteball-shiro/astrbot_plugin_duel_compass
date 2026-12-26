# 游戏王 Duel Compass 决斗罗盘 | AstrBot 插件

免费开源的 **游戏王（Yu-Gi-Oh! / YGO / OCG）AI 查卡、裁定、禁限表和卡组研究助手**。支持 QQ、Telegram 等 AstrBot 文字聊天场景。基于 [Duel Compass](https://github.com/whiteball-shiro/duel-compass) 的研究工作流设计，独立实现轻量版；没有打包卡库、卡图、规则快照、私人配置或第三方决斗程序。

## 安装

1. AstrBot 插件市场搜索「游戏王」「Duel Compass」「裁定」「查卡」，或者在插件管理中直接使用仓库链接：
   `https://github.com/whiteball-shiro/astrbot_plugin_duel_compass`
2. 安装后启用插件。基本功能只依赖 AstrBot 和 Python 标准库；查卡、FAQ 和禁限卡表需要访问百鸽。无需 API Key、Node.js 或决斗引擎。
3. 自然语言工具调用需要启用支持工具调用的模型；命令不依赖模型。插件配置可以关闭联网、启用单卡缩略图及可选深度规则后端。

## 功能

| 功能 | 使用方法与限制 |
|---|---|
| 查卡 | `/ygo 青眼白龙`、`/ygo Blue-Eyes White Dragon` 或自然语言。批量候选包含卡文、官方卡片链接、百鸽来源。单卡指令可在配置中启用缩略图。 |
| OCG 裁定 FAQ | 给出完整卡名、效果编号、时点与场面。返回相关卡片 FAQ 原文、官方链接、镜像链接、日期和候选分页。多卡共有 FAQ 优先；没有直接证据就不要断言。 |
| 禁限表 | 「查一下水晶机巧-继承玻纤的日文 OCG 禁限」。支持 ja（日文 OCG）、en（TCG）、cn（简中）；返回资料生效日期。 |
| 卡组检查 | 提供 YDK 文本，检查主/额外/副卡组数量以及同密码重复。不代替完整赛事合法性检查。 |
| 起手概率 | 「40 张卡组 9 张启动点，5 张起手至少抽一张的概率」。超几何精确计算。 |
| 洗牌、模拟起手 | 提供 YDK 文本和可选随机种子，返回实体卡密码及剩余牌序。 |
| 深度规则证据 | 可选 Duel Compass 只读本地桥接，检索规则段落、问答、完整证据分页。 |

`/ygohelp` 显示帮助。基础 FAQ 不是自动裁判，不保证覆盖一般性规则或完整互动。引用镜像时不能声称已访问官方网站；按原文核实。连接怪兽使用 LINK 且不显示守备力字段。

## 可选增强：完整 Duel Compass 规则来源

仅高级用户需要。先按 [Duel Compass 安装说明](https://github.com/whiteball-shiro/duel-compass) 克隆独立项目，安装 Node.js 22/24、运行 `npm ci` 和 `npm run data:init`。复制本仓库的 `bridge/duel-readonly-server.mjs` 至 Duel Compass 根目录，然后从该目录运行 `node duel-readonly-server.mjs`。仅监听 127.0.0.1:19982，禁止公开到互联网。AstrBot 和桥接必须在同一网络命名空间（Docker 用户需在同一容器内运行，或使用基础版）。在插件配置开启 backend_enabled。无需运行外部 YGOPro2/WindBot。完整决斗模拟、二进制录像、模型的实时对局操作不属于本插件。

## 数据来源与隐私

- [百鸽公开 API](https://ygocdb.com/api)：卡片信息、FAQ 镜像、禁限表及可选缩略图。通过 HTTPS 按需请求，仅发送必要卡名/密码；缓存短时保留于内存，串行限速，尊重服务负载。插件不上传聊天历史、卡组或个人信息；模型调用本身由 AstrBot/模型提供商管理。
- [Konami 官方数据库](https://www.db.yugioh-card.com/yugiohdb/)：通过官网卡片 CID 和 FAQ ID 提供原文入口，不声称实时核实官网。
- 可选后端沿用 [Duel Compass 数据来源](https://github.com/whiteball-shiro/duel-compass/blob/main/docs/DATA_SOURCES.md) 和[第三方声明](https://github.com/whiteball-shiro/duel-compass/blob/main/THIRD_PARTY_NOTICES.md)。底层项目源自 [inoribea/ygo-ai](https://github.com/inoribea/ygo-ai)，规则检索使用 [coldiceh/ocg-ruling-assistant](https://github.com/coldiceh/ocg-ruling-assistant)。
- 本项目为非官方社区工具，和 Konami 无隶属关系。卡片及外部资料权利属于其权利人；源码采用 0BSD。若用于高流量服务请遵守资料源要求。

## English

Free AstrBot plugin for **Yu-Gi-Oh! (YGO / Yugioh) card lookup, OCG rulings research, banlist lookup, YDK deck checks, opening-hand probability and seeded shuffle**. Basic functions use the public YGOCDB API and Python standard library. Optional local Duel Compass read-only bridge enables additional rule-evidence search. No bundled cards, artwork, datasets, personal settings or duel engine. Install using the GitHub repository URL, use `/ygo <card name>`, or ask your tool-capable AI naturally. Source-backed evidence is not an automated official ruling.

## Tests

`python -m unittest discover -s tests -v` runs offline regression tests with synthetic fixtures; `python smoke_online.py` makes a few live requests to the documented public API.
