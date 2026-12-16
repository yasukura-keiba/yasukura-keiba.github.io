"""お試し予想（非公開ページ）用：当日の単勝オッズ・人気・馬体重を netkeiba 地方版の出馬表から取る（GitHub Actions）  2026-12-10
live/races-YYYYMMDD.json（前日に置く公開情報：レースIDと発走時刻）を見て、発走50分前〜発走3分後のレースだけ取り直す（1レース1回・2秒間隔）。
10分に1回は全レースを取り直す。出力 live/nar-YYYYMMDD.json：{場:{R:{post, latest:{t,hs}, pre:{t,hs}}}}。pre＝発走前の最後の取得（成績の判定に使う）。
hs＝{馬番:[単勝オッズ, 人気, 馬体重, 増減, 取消]}。"""
import re, os, sys, json, time, datetime, urllib.request
JST = datetime.timezone(datetime.timedelta(hours=9)); now = datetime.datetime.now(JST); DAY = now.strftime('%Y%m%d')
rp = f'live/races-{DAY}.json'
if not os.path.exists(rp): print('no races file'); sys.exit()
R = json.load(open(rp)); fp = f'live/nar-{DAY}.json'
out = json.load(open(fp)) if os.path.exists(fp) else {}
full = os.environ.get('FULL') == '1'
def get(u):
    time.sleep(2)
    return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (yasukura-keiba live fetch)'}), timeout=30).read().decode('utf-8', 'ignore')
n = 0
for x in R['races']:
    o = out.setdefault(x['v'], {}).setdefault(str(x['r']), {'post': x['post']})
    post = o.get('post') or x['post']  # 12/16〜 当日の発走時刻（出馬表ページから取り直す。遅延・繰り上げに追従）
    hh, mm = map(int, post.split(':')); pt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    mins = (pt - datetime.datetime.now(JST)).total_seconds() / 60
    if mins < -3 and o.get('pre'): continue
    if not full and not (-3 <= mins <= 50): continue
    try: s = get(f"https://nar.netkeiba.com/race/shutuba.html?race_id={x['rid']}")
    except Exception as e: print('err', x['rid'], e); continue
    pm = re.search(r'RaceData01">\s*(\d{1,2}):(\d{2})発走', s)
    if pm: post = f'{int(pm.group(1)):02d}:{pm.group(2)}'; o['post'] = post
    hs = {}
    for t in re.findall(r'<tr class="HorseList[^"]*"[^>]*>(.*?)</tr>', s, re.S):
        um = re.search(r'class="Umaban\d*"[^>]*>\s*(\d+)', t)
        if not um: continue
        w = re.search(r'class="Weight">\s*(\d+)\s*<small>\(([+-]?\d+)\)', t)
        od = re.search(r'class="Popular Txt_R">\s*(?:<span[^>]*>)?\s*([\d.]+)', t)
        pp = re.search(r'class="Popular Txt_C[^"]*">\s*<span>(\d+)', t)
        hs[um.group(1)] = [float(od.group(1)) if od else None, int(pp.group(1)) if pp else None, int(w.group(1)) if w else None, int(w.group(2)) if w else None, 1 if ('取消' in t or '除外' in t) else 0]
    t_ = datetime.datetime.now(JST).strftime('%H:%M:%S'); snap = {'t': t_, 'hs': hs}
    o['latest'] = snap
    if t_[:5] < post: o['pre'] = snap
    # どの時点で決めて買うのが良いかを比べるため、発走10分前・5分前の取得も残す（12/10）
    if 5 < mins <= 10 and 'm10' not in o: o['m10'] = snap
    if 1 < mins <= 5 and 'm5' not in o: o['m5'] = snap
    n += 1
out['_updated'] = datetime.datetime.now(JST).strftime('%H:%M:%S')
os.makedirs('live', exist_ok=True); json.dump(out, open(fp, 'w'), ensure_ascii=False, separators=(',', ':'))
print('fetched', n)
