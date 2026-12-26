"""Bounded, read-only card research and offline deck mathematics."""

import asyncio
from collections import Counter, OrderedDict
from html.parser import HTMLParser
import json
import math
import random
import re
import time
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler

API = "https://ygocdb.com/api/v0"
OFFICIAL = "https://www.db.yugioh-card.com/yugiohdb"
MAX_RESPONSE = 4 * 1024 * 1024
NAME_KEYS = (
    "sc_name",
    "cn_name",
    "md_name",
    "nwbbs_n",
    "cnocg_n",
    "jp_name",
    "en_name",
)
RULING_INSTRUCTION = "FAQ 是候选证据，不是自动裁定。核对卡片、效果编号、发动条件、时点和场面；引用具体官方链接及镜像。证据不足或冲突时明确无法确定。镜像不等于已实时访问官网。"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _request(url, payload=None, timeout=12, local=False):
    headers = {"User-Agent": "DuelCompass-AstrBot/0.1", "Accept": "application/json"}
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    if body is not None:
        headers["Content-Type"] = "application/json"
    opener = build_opener(NoRedirect(), *([ProxyHandler({})] if local else []))
    with opener.open(Request(url, data=body, headers=headers), timeout=timeout) as resp:
        raw = resp.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError("来源响应过大")
    return json.loads(raw)


