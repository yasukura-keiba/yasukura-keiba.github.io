"""JRA公式から当日の確定したレース結果（着順・払戻）を取り、results/YYYYMMDD.json に保存する
GitHub Actions で15分ごとに実行。地方（netkeiba 地方版、12/9〜。前は keiba.go.jp）は results/nar-YYYYMMDD.json（2026-12-07〜）。取得済みのレースは取り直さない。アクセスは2秒間隔。
"""
import re, os, json, time, html, datetime, urllib.request, urllib.parse

JST = datetime.timezone(datetime.timedelta(hours=9))
DAY = os.environ.get('DAY') or datetime.datetime.now(JST).strftime('%Y%m%d')
VENUE = {'01': '札幌', '02': '函館', '03': '福島', '04': '新潟', '05': '東京', '06': '中山', '07': '中京', '08': '京都', '09': '阪神', '10': '小倉'}


def post(c):
    time.sleep(2)
    r = urllib.request.Request('https://www.jra.go.jp/JRADB/accessS.html', data=urllib.parse.urlencode({'cname': c}).encode(),
                               headers={'User-Agent': 'Mozilla/5.0 (yasukura-keiba results fetch)'})
    return urllib.request.urlopen(r, timeout=30).read().decode('cp932', 'ignore')


def clean(s):
    t = re.sub(r'<script.*?</script>', '', s, flags=re.S); t = re.sub(r'<[^>]+>', '|', t)
    t = t.replace('&nbsp;', ' '); t = re.sub(r'\s+', ' ', t); return re.sub(r'(\|\s*)+', '|', t)


def parse(s):
    rows = []
    tb = s[s.find('<tbody'):s.find('</tbody>')]
    for tr in re.findall(r'<tr>(.*?)</tr>', tb, re.S):
        g = lambda c: (lambda mm: re.sub(r'<[^>]+>', '', mm.group(1)).strip() if mm else '')(re.search(r'<td class="' + c + r'">(.*?)</td>', tr, re.S))
        num = g('num')
        if not num.isdigit(): continue
        place = g('place'); pop = g('pop')
        rows.append([int(place) if place.isdigit() else 0, int(num), int(pop) if pop.isdigit() else 0])
    if not rows or not any(r[0] for r in rows): return None
    p = clean(s); p = p[p.rfind('|払戻金|'):]

    def pay(key, n):
        seg = re.search(r'\|' + key + r'\|(.*?)\|(?:単勝|複勝|枠連|ワイド|馬連|馬単|3連複|3連単)\|', p + '|単勝|')
        out = []
        if seg:
            for c, y in re.findall(r'([\d-]+)\|([\d,]+)\|円', seg.group(1)):
                nums = [int(x) for x in c.split('-')]
                if len(nums) == n: out.append([nums, int(y.replace(',', ''))])
        return out
    top = [r[1] for r in sorted([r for r in rows if r[0]], key=lambda r: r[0])[:3]]
    return dict(top=top, pop={str(r[1]): r[2] for r in rows}, tan=pay('単勝', 1), fuku=pay('複勝', 1), wide=pay('ワイド', 2),
                umaren=pay('馬連', 2), umatan=pay('馬単', 2), sanpuku=pay('3連複', 3))


JRA_NK = {'01': '札幌', '02': '函館', '03': '福島', '04': '新潟', '05': '東京', '06': '中山', '07': '中京', '08': '京都', '09': '阪神', '10': '小倉'}


def main():
    """中央（2026-12-13〜 netkeiba から。JRA 公式は自動取得を 403 で拒否するようになったため切り替え）"""
    fp = f'results/{DAY}.json'
    out = json.load(open(fp)) if os.path.exists(fp) else {'date': DAY, 'races': {}}
    lst = nar_get(f'https://race.netkeiba.com/top/race_list_sub.html?kaisai_date={DAY}')
    ids = sorted(set(re.findall(r'result\.html\?race_id=(\d{12})', lst)))
    changed = False
    for rid in ids:
        v = JRA_NK.get(rid[4:6])
        if not v: continue
        r = str(int(rid[10:])); out['races'].setdefault(v, {})
        if r in out['races'][v]: continue
        x = nar_parse(nar_get(f'https://race.netkeiba.com/race/result.html?race_id={rid}'))
        if x: out['races'][v][r] = x; changed = True
    out['updated'] = datetime.datetime.now(JST).strftime('%H:%M')
    if changed:
        os.makedirs('results', exist_ok=True); json.dump(out, open(fp, 'w'), ensure_ascii=False, separators=(',', ':'))
    print('JRA', {v: len(x) for v, x in out['races'].items()})


