import asyncio
from core import Source


async def main():
    source = Source()
    cards = await source.search("89631139", 1)
    assert cards[0]["id"] == 89631139
    cards = await source.search("50588353", 1)
    assert cards[0]["link"] == 2 and "def" not in cards[0]
    faq = await source.faq("50588353")
    assert faq["evidence"] and faq["evidence"][0]["official_url"]
    limits = await source.banlist("50588353")
    assert limits["effective_date"] and 0 <= limits["max_copies_by_list"] <= 3
    print("Four live API checks passed")


if __name__ == "__main__":
    asyncio.run(main())
