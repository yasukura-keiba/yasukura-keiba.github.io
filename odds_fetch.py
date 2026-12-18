"""中央の当日の単勝オッズと馬体重を取り、odds/YYYYMMDD.json に保存する
（GitHub Actions と PC の両方から実行。開催がない日は何もしない。アクセスは2秒間隔）
2026-12-13〜 netkeiba から（JRA 公式は自動取得を 403 で拒否するようになったため切り替え）
"""
import re, os, json, time, datetime, urllib.request

JST = datetime.timezone(datetime.timedelta(hours=9))
NOW = datetime.datetime.now(JST); DAY = os.environ.get('DAY') or NOW.strftime('%Y%m%d')
VENUE = {'01': '札幌', '02': '函館', '03': '福島', '04': '新潟', '05': '東京', '06': '中山', '07': '中京', '08': '京都', '09': '阪神', '10': '小倉'}
UA = {'User-Agent': 'Mozilla/5.0 (yasukura-keiba odds fetch)'}


def get(url):
    time.sleep(2)
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode('utf-8', 'ignore')


def main():
    lst = get(f'https://race.netkeiba.com/top/race_list_sub.html?kaisai_date={DAY}')
    ids = sorted(set(re.findall(r'race_id=(\d{12})', lst)))
    ids = [i for i in ids if i[4:6] in VENUE]
    if not ids:
        print('no races', DAY); return
    fp = f'odds/{DAY}.json'
    old = json.load(open(fp)) if os.path.exists(fp) else {'races': {}}
    out = {'date': DAY, 'updated': NOW.strftime('%H:%M'), 'races': {}}
    for rid in ids:
        v = VENUE[rid[4:6]]; rno = str(int(rid[10:]))
        prev = old['races'].get(v, {}).get(rno, {})
        r = {}
        try:
            j = json.loads(get(f'https://race.netkeiba.com/api/api_get_jra_odds.html?race_id={rid}&type=1&action=update'))
            od = (j.get('data') or {}).get('odds', {}).get('1', {}) if isinstance(j.get('data'), dict) else {}
            for k, x in od.items():
                n = str(int(k))
                try: o = float(x[0])
                except ValueError: o = None
                if o == 0: o = None
                r[n] = [o, 0, '', None]
        except Exception as e:
            print('odds fail', rid, e)
        # 馬体重：前回までに全頭そろっていれば取り直さない
        if prev and all(x[2] for x in prev.values()):
            for n in r: r[n][2] = prev.get(n, [None, 0, ''])[2]
        else:
            try:
                s = get(f'https://race.netkeiba.com/race/shutuba.html?race_id={rid}')
                cm = re.search(r'馬場:\s*(良|稍|重|不)', s)  # 12/18 Overlay 中央用に馬場状態も残す
                if cm: out.setdefault('cond', {}).setdefault(v, {})[rno] = cm.group(1)
                for tr in re.findall(r'<tr class="HorseList[^"]*"[^>]*>(.*?)</tr>', s, re.S):
                    um = re.search(r'<td class="Umaban\d*[^"]*"[^>]*>\s*(\d+)', tr)
                    w = re.search(r'<td class="Weight">\s*(\d+)\s*<small>\(([^)]*)\)', tr)
                    if um and w:
                        n = str(int(um.group(1))); r.setdefault(n, [None, 0, '', None])[2] = f'{w.group(1)}({w.group(2)})'
            except Exception as e:
                print('weight fail', rid, e)
        if not r and prev: r = prev
        oc = old.get('cond', {}).get(v, {}).get(rno)
        if oc and not out.get('cond', {}).get(v, {}).get(rno): out.setdefault('cond', {}).setdefault(v, {})[rno] = oc
        ods = sorted([(x[0], k) for k, x in r.items() if x[0]])
        for i, (_, k) in enumerate(ods): r[k][1] = i + 1
        out['races'].setdefault(v, {})[rno] = r
    os.makedirs('odds', exist_ok=True)
    json.dump(out, open(fp, 'w'), ensure_ascii=False, separators=(',', ':'))
    # 時系列の分析用（オッズの動き）に毎回のスナップショットを追記
    with open(f'odds/hist_{DAY}.jsonl', 'a') as fh: fh.write(json.dumps(out, ensure_ascii=False, separators=(',', ':')) + '\n')
    print({v: len(x) for v, x in out['races'].items()}, 'races')


if __name__ == '__main__':
    main()