def main_jra_official():
    fp = f'results/{DAY}.json'
    out = json.load(open(fp)) if os.path.exists(fp) else {'date': DAY, 'races': {}}
    m = post('pw01sli00/AF')
    days = sorted(set(re.findall(r'(pw01srl00\d{10}' + DAY + r'/[0-9A-F]{2})', m)))
    if not days:
        print('no results page for', DAY); return
    changed = False
    for dc in days:
        v = VENUE.get(dc[9:11], dc[9:11]); out['races'].setdefault(v, {})
        ds = post(dc)
        for rc in sorted(set(re.findall(r'(pw01sde01\d{20}/[0-9A-F]{2})', ds))):
            rno = str(int(rc[19:21]))
            if rno in out['races'][v]: continue
            r = parse(post(rc))
            if r: out['races'][v][rno] = r; changed = True
    out['updated'] = datetime.datetime.now(JST).strftime('%H:%M')
    if changed or not os.path.exists(fp):
        os.makedirs('results', exist_ok=True); json.dump(out, open(fp, 'w'), ensure_ascii=False, separators=(',', ':'))
    print({v: len(x) for v, x in out['races'].items()})


# ---- 地方の競走成績（2026-12-09〜 netkeiba 地方版から。keiba.go.jp は robots.txt で TodayRaceInfo の自動取得を禁止しているため切り替え）----
NAR_BABA = {'3': '帯広', '10': '盛岡', '11': '水沢', '18': '浦和', '19': '船橋', '20': '大井', '21': '川崎', '22': '金沢', '23': '笠松',
            '24': '名古屋', '27': '園田', '28': '姫路', '31': '高知', '32': '佐賀', '36': '門別'}
NK_VC = {'30': '36', '35': '10', '36': '11', '42': '18', '43': '19', '44': '20', '45': '21', '46': '22', '47': '23', '48': '24', '50': '27', '51': '28', '54': '31', '55': '32', '65': '3'}


def nar_get(url):
    time.sleep(2)
    r = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (yasukura-keiba results fetch)'})
    return urllib.request.urlopen(r, timeout=30).read().decode('utf-8', 'ignore')


def nar_parse(s):
    i = s.find('Payout_Detail_Table'); j = s.find('Result_Table')
    if i < 0 or j < 0: return None
    rows = []
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', s[j:i], re.S):
        rk = re.search(r'class="Rank">\s*(\d+)?', tr); nm = re.findall(r'class="Num[^"]*">\s*<div>\s*(\d+)', tr); pp = re.search(r'class="OddsPeople">\s*(\d+)', tr)
        if len(nm) < 2: continue
        rows.append([int(rk.group(1)) if rk and rk.group(1) else 0, int(nm[1]), int(pp.group(1)) if pp else 0])
    if not rows or not any(r[0] for r in rows): return None
    t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '|', s[i:i + 6000]))); t = re.sub(r'(\|\s*)+', '|', t)
    KEYS = ('単勝', '複勝', '枠連', '馬連', 'ワイド', '枠単', '馬単', '3連複', '3連単')  # 枠単（南関・金沢）が混ざらないように 12/10

    def grab(key, n):
        m = re.search(r'\|' + key + r'\|(.*?)(?=\|(?:' + '|'.join(k for k in KEYS if k != key) + r')\||\|var |$)', t)
        if not m: return []
        tk = m.group(1).split('|'); nums = [int(x) for x in tk if x.isdigit()]; yen = [int(x[:-1].replace(',', '')) for x in tk if re.match(r'^[\d,]+円$', x)]
        return [[nums[k * n:(k + 1) * n], y] for k, y in enumerate(yen) if len(nums) >= (k + 1) * n]
    top = [r[1] for r in sorted([r for r in rows if r[0]], key=lambda r: r[0])[:3]]
    return dict(top=top, pop={str(r[1]): r[2] for r in rows}, tan=grab('単勝', 1), fuku=grab('複勝', 1), wide=grab('ワイド', 2),
                umaren=grab('馬連', 2), umatan=grab('馬単', 2), sanpuku=grab('3連複', 3), santan=grab('3連単', 3))


def nar_main():
    fp = f'results/nar-{DAY}.json'
    out = json.load(open(fp)) if os.path.exists(fp) else {'date': DAY, 'races': {}}
    lst = nar_get(f'https://nar.netkeiba.com/top/race_list_sub.html?kaisai_date={DAY}')
    ids = sorted(set(re.findall(r'result\.html\?race_id=(\d{12})', lst)))  # 確定したレースだけ result へのリンクになる
    changed = False
    for rid in ids:
        if rid[6:10] != DAY[4:] or rid[4:6] not in NK_VC: continue
        v = NAR_BABA.get(NK_VC[rid[4:6]], rid[4:6]); r = str(int(rid[10:])); out['races'].setdefault(v, {})
        if r in out['races'][v]: continue
        x = nar_parse(nar_get(f'https://nar.netkeiba.com/race/result.html?race_id={rid}'))
        if x: out['races'][v][r] = x; changed = True
    out['updated'] = datetime.datetime.now(JST).strftime('%H:%M')
    if changed:
        os.makedirs('results', exist_ok=True); json.dump(out, open(fp, 'w'), ensure_ascii=False, separators=(',', ':'))
    print('NAR', {v: len(x) for v, x in out['races'].items()})


if __name__ == '__main__':
    import sys
    for f in ([main, nar_main] if len(sys.argv) < 2 else [{'jra': main, 'nar': nar_main}[sys.argv[1]]]):
        try: f()
        except Exception as e: print('ERR', f.__name__, e)
