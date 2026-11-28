#!/usr/bin/env python3
# WEST EXPRESS 銀河（山陽コース）空席チェック。
# e5489 の非会員向け照会結果ページ（ログインなし）を直接取得し、○△× だけを読む。
# 使い方: python3 check.py data.json   → data.json を更新し、新しく空いたマスを標準出力に出す
import sys, re, json, time, urllib.request, datetime

BASE = "https://e5489.jr-odekake.net/e5489/cspc/CBDayTimeArriveSelRsvMyDiaPC?"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
KYOTO, SHIMONOSEKI = "%8B%9E%93s", "%89%BA%8A%D6"
# 照会ページごとの列車指定コードと、結果の列(data-search-id)→一覧の席種
PAGES = [
    ("greencar",                "%B7%D6%B3%CC%B1000", {"*": "first"}),
    ("ordinarycar-reclining",   "%B7%D6%B3%20%20000", {"3010000": "recl", "3030000": "recl_w"}),
    ("ordinarycar",             "%B7%D6%B3%B8%BC000", {"*": "kush"}),
    ("ordinarycar-compartment", "%B7%D6%B3%B7%D4000", {"*": "family"}),
    ("green-premier1",          "%B7%D6%B3%CC1000",   {"*": "prem1"}),
    ("green-premier2",          "%B7%D6%B3%CC2000",   {"*": "prem2"}),
]
MARK = {"vacant": "○", "almost-unavailable": "△", "unavailable": "×", "no-setting": "×"}
WAIT = 1.0       # 照会の間隔（秒）
WAIT_BUSY = 5.0  # 混雑中が返ったあとの待ち（秒）
BUDGET = 35       # 1回の実行にかける上限（分）

def url(date, direction, page, kana):
    dep, arr, hour = (KYOTO, SHIMONOSEKI, "06") if direction == "下り" else (SHIMONOSEKI, KYOTO, "09")
    return (BASE + f"inputDepartStName={dep}&inputArriveStName={arr}&inputType=0&inputDate={date.replace('-', '')}"
            f"&inputHour={hour}&inputMinute=00&inputUniqueDepartSt=1&inputUniqueArriveSt=1&inputSearchType=2"
            f"&inputTransferDepartStName1={dep}&inputTransferArriveStName1={arr}"
            "&inputTransferDepartStUnique1=1&inputTransferArriveStUnique1=1&inputTransferTrainType1=0001"
            f"&inputSpecificTrainType1=2&inputSpecificBriefTrainKana1={kana}&SequenceType=0"
            f"&inputReturnUrl=railroad/westexginga/reservation/reservation-sanyo-nonmember/{page}/")

CLOSED = [False]

def fetch(u):
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Referer": "https://www.jr-odekake.net/"})
    with urllib.request.urlopen(req, timeout=40) as r:
        html = r.read().decode("utf-8", "replace")
    if "受付を終了" in html or "受付時間外" in html:
        # 23時ごろ〜翌5時半は照会できない。ここまでに読めた分は保存して止める
        CLOSED[0] = True
        return ""
    return html

def parse(html, date, cols):
    """戻り値: {席種: 記号}。読めなければ None（混雑中など）。"""
    m = re.search(r'route-options-header__date"><em>(\d+)</em>月<em>(\d+)</em>日', html)
    if not m:
        return None
    if (int(m.group(1)), int(m.group(2))) != (int(date[5:7]), int(date[8:10])):
        return None  # 別の日の結果が返ってきた
    body = re.search(r'<table class="seat-facility.*?<tbody>(.*?)</tbody>', html, re.S)
    if not body:
        return None
    out = {}
    for sid, cell in re.findall(r'<td data-search-id="([^"]+)"(.*?)</td>', body.group(1), re.S):
        t = cols.get(sid) or cols.get("*")
        im = re.search(r'icon-seat-(vacant|almost-unavailable|unavailable|no-setting)(?:-2)?\.png', cell)
        if t and im and t not in out:
            out[t] = MARK[im.group(1)]
    return out or None

