"""JRA公式から当日の確定したレース結果（着順・払戻）を取り、results/YYYYMMDD.json に保存する
GitHub Actions で15分ごとに実行。取得済みのレースは取り直さない。アクセスは2秒間隔。
"""
import re, os, json, time, datetime, urllib.request, urllib.parse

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


def main():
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


if __name__ == '__main__':
    main()
