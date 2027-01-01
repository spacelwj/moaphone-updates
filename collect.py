"""Public offer cards only. Keep the last complete response for each source."""

import json, re, time, subprocess
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from bs4 import BeautifulSoup

sites = {
    "eg": ("이지모바일", "www.egmobile.co.kr/"),
    "gogo": ("고고모바일", "gogomobile.co.kr/"),
    "kb": ("KB리브모바일", "m.liivm.com/"),
    "siwol": ("시월모바일", "www.siwolmobile.com/rate_plan.do?type=T006"),
    "ins": ("인스모바일", "www.insmobile.co.kr/rate_plan.do"),
    "sugar": ("슈가모바일", "www.sugarmobile.co.kr/rate_plan.do"),
    "marvel": ("마블링", "marvelring.com/rate_plan.do"),
    "joy": ("조이텔", "joytel.co.kr/rate_plan.do"),
    "well": ("위너스텔", "www.idowell.co.kr/rate_plan.do"),
    "seven": (
        "SK세븐모바일",
        "www.sk7mobile.com/prod/data/callingPlanList.do?refCode=USIM",
    ),
    "smart": ("스마텔", "www.smartel.kr/phoneplan"),
    "sky": ("KT스카이라이프", "www.skylife.co.kr/product/mobile/all"),
    "mona": ("모나", "www.mobilemona.co.kr/view/plan/rate_plan.aspx"),
}


def text(x):
    return " ".join(x.get_text(" ", strip=True).split()) if x else ""


def get(x, selector):
    return text(x.select_one(selector))


def amount(s):
    return int(re.fullmatch(r"[0-9,]+", s).group().replace(",", ""))


def parse(key, body):
    brand, path = sites[key]
    url = "https://" + path
    base = "https://" + urlsplit(url).hostname
    b = BeautifulSoup(body.decode("utf-8"), "html.parser")
    out = {}

    def add(id, name, fee, info, benefit="", after="", link=url):
        if not (
            re.fullmatch("[a-zA-Z0-9-]+", id) and name and info and 0 <= fee <= 300000
        ):
            raise ValueError("missing data")
        uid = id if key == "siwol" else key + ":" + id
        row = dict(
            id=uid,
            carrier=brand,
            name=name,
            fee=fee,
            info=info,
            benefit=benefit,
            after=after,
            url=link,
        )
        if uid in out and out[uid]["fee"] != fee:
            raise ValueError("price conflict")
        out[uid] = row

    if key == "eg":
        # The detail URL changes on every load. Use the network and plan title.
        for a in b.select(".plan_wrap"):
            name = get(a, ".tit_dl dt")
            add(
                name.encode().hex(),
                name,
                amount(get(a.parent, ".price strong")),
                get(a, ".cont_list"),
                after=get(a, ".tit_dl dd"),
            )
    elif key == "gogo":
        for a in b.select('.plan-item a[href^="/onlineorder?"]'):
            id = parse_qs(urlsplit(a["href"]).query)["mo"][0]
            add(
                id,
                a.select_one(".plan-title")["title"],
                amount(get(a, ".price-rate")),
                get(a, ".strong")
                + " · 통화 "
                + get(a, ".voice_rate")
                + " · 문자 "
                + get(a, ".sms_rate"),
                get(a, ".badges"),
            )
    elif key == "kb":
        for a in b.select('a[onclick*="product-detailed"]'):
            price = get(a, ".text_current")
            if not price.startswith("기본료"):
                continue
            id = re.search("prodCd=([A-Za-z0-9]+)", a["onclick"])[1]
            add(
                id,
                get(a, ".name"),
                amount(re.search("([0-9,]+)원", price)[1]),
                get(a, ".data_list"),
                "기본료 기준 · " + get(a, ".text_discount"),
            )
    elif key == "seven":
        for a in b.select(".planTab-item"):
            id = re.search(
                r"fnSearchView\('([A-Za-z0-9]+)'",
                a.select_one(".planTab-item-link")["onclick"],
            )[1]
            info = " · ".join(map(text, a.select(".planTab-item-data > span")))
            speed = re.search(r"\d+(?:\.\d+)?\s*[KM]bps|안심차단", get(a, ".planTab-item-badge"), re.I)
            add(
                id,
                get(a, ".planTab-item-title"),
                amount(get(a, ".planTab-item-price b")),
                info,
                " / ".join(
                    dict.fromkeys(text(p) for p in a.select(".planTab-benefit-cont p"))
                ),
            )
            out["seven:" + id]["speed"] = speed.group() if speed else ""
    elif key == "smart":
        for a in b.select('a[href^="/phoneplan/"] article'):
            id = a.parent["href"].split("/")[-1]
            name = get(a, "p")
            parts = list(a.stripped_strings)
            start = parts.index(name)
            end = parts.index("월", start)
            after = parts[end - 1] if "원" in parts[end - 1] else ""
            add(
                id,
                name,
                amount(parts[end + 1]),
                " · ".join(parts[start + 1 : end - bool(after)]),
                " · ".join(parts[:start] + parts[end + 3 :]),
                after,
                base + "/phoneplan/" + id,
            )
    elif key == "sky":
        for a in b.select('div[class*="468px"]'):
            anchor = a.select_one('a[href^="/product/mobile/goods/"]')
            if not anchor:
                continue
            id = anchor["href"].split("/")[-1]
            parts = list(a.stripped_strings)
            start = parts.index("데이터")
            end = parts.index("월", start)
            add(
                id,
                text(anchor),
                amount(parts[end + 1]),
                " ".join(parts[start:end]),
                " ".join(parts[: start - 1]),
                link=base + "/product/mobile/goods/" + id,
            )
    elif key == "mona":
        for a in b.select(".pb-top3-slide_item"):
            id = re.search(
                r"fnMoveRateDetail\('([A-Za-z0-9]+)'",
                a.select_one('[onclick^="fnMoveRateDetail"]')["onclick"],
            )[1]
            parts = list(map(text, a.select(".pb-plan-data_name")))
            add(
                id,
                get(a, ".pb-top3-info_heading"),
                amount(get(a, ".pb-top3-price_bold")),
                f"{parts[0]} · 통화 {parts[1]} · 문자 {parts[2]}",
                get(a, ".pb-top3-price_top"),
                link=base + "/view/plan/rate_detail.aspx?gdcd=" + id,
            )
    else:
        for a in b.select("a.card_rate_link,a.rate_link"):
            id = parse_qs(urlsplit(a["href"]).query)["no"][0]
            name = re.sub("^LGU[+] +", "", get(a, ".title"))
            price = re.search(r"월\s*([0-9,]+)\s*원", get(a, ".price"))[1]
            add(
                id,
                name,
                amount(price),
                " · ".join(map(text, a.select(".desc li"))),
                get(a, ".badge_wrap"),
                get(a, ".price .ref"),
                base + "/rateplan_view.do?no=" + id,
            )
    if not out:
        raise ValueError("empty list")
    return list(out.values())


