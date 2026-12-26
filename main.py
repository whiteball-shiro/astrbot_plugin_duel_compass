import json

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, register
import astrbot.api.message_components as Comp

from .core import Source, audit, opening, odds, split_names, RULING_INSTRUCTION


@register(
    "astrbot_plugin_duel_compass",
    "whiteball-shiro",
    "游戏王 Duel Compass 查卡、裁定和卡组工具",
    "0.1.0",
)
class DuelCompass(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        self.source = Source()

    @staticmethod
    def encode(data):
        return json.dumps(data, ensure_ascii=False)

    async def online(self, function, *args):
        if not self.config.get("online_lookup", True):
            return {"ok": False, "error": "管理员已禁用在线查询"}
        try:
            return {"ok": True, "data": await function(*args)}
        except Exception as exc:
            logger.warning("Duel Compass source unavailable: %s", type(exc).__name__)
            return {
                "ok": False,
                "error": str(exc)[:160]
                if isinstance(exc, ValueError)
                else "资料源暂时不可用，请稍后重试",
            }

    @filter.llm_tool(name="duel_compass_cards")
    async def cards(self, event: AstrMessageEvent, query: str, limit: int = 5) -> str:
        """查找游戏王 Yu-Gi-Oh 卡片（卡名、密码、效果关键词）。仅用于游戏王，返回候选、卡文和来源；连接怪兽没有 DEF。

        Args:
            query(string): 卡名、密码或关键词
            limit(number): 结果上限 1–10
        """
        return self.encode(await self.online(self.source.search, query, limit))

    @filter.llm_tool(name="duel_compass_faq")
    async def faq(
        self, event: AstrMessageEvent, card_names: str, offset: int = 0
    ) -> str:
        """检索游戏王 OCG 卡片 FAQ 原文、补充说明、官方链接及镜像。候选不等于直接裁定；需要核实完整条件，无法确定时不要猜测。

        Args:
            card_names(string): 1–4 个完整卡名或密码，以分号分隔
            offset(number): FAQ 分页起始位置，初次为 0
        """
        return self.encode(await self.online(self.source.faq, card_names, offset))

    @filter.llm_tool(name="duel_compass_ruling_research")
    async def ruling(
        self,
        event: AstrMessageEvent,
        question: str,
        card_names: str,
        evidence_id: str = "",
        offset: int = 0,
    ) -> str:
        """游戏王 OCG 深度规则证据检索（可选 Duel Compass 后端）；未启用时使用卡片 FAQ。不能用引擎结果冒充官方裁定。

        Args:
            question(string): 完整场面、效果、时点与具体裁定问题
            card_names(string): 1–4 个完整卡名，以分号分隔
            evidence_id(string): 后端返回的证据 ID，读取原文时填写
            offset(number): 读取原文或 FAQ 的分页起点
        """
        try:
            if (
                not 0 <= int(offset) <= 10000
                or len(question) > 800
                or len(evidence_id) > 200
            ):
                raise ValueError("参数长度或范围不正确")
            if not self.config.get("backend_enabled", False):
                if evidence_id:
                    return self.encode({"ok": False, "error": "后端未启用"})
                return self.encode(
                    await self.online(self.source.faq, card_names, offset)
                )
            if not self.config.get("online_lookup", True):
                return self.encode({"ok": False, "error": "管理员已禁用在线查询"})
            payload = (
                {
                    "action": "get",
                    "evidenceId": evidence_id,
                    "offset": int(offset),
                    "maxChars": 6000,
                }
                if evidence_id
                else {
                    "action": "search",
                    "query": question,
                    "cardNames": split_names(card_names),
                    "ruleset": "OCG",
                    "live": True,
                    "limit": 3,
                }
            )
            result = await self.source.backend(payload)
            encoded = self.encode(result)
            if len(encoded) > 48000:
                return self.encode(
                    {"ok": False, "error": "证据过大，请分卡检索或读取特定证据 ID"}
                )
            return self.encode({"backend": result, "instruction": RULING_INSTRUCTION})
        except Exception as exc:
            logger.warning("Duel Compass optional backend: %s", type(exc).__name__)
            return self.encode(
                {"ok": False, "error": "后端未启动或请求无效；可改用 duel_compass_faq"}
            )

    @filter.llm_tool(name="duel_compass_banlist")
    async def banlist(
        self, event: AstrMessageEvent, card_name: str, region: str = "ja"
    ) -> str:
        """查询游戏王当前禁限表及生效日期，区分 OCG/TCG/简中，不代表卡片已发售。

        Args:
            card_name(string): 完整卡名或密码
            region(string): ja（日文 OCG）、en（TCG）、cn（简中）
        """
        return self.encode(await self.online(self.source.banlist, card_name, region))

    @filter.llm_tool(name="duel_compass_odds")
    async def probability(
        self,
        event: AstrMessageEvent,
        deck_size: int,
        targets: int,
        hand_size: int = 5,
        minimum: int = 1,
    ) -> str:
        """精确计算游戏王起手抽到目标卡至少指定张数的超几何概率，不放回抽样。

        Args:
            deck_size(number): 主卡组张数
            targets(number): 目标卡的实体总张数（不重复计算）
            hand_size(number): 起手张数
            minimum(number): 至少抽到的目标张数
        """
        return self.offline(odds, deck_size, targets, hand_size, minimum)

    @filter.llm_tool(name="duel_compass_deck_audit")
    async def deck_audit(self, event: AstrMessageEvent, ydk: str) -> str:
        """检查游戏王 YDK 卡组的各区张数和同密码重复；不会声称完整合法。

        Args:
            ydk(string): 用户提供的完整 YDK 文本
        """
        return self.offline(audit, ydk)

    @filter.llm_tool(name="duel_compass_opening")
    async def shuffle(
        self, event: AstrMessageEvent, ydk: str, hand_size: int = 5, seed: str = ""
    ) -> str:
        """洗牌并模拟游戏王起手，返回手牌密码和余下牌序；可设置种子复现。

        Args:
            ydk(string): 用户提供的完整 YDK 文本
            hand_size(number): 起手张数
            seed(string): 可选的随机种子
        """
        return self.offline(opening, ydk, hand_size, seed)

    def offline(self, function, *args):
        try:
            return self.encode({"ok": True, "data": function(*args)})
        except (TypeError, ValueError, OverflowError) as exc:
            return self.encode({"ok": False, "error": str(exc)})

    @filter.command("ygo")
    async def command_card(self, event: AstrMessageEvent, query: str = ""):
        """游戏王卡片搜索。"""
        event.stop_event()
        # Use the entire command suffix, including spaces in English/card names.
        query = event.message_str.strip().split(maxsplit=1)
        if len(query) < 2:
            yield event.plain_result("用法：/ygo 青眼白龙；/ygo Blue-Eyes White Dragon")
            return
        result = await self.online(self.source.search, query[1], 5)
        if not result["ok"]:
            yield event.plain_result(result["error"])
            return
        if not result["data"]:
            yield event.plain_result("未找到匹配卡片")
            return
        lines = []
        for card in result["data"]:
            lines.extend(
                [
                    f"{card['name']} [{card['id']}]",
                    card.get("type_text") or "",
                    card.get("effect") or "",
                    card["source"],
                    "",
                ]
            )
        if len(result["data"]) == 1 and self.config.get("send_images", False):
            card = result["data"][0]
            if card.get("image_url"):
                yield event.chain_result(
                    [
                        Comp.Plain("\n".join(lines)),
                        Comp.Image.fromURL(card["image_url"]),
                    ]
                )
                return
        yield event.plain_result("\n".join(lines))

    @filter.command("ygohelp")
    async def help_command(self, event: AstrMessageEvent):
        event.stop_event()
        yield event.plain_result(
            "Duel Compass 决斗罗盘\n/ygo 卡名或密码：查卡\n自然语言：查裁定、禁限表、YDK 卡组、起手概率或模拟洗牌。\n裁定需核对来源；可在插件设置中启用可选后端。"
        )