def main(path):
    data = json.load(open(path, encoding="utf-8"))
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)  # 日本時間
    today = now.strftime("%Y-%m-%d")
    # 発売は乗車日の1カ月前の10時から
    y, mth = now.year + (now.month == 12), now.month % 12 + 1
    d = min(now.day, [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mth - 1])
    limit = datetime.date(y, mth, d)
    if now.hour < 10:
        limit -= datetime.timedelta(days=1)
    data["saleLimit"] = limit.isoformat()

    # 終わった日付は一覧から消す（日付リストと結果の両方）
    data["dates"] = {dr: [dt for dt in ds if dt >= today] for dr, ds in data["dates"].items()}
    old = {(r["date"], r["dir"], r["type"]): r for r in data["results"] if r["date"] >= today}
    jobs = [(dt, dr, p) for dr in ("下り", "上り") for dt in data["dates"][dr]
            if today <= dt <= data["saleLimit"] for p in PAGES]
    new, opened = dict(old), []

    def run(job):
        if CLOSED[0]:
            return True
        dt, dr, (page, kana, cols) = job
        try:
            got = parse(fetch(url(dt, dr, page, kana)), dt, cols)
        except Exception:
            got = None
        if got is None:
            return False
        at = (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)).strftime("%m/%d %H:%M")
        for t, mark in got.items():
            prev = old.get((dt, dr, t))
            if mark in "○△" and (prev is None or prev["mark"] == "×"):
                opened.append((dt, dr, t, mark))
            new[(dt, dr, t)] = {"date": dt, "dir": dr, "type": t, "mark": mark, "at": at}
        return True

    start = time.time()
    later = []
    for job in jobs:  # 1周目。読めなかった分（混雑中など）は後回し
        if CLOSED[0]:
            break
        ok = run(job)
        if not ok:
            later.append(job)
        time.sleep(WAIT if ok else WAIT_BUSY)
    deferred = len(later)
    interim_n = 0
    if later:  # 一周目の途中経過を先に保存して、空きを知らせる（後回し分はこのあと読み直す）
        interim_n = len(opened)
        data["results"] = [new[k] for k in sorted(new)]
        data["updated"] = now.strftime("%Y-%m-%d %H:%M")
        json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False)
        names0 = {t["id"]: t["name"] for t in data["types"]}
        print(f"途中経過（一周目）: 後回し {len(later)} 件。ここまでを保存して読み直します")
        if opened:
            print("空席が出ました（途中経過）: " + " / ".join(
                f"{dt[5:].replace('-', '/')} {dr} {names0.get(t, t)} {mark}" for dt, dr, t, mark in opened))
    # 後回し分は、読めるまで何巡でも再照会する（全体で BUDGET 分まで。残りは次回に持ち越し）
    while later and not CLOSED[0] and time.time() - start < BUDGET * 60:
        still = []
        for job in later:
            if CLOSED[0] or time.time() - start >= BUDGET * 60:
                still.append(job)
                continue
            ok = run(job)
            if not ok:
                still.append(job)
            time.sleep(WAIT if ok else WAIT_BUSY)
        later = still
    skipped = [f"{j[0][5:]} {j[1]} {j[2][0]}" for j in later]
    # 読めなかった分は、前回の古い記号を残さず「未照会」にする
    for dt, dr, (_, _, cols) in later:
        for t in set(cols.values()):
            new.pop((dt, dr, t), None)

    data["results"] = [new[k] for k in sorted(new)]
    data["updated"] = now.strftime("%Y-%m-%d %H:%M")
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False)

    names = {t["id"]: t["name"] for t in data["types"]}
    print(f"照会 {len(jobs)} 件 / 後回し {deferred} 件 / 読めず {len(skipped)} 件")
    if skipped:
        print("読めず: " + ", ".join(skipped))
    later_open = opened[interim_n:]
    if interim_n:
        print(f"途中経過からの追加: {len(later_open)} 件")
    if later_open:
        print("空席が出ました: " + " / ".join(
            f"{dt[5:].replace('-', '/')} {dr} {names.get(t, t)} {mark}" for dt, dr, t, mark in later_open))
    else:
        print("新しい空席なし")

if __name__ == "__main__":
    main(sys.argv[1])
