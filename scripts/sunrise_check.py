#!/usr/bin/env python3
# サンライズ出雲・瀬戸 空席チェック。
# e5489 のログインなしの照会結果ページを直接取得し、表に出る ○△× だけを読む。
# 使い方: python3 check.py data.json   → data.json を更新し、結果の要約を標準出力に出す
import sys, re, json, time, datetime, urllib.parse, urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
# id, 列車名, 方向, 発駅, 着駅, 照会に使う出発時刻(時)
TRAINS = [
    ("izumo_d", "サンライズ出雲", "下り", "東京", "出雲市", "21"),
    ("izumo_u", "サンライズ出雲", "上り", "出雲市", "東京", "18"),
    ("seto_d",  "サンライズ瀬戸", "下り", "東京", "高松（香川県）", "21"),
    ("seto_u",  "サンライズ瀬戸", "上り", "高松（香川県）", "東京", "21"),
]
COLS = {"3010000": "nobi", "4110042": "b_ns", "4120042": "b_s", "2110002": "a_ns", "2120002": "a_s"}
MARK = {"vacant": "○", "almost-unavailable": "△", "unavailable": "×", "no-setting": "－"}
WAIT = 1.0       # 照会の間隔（秒）
WAIT_BUSY = 5.0  # 混雑中が返ったあとの待ち（秒）
BUDGET = 55       # 1回の実行にかける上限（分）
q = lambda s: urllib.parse.quote(s.encode("cp932"))

CLOSED = [False]

def fetch(dep, arr, date, hour):
    u = ("https://e5489.jr-odekake.net/e5489/cspc/CBDayTimeArriveSelRsvMyDiaPC?"
         f"inputDepartStName={q(dep)}&inputArriveStName={q(arr)}&inputType=0&inputDate={date.replace('-', '')}"
         f"&inputHour={hour}&inputMinute=00&inputUniqueDepartSt=1&inputUniqueArriveSt=1&inputSearchType=2"
         f"&inputTransferDepartStName1={q(dep)}&inputTransferArriveStName1={q(arr)}"
         "&inputTransferDepartStUnique1=1&inputTransferArriveStUnique1=1&inputTransferTrainType1=0001&SequenceType=0")
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Referer": "https://www.jr-odekake.net/"})
    with urllib.request.urlopen(req, timeout=40) as r:
        html = r.read().decode("utf-8", "replace")
    if "受付を終了" in html or "受付時間外" in html:
        # 23時ごろ〜翌5時半は照会できない。ここまでに読めた分は保存して止める
        CLOSED[0] = True
        return ""
    return html

def parse(html, date, name):
    """指定した列車の経路を探す。戻り値: (記号の辞書, 発時刻, 着時刻)。
    読めなければ None（混雑中など）。経路なしと分かる場合は False。"""
    blocks = html.split("route-options-header__heading")[1:]
    if not blocks:
        return None if ("混雑" in html or len(html) < 3000) else False
    for blk in blocks:
        d = re.search(r"<em>(\d+)</em>月<em>(\d+)</em>日", blk)
        if not d or (int(d.group(1)), int(d.group(2))) != (int(date[5:7]), int(date[8:10])):
            continue
        names = re.findall(r"train-name[^>]*>\s*<p>([^<]*)", blk)
        if len(set(names)) != 1 or name not in names[0]:
            continue  # 乗り換えのある経路や別の列車は対象外
        tm = re.findall(r"<em>(\d\d:\d\d)</em>", blk)[:2]
        marks = {}
        # 同じ<td>の中だけを見る（次のセルの記号を取らないように、</td>を越えない）
        for sid, _, kind in re.findall(r'<td data-search-id="([^"]+)"((?:(?!</td>).)*?)icon-seat-(vacant|almost-unavailable|unavailable|no-setting)(?:-2)?\.png', blk, re.S):
            if sid in COLS and COLS[sid] not in marks:
                marks[COLS[sid]] = MARK[kind]
        if marks and len(tm) == 2:
            return marks, tm[0], tm[1]
    return False

def jst():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)

def main(path):
    data = json.load(open(path, encoding="utf-8"))
    now = jst()
    today = now.date()
    # 発売は乗車日の1カ月前の10時から
    y, m = today.year + (today.month == 12), today.month % 12 + 1
    last = [31, 29 if y % 4 == 0 and (y % 100 != 0 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    limit = datetime.date(y, m, min(today.day, last))
    if now.hour < 10:
        limit -= datetime.timedelta(days=1)
    dates = [(today + datetime.timedelta(days=i)).isoformat() for i in range((limit - today).days + 1)]

    old = {(r["date"], r["train"]): r for r in data.get("results", []) if r["date"] >= dates[0]}
    new = dict(old)
    koto = {d: v for d, v in data.get("kotohira", {}).items() if d >= dates[0]}

    def run(job):
        if CLOSED[0]:
            return True
        kind, dt, tr = job
        try:
            if kind == "koto":  # 琴平まで直通する日かどうか（下りのみ）
                got = parse(fetch("東京", "琴平", dt, "21"), dt, "サンライズ瀬戸")
                if got is None:
                    return False
                koto[dt] = bool(got)
                return True
            tid, name, _, dep, arr, hour = tr
            got = parse(fetch(dep, arr, dt, hour), dt, name)
        except Exception:
            got = None
        if got is None:
            return False  # 混雑中など。あとで読み直す
        if got is False:
            new.pop((dt, tid), None)  # 経路が出ない日は、古い記号を残さない
            return True   # その日はこの列車の経路が出ない（運休など）。読み直さない
        marks, t1, t2 = got
        new[(dt, tid)] = {"date": dt, "train": tid, "marks": marks, "dep": t1, "arr": t2, "at": jst().strftime("%m/%d %H:%M")}
        return True

    jobs = [("seat", dt, tr) for tr in TRAINS for dt in dates] + [("koto", dt, None) for dt in dates if dt not in koto]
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
    if later:  # 一周目の途中経過を先に保存する（後回し分はこのあと読み直す）
        data["trains"] = [{"id": t[0], "name": t[1], "dir": t[2], "from": t[3].replace("（香川県）", ""), "to": t[4].replace("（香川県）", "")} for t in TRAINS]
        data["dates"] = dates
        data["saleLimit"] = limit.isoformat()
        data["kotohira"] = dict(sorted(koto.items()))
        data["results"] = [new[k] for k in sorted(new)]
        data["updated"] = now.strftime("%Y-%m-%d %H:%M")
        json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False)
        print(f"途中経過（一周目）: 後回し {len(later)} 件。ここまでを保存して読み直します")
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

    # 読めなかった分は、前回の古い記号を残さず「未照会」にする
    for job in later:
        if job[0] == "seat":
            new.pop((job[1], job[2][0]), None)
    data["trains"] = [{"id": t[0], "name": t[1], "dir": t[2], "from": t[3].replace("（香川県）", ""), "to": t[4].replace("（香川県）", "")} for t in TRAINS]
    data["dates"] = dates
    data["saleLimit"] = limit.isoformat()
    data["kotohira"] = dict(sorted(koto.items()))
    data["results"] = [new[k] for k in sorted(new)]
    data["updated"] = now.strftime("%Y-%m-%d %H:%M")
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False)

    opens = sum(1 for r in data["results"] for v in r["marks"].values() if v in "○△")
    print(f"照会 {len(jobs)} 件 / 後回し {deferred} 件 / 読めず {len(later)} 件 / 空きあり {opens} マス")

if __name__ == "__main__":
    main(sys.argv[1])