class Source:
    def __init__(self):
        self.cache = OrderedDict()
        self.lock = asyncio.Lock()
        self.last = 0.0

    async def get(self, path, params=None, ttl=300):
        url = API + path + ("?" + urlencode(params) if params else "")
        async with self.lock:
            now = time.monotonic()
            if url in self.cache and self.cache[url][0] > now:
                self.cache.move_to_end(url)
                return self.cache[url][1]
            await asyncio.sleep(max(0, 0.5 - (now - self.last)))
            self.last = time.monotonic()
            result = await asyncio.to_thread(_request, url)
            self.cache[url] = (time.monotonic() + ttl, result)
            while len(self.cache) > 128:
                self.cache.popitem(last=False)
            return result

    async def search(self, query, limit=5):
        query = clean_query(query)
        data = await self.get("/", {"search": query})
        rows = data.get("result", [])
        return [card_view(row) for row in rows[: bounded_int(limit, 1, 10)]]

    async def resolve(self, name):
        name = clean_query(name)
        rows = (await self.get("/", {"search": name})).get("result", [])
        exact = [
            row
            for row in rows
            if (name.isdigit() and str(row.get("id")) == name.lstrip("0"))
            or any(normalize(row.get(k, "")) == normalize(name) for k in NAME_KEYS)
        ]
        if len(exact) != 1:
            return None, [card_view(row) for row in rows[:5]]
        return exact[0], []

    async def details(self, card_id):
        if not re.fullmatch(r"[0-9]{1,9}", str(card_id)):
            raise ValueError("无效卡片密码")
        return await self.get("/card/" + str(card_id), {"show": "all"})

    async def faq(self, names, offset=0):
        names = split_names(names)
        offset = bounded_int(offset, 0, 10000)
        cards, unresolved, evidence, supplements = [], [], {}, []
        for name in names:
            row, candidates = await self.resolve(name)
            if row is None:
                unresolved.append({"input": name, "candidates": candidates})
                continue
            detail = await self.details(row["id"])
            cards.append(card_view(detail))
            for faq in detail.get("faqs", []):
                fid = str(faq.get("fid", ""))
                if not fid.isdigit():
                    continue
                if fid not in evidence:
                    evidence[fid] = {
                        "faq_id": fid,
                        "date": faq.get("date"),
                        "title": strip_html(faq.get("title", "")),
                        "question": strip_html(faq.get("question", "")),
                        "answer": strip_html(faq.get("answer", "")),
                        "source_authority": "official FAQ via YGOCDB mirror",
                        "official_url": OFFICIAL
                        + "/faq_search.action?ope=5&fid="
                        + fid
                        + "&request_locale=ja",
                        "mirror_url": "https://ygocdb.com/faq/" + fid,
                        "matched_cards": [],
                    }
                evidence[fid]["matched_cards"].append(card_view(row)["name"])
            supp = detail.get("supplement")
            if isinstance(supp, dict) and supp.get("text"):
                supplements.append(
                    {
                        "card": card_view(row)["name"],
                        "date": supp.get("date"),
                        "text": strip_html(supp["text"]),
                        "mirror_url": "https://ygocdb.com/card/" + str(row["id"]),
                    }
                )
        ordered = sorted(
            evidence.values(),
            key=lambda row: (len(set(row["matched_cards"])), row["date"] or ""),
            reverse=True,
        )
        # Each page retains source URLs and flags any clipped passage. The full original is linked.
        page = ordered[offset : offset + 5]
        for row in page:
            row["truncated"] = any(len(row[k]) > 3500 for k in ("question", "answer"))
            for k in ("question", "answer"):
                row[k] = row[k][:3500]
        for row in supplements:
            row["truncated"] = len(row["text"]) > 2000
            row["text"] = row["text"][:2000]
        return {
            "cards": cards,
            "unresolved": unresolved,
            "evidence": page,
            "total": len(ordered),
            "next_offset": offset + 5 if offset + 5 < len(ordered) else None,
            "supplements": supplements,
            "instruction": RULING_INSTRUCTION,
        }

    async def banlist(self, name, region="ja"):
        region = region.lower().strip()
        if region not in ("ja", "en", "cn"):
            raise ValueError("地区仅支持 ja（日文 OCG）、en（TCG）、cn（简中）")
        row, candidates = await self.resolve(name)
        if row is None:
            return {"unresolved": name, "candidates": candidates}
        lists = await self.get("/limits.json", ttl=1800)
        current = lists[region]
        cid = str(row.get("cid", ""))
        if not cid.isdigit() or int(cid) <= 0:
            return {"card": card_view(row), "error": "缺少官方 CID，无法核实"}
        cap = next(
            (
                n
                for key, n in (("forbidden", 0), ("limited", 1), ("semi_limited", 2))
                if cid in current[key]
            ),
            3,
        )
        return {
            "card": card_view(row),
            "region": region,
            "effective_date": current["date"],
            "max_copies_by_list": cap,
            "source": API + "/limits.json",
            "note": "百鸽当前表；未列入限制不等于该卡在对应赛制已发售或可用。核实赛事官方规则。",
        }

    async def backend(self, payload):
        return await asyncio.to_thread(
            _request,
            "http://127.0.0.1:19982/execute",
            {"name": "queryRulings", "input": payload},
            75,
            True,
        )


def bounded_int(value, lo, hi):
    if isinstance(value, bool) or isinstance(value, float) and not value.is_integer():
        raise ValueError("需要整数")
    n = int(value)
    if not lo <= n <= hi:
        raise ValueError(f"参数范围为 {lo} 至 {hi}")
    return n


def clean_query(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 120:
        raise ValueError("卡名或密码长度应为 1–120 字符")
    return value.strip()


def split_names(value):
    if not isinstance(value, str) or len(value) > 600:
        raise ValueError("卡名列表过长")
    names = list(
        dict.fromkeys(clean_query(x) for x in re.split(r"[;；\n]", value) if x.strip())
    )
    if not 1 <= len(names) <= 4:
        raise ValueError("一次提供 1–4 个完整卡名，以分号分隔")
    return names


def normalize(value):
    return re.sub(
        r"[\s\-‐‑–—－・·]", "", unicodedata.normalize("NFKC", str(value)).casefold()
    )


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "p", "li"):
            self.parts.append("\n")


def strip_html(value):
    parser = TextParser()
    parser.feed(str(value or ""))
    return "".join(parser.parts).strip()


