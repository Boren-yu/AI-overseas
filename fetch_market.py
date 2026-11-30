#!/usr/bin/env python3
"""海外工厂协同平台 · 市场数据（只有公开市场数据，没有任何公司数据）

GitHub Actions 每天跑一次（.github/workflows/market-data.yml），更新 data/market.json，网页打开时读它：
- oil：布伦特原油月均价，美元/桶（美联储 FRED 数据库 MCOILBRENTEU，官方提供下载）
- sse：上航所 SCFI 最新一期的发布日期和综合指数（上航所官网免费接口）
  分航线数值（美东、地中海、欧洲）官网要付费订阅，免费渠道没有允许程序抓取的，所以仍在
  SharePoint《Market Index.xlsx》里每周手动录；网页用这里的发布日期提醒「表里落后了几期」。
有变化才写文件；两个来源都连不上时任务失败，GitHub 会发邮件提醒。

本机试跑：python3 scripts/fetch_market.py
"""
import csv
import datetime as dt
import io
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "market.json"
UA = "AI-overseas-platform/1.0 (daily market data; github.com/Boren-yu/AI-overseas)"


def get(url, timeout=40):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout) as r:
            return r.read()
    except Exception as e:  # 本机 Python 缺证书时改用系统 curl
        r = subprocess.run(["curl", "-sfL", "-m", str(timeout), "-A", UA, url], capture_output=True)
        if r.returncode == 0 and r.stdout:
            return r.stdout
        raise RuntimeError(f"{url}：{e}")


def oil():
    txt = get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=MCOILBRENTEU&cosd=2024-01-01").decode()
    if not txt.startswith("observation_date"):
        raise RuntimeError("FRED 返回的格式不对")
    return {r[0][:7]: round(float(r[1]), 2) for r in list(csv.reader(io.StringIO(txt)))[1:] if r[1] not in ("", ".")}


def sse():
    d = json.loads(get("https://en.sse.net.cn/currentIndex?indexName=scfi"))["data"]
    comp = next((x["currentContent"] for x in d["lineDataList"] if x["properties"].get("lineName_EN") == "Comprehensive Index"), None)
    return {"date": d["currentDate"], "composite": round(comp, 2) if comp is not None else None}


def main():
    data = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    before = json.dumps(data, ensure_ascii=False, sort_keys=True)
    ok = 0
    try:
        o = oil()
        data["oil"] = dict(sorted(o.items()))
        print("油价：最新", max(o), o[max(o)], flush=True)
        ok += 1
    except Exception as e:
        print("油价没取到，保留原数据：", e, flush=True)
    try:
        data["sse"] = sse()
        print("上航所 SCFI 最新一期", data["sse"]["date"], "综合指数", data["sse"]["composite"], flush=True)
        ok += 1
    except Exception as e:
        print("上航所官网没连上，保留原数据：", e, flush=True)

    if json.dumps(data, ensure_ascii=False, sort_keys=True) != before:
        data["updated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print("已写入", OUT.name, flush=True)
    else:
        print("没有变化", flush=True)
    if not ok:
        sys.exit("两个来源都没连上")


if __name__ == "__main__":
    main()