def changes(old, data):
    previous = {p["id"]: p for p in old["plans"]}
    events = []

    def log(p, detail):
        events.append(
            dict(
                time=data["time"],
                carrier=p["carrier"],
                id=p["id"],
                name=p["name"],
                detail=detail,
            )
        )

    for p in data["plans"]:
        before = previous.pop(p["id"], None)
        if not before:
            if p["carrier"] in old["sources"]:
                log(p, f"목록에 추가 · {p['fee']:,}원")
            continue
        diff = []
        if before["fee"] != p["fee"]:
            diff.append(f"{before['fee']:,}원 → {p['fee']:,}원")
        for field in ["name", "info", "benefit", "after"]:
            if before[field] != p[field]:
                diff.append(
                    (before[field] or "표시 없음") + " → " + (p[field] or "표시 없음")
                )
        if diff:
            log(p, " / ".join(diff))
    for p in previous.values():
        log(p, f"목록에서 사라짐 · 마지막 {p['fee']:,}원")
    return (events + old.get("history", []))[:500]


def download(path):
    return subprocess.check_output(
        [
            "curl",
            "-fsS",
            "--max-time",
            "12",
            "--max-filesize",
            "8388608",
            "--retry",
            "0",
            "https://" + path,
        ],
        timeout=35,
    )


def collect():
    from concurrent.futures import ThreadPoolExecutor

    file = Path("feed.json")
    old = (
        json.loads(file.read_text()) if file.exists() else {"plans": [], "sources": {}}
    )
    now = int(time.time() * 1000)
    data = dict(time=now, plans=[], sources={})
    with ThreadPoolExecutor(max_workers=5) as pool:
        responses = {k: pool.submit(download, path) for k, (_, path) in sites.items()}
    for key, (brand, path) in sites.items():
        prev = [p for p in old["plans"] if p["carrier"] == brand]
        try:
            raw = responses[key].result()
            plans = parse(key, raw)
            if len(plans) < len(prev) * 0.6:
                raise ValueError("partial list")
            at = now
        except Exception as e:
            print("::warning::" + key + " " + type(e).__name__, flush=True)
            plans = prev
            at = old["sources"].get(brand, {}).get("time", 0)
        data["plans"].extend(plans)
        data["sources"][brand] = dict(time=at, count=len(plans), url="https://" + path)
        print(brand, len(plans), "fresh" if at == now else "cached", flush=True)
    if not any(v["time"] == now for v in data["sources"].values()):
        raise RuntimeError("all failed")
    data["history"] = changes(old, data)
    file.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    collect()