def card_view(row):
    cid, card_id = row.get("cid"), row.get("id")
    text, data = row.get("text", {}), row.get("data", {})
    view = {
        "name": row.get("sc_name") or row.get("cn_name") or row.get("en_name"),
        "id": card_id,
        "cid": cid,
        "jp_name": row.get("jp_name"),
        "en_name": row.get("en_name"),
        "type_text": text.get("types"),
        "effect": text.get("desc"),
        "pendulum_effect": text.get("pdesc"),
        "source": "https://ygocdb.com/card/" + str(card_id),
    }
    if str(cid).isdigit() and int(cid) > 0:
        view["official_url"] = (
            OFFICIAL
            + "/card_search.action?ope=2&cid="
            + str(cid)
            + "&request_locale=ja"
        )
    if str(card_id).isdigit():
        view["image_url"] = (
            "https://cdn.233.momobako.com/ygoimg/ygopro/" + str(card_id) + ".webp!half"
        )
    typ = int(data.get("type", 0))
    if typ & 1:
        view["atk"] = data.get("atk")
        if typ & 0x4000000:
            view["link"] = int(data.get("level", 0)) & 255
        else:
            view["def"] = data.get("def")
    return view


def odds(deck_size, targets, hand_size=5, minimum=1):
    n = bounded_int(deck_size, 1, 100)
    k = bounded_int(targets, 0, n)
    h = bounded_int(hand_size, 0, n)
    m = bounded_int(minimum, 0, h)
    total = math.comb(n, h)
    counts = {
        i: math.comb(k, i) * math.comb(n - k, h - i)
        for i in range(max(0, h - (n - k)), min(k, h) + 1)
    }
    return {
        "deck_size": n,
        "targets": k,
        "hand_size": h,
        "minimum": m,
        "probability": sum(v for i, v in counts.items() if i >= m) / total,
        "distribution": {i: v / total for i, v in counts.items()},
        "assumption": "随机不放回抽样，同一实体卡只计一次，不考虑检索或额外抽卡",
    }


def parse_ydk(value):
    if not isinstance(value, str) or len(value) > 12000:
        raise ValueError("卡组文本过长")
    zones = {"main": [], "extra": [], "side": []}
    zone = None
    for line in value.splitlines():
        line = line.strip()
        if not line or line.startswith("#created"):
            continue
        if line in ("#main", "#extra", "!side"):
            zone = line[1:]
        elif zone and re.fullmatch(r"[0-9]{1,9}", line):
            zones[zone].append(str(int(line)))
        else:
            raise ValueError("请提供标准 YDK 文本（#main、#extra、!side 与卡片密码）")
    if not zones["main"] or sum(map(len, zones.values())) > 150:
        raise ValueError("主卡组为空或卡片过多")
    return zones


def audit(value):
    zones = parse_ydk(value)
    sizes = {k: len(v) for k, v in zones.items()}
    problems = []
    if not 40 <= sizes["main"] <= 60:
        problems.append("主卡组不在 40–60 张范围")
    for zone in ("extra", "side"):
        if sizes[zone] > 15:
            problems.append(zone + " 超过 15 张")
    for card, count in Counter(x for v in zones.values() for x in v).items():
        if count > 3:
            problems.append(f"密码 {card} 跨区共 {count} 张，超过通常上限 3")
    return {
        "sizes": sizes,
        "issues": problems,
        "note": "仅检查卡片密码和常规数量，不判断赛制、异画同名、卡种、禁限或合法性",
    }


def opening(value, hand_size=5, seed=""):
    deck = parse_ydk(value)["main"]
    h = bounded_int(hand_size, 0, len(deck))
    if len(str(seed)) > 100:
        raise ValueError("随机种子过长")
    rng = random.Random(str(seed)) if str(seed) else random.SystemRandom()
    rng.shuffle(deck)
    return {"hand": deck[:h], "remaining": deck[h:], "seed": str(seed) or None}
