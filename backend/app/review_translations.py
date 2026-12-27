"""Offline bilingual pairs for the fixed Reader review corpus."""

import json
import time
from functools import lru_cache

from . import mock_miniflux
from .miniflux import project
from .translation import Result, digest

STORIES = {
    "The Circuit": (
        "人工智能与科技",
        "更小的芯片让语言模型更接近边缘设备",
        "工程师正在重新评估语言模型需要多少内存。新一代处理器有望让你口袋里的设备承担更多计算任务。",
    ),
    "Market Journal": (
        "商业",
        "为什么新一轮投资正流向澳大利亚的非首府地区",
        "较低的土地成本和便利的可再生能源供应正吸引制造商走出各州首府。地方议会正在评估住房和交通面临的压力。",
    ),
    "Signal Desk": (
        "网络安全",
        "通行密钥逐步普及到办公室里的各类设备",
        "一项试点计划展示了各团队如何应对共用电脑和手机丢失的问题。",
    ),
    "Evidence Review": (
        "事实核查",
        "最新通勤数据究竟衡量了什么",
        "仔细分析样本就会发现，出行次数与乘客人数是两个不同的统计指标。",
    ),
    "Ledger Weekly": (
        "金融科技",
        "即时结算悄然兴起",
        "小企业正在试用新的对账方式，以便在款项到账后立即核对账目。",
    ),
    "City Works": (
        "基础设施",
        "走进扩张中的城市地下隧道",
        "每天清晨首班列车发车前，维修人员每晚只有四个小时检查线路。",
    ),
    "Harbour Notes": (
        "悉尼生活",
        "黎明时分漫步港湾西岸",
        "悉尼的清晨，第一班渡轮绕过岬角，渔船驶过老码头。",
    ),
}


@lru_cache(maxsize=1)
def pairs():
    result = {}
    for row in mock_miniflux.initial:
        item = project(row)
        topic, title, body = STORIES[item.sourceTitle]
        if "weekly briefing · Edition " in item.title:
            title = f"{topic}周报 · 第{int(item.title.split()[-1])}期"
        result[item.title.strip(), item.excerpt.strip()] = (
            title,
            f"{body}选自样本档案第{item.id}期。本期模拟资讯到此结束。",
        )
    return result


def sample_result(pair, model):
    title, excerpt = pairs()[pair]
    return Result(
        title=title,
        excerpt=excerpt,
        model=model,
        policy="synthetic-review-v2",
        glossary="a" * 64,
        version=digest([title, excerpt]),
        ms=1,
        validated=True,
        target="zh-Hans",
    )


def repair_placeholders(db):
    """Retain historical versions and their clip IDs. Only supersede exact fixture matches."""
    sources = {digest(["en", "zh-Hans", *pair]): pair for pair in pairs()}
    with db:
        for row in db.execute("SELECT * FROM versions WHERE active=1").fetchall():
            pair = sources.get(row["source"])
            if pair is None:
                continue
            old = json.loads(row["payload"])
            if not (
                old.get("title") == "清晨"
                and old.get("excerpt") == "渡轮已到港。"
                and old.get("policy") == "test"
                and old.get("version") == "b" * 64
                and old.get("glossary") == "a" * 64
                and old.get("model") == "Qwen3-8B"
            ):
                continue
            result = sample_result(pair, old["model"])
            fingerprint = digest(
                [
                    row["source"],
                    "studio",
                    result.model,
                    "Q4_K_M",
                    result.version,
                    result.policy,
                    result.glossary,
                ]
            )
            db.execute("UPDATE versions SET active=0 WHERE id=?", (row["id"],))
            db.execute(
                "INSERT INTO versions(article,source,fingerprint,created,active,payload) VALUES(?,?,?,?,1,?)",
                (
                    row["article"],
                    row["source"],
                    fingerprint,
                    int(time.time() * 1000),
                    result.model_dump_json(),
                ),
            )
