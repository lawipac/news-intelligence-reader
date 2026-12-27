"""Synthetic-only pronunciation workbench. Never mount on a dev or live source."""

import asyncio
import re
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, model_validator

from .audio_cache import validate

GROUPS = [
    (
        "Retail",
        "顾客可以参加{}的周末活动。",
        "Boxing Day|Black Friday|Cyber Monday|Click and Collect|Blue Sky|City Market|Green Park|Fresh Food|Summer Sale|Studio One",
    ),
    (
        "Technology",
        "实验室正在测试{}的新功能。",
        "AI|OpenAI|ChatGPT|Windows|Android|NVIDIA|Microsoft|Apple|iPhone 17|WiFi",
    ),
    (
        "Organisations",
        "展览介绍了{}的最新项目。",
        "MRI Software|BBC|NASA|ASX|UNESCO|WHO|ABC|UNICEF|World Bank|Red Cross",
    ),
    (
        "Australia",
        "新开通的班车今天经过{}。",
        "Sydney Harbour|Circular Quay|Melbourne|Brisbane|Perth|Adelaide|Darwin|Canberra|Bondi Beach|Parramatta",
    ),
    (
        "Names",
        "社区邀请{}主持科学讲座。",
        "Alex Morgan|Jordan Lee|Emily Green|James Cooper|Lily White|Olivia Brown|Grace Taylor|Henry Bell|William King|Robert Young",
    ),
    (
        "Finance",
        "研究小组讨论了{}的年度变化。",
        "GDP|CPI|Cash Rate|Stock Market|Exchange Rate|Interest Rates|House Prices|Retail Sales|Trade Balance|Business Credit",
    ),
    (
        "Initials",
        "本周的讲座将介绍{}的用途。",
        "MRI|GPS|USB|PDF|CPU|GPU|API|LED|HDMI|USB-C",
    ),
    (
        "Currency and percentages",
        "周末{}的票价下调了{}。",
        "City Hall|Museum Park|Blue Lake|North Tower|Grand Theatre|East Bay|West End|Music Hall|Science World|Royal Garden",
    ),
    (
        "Numerals",
        "本月读书会讨论的是{}。",
        "Volume I|Volume II|Book III|Episode IV|Chapter V|Part VI|Section VII|Book VIII|Part IX|Volume X",
    ),
    (
        "Multiple switches",
        "观众可以在{}上收看AI专题和BBC访谈。",
        "Zoom|Teams|Blue TV|News Live|City News|Cloud Plus|Science Today|Video Hub|Green Media|News Room",
    ),
]
AMOUNTS = [
    "0.2%",
    "5%",
    "12.5%",
    "百分之三",
    "七美元",
    "十五澳元",
    "二十英镑",
    "八欧元",
    "两元",
    "10%",
]
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
CARDINAL = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
SAMPLES = [
    {"group": group, "text": template.format(term, AMOUNTS[i])}
    for group, template, words in GROUPS
    for i, term in enumerate(words.split("|"))
]


class Draft(BaseModel, extra="forbid"):
    rules: dict[str, str] = Field(default_factory=dict, max_length=60)

    @model_validator(mode="after")
    def limits(self):
        if any(
            not 0 < len(k.strip()) <= 32 or not 0 < len(v.strip()) <= 60
            for k, v in self.rules.items()
        ):
            raise ValueError("Invalid exception")
        return self

    def apply(self, text):
        if self.rules:
            text = re.sub(
                "|".join(map(re.escape, sorted(self.rules, key=len, reverse=True))),
                lambda m: self.rules[m[0]],
                text,
            )
        return re.sub(
            r"\b(Volume|Book|Episode|Chapter|Part|Section) (VIII|VII|VI|IV|III|II|IX|I|V|X)\b",
            lambda m: m[1] + " " + CARDINAL[ROMAN.index(m[2])],
            text,
        )


def routes(current, folder: Path):
    api = APIRouter(prefix="/voice-review")

    @api.get("")
    def samples():
        return SAMPLES

    @api.get("/{index}")
    def recording(index: int):
        path = folder / f"{index}.wav"
        if not 0 <= index < len(SAMPLES) or not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, media_type="audio/wav")

    @api.post("/{index}")
    async def preview(index: int, draft: Draft):
        if not 0 <= index < len(SAMPLES):
            raise HTTPException(404)
        a = current()
        try:
            async with asyncio.timeout(60), a.worker.slot({"priority": 1}):
                _, _, data = await a.zh.render(
                    {
                        "provider": "ko",
                        "voice": "zm_yunyang",
                        "input": draft.apply(SAMPLES[index]["text"]),
                    }
                )
                validate(data)
                return Response(data, media_type="audio/wav")
        except (ValueError, OSError, KeyError, TimeoutError, httpx.HTTPError):
            raise HTTPException(503, "Mandarin preview unavailable") from None

    return api
