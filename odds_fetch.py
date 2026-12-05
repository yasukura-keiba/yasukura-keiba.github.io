"""JRA公式から当日の単勝オッズと馬体重を取り、odds/YYYYMMDD.json に保存する（GitHub Actions で30分ごとに実行）
開催がない日は何もしない。アクセスは1.5秒間隔。
"""
import re, os, json, time, datetime, urllib.request, urllib.parse

JST = datetime.timezone(datetime.timedelta(hours=9))
NOW = datetime.datetime.now(JST); DAY = os.environ.get('DAY') or NOW.strftime('%Y%m%d')
VENUE = {'01': '札幌', '02': '函館', '03': '福島', '04': '新潟', '05': '東京', '06': '中山', '07': '中京', '08': '京都', '09': '阪神', '10': '小倉'}


def post(cname):
    time.sleep(1.5)
    req = urllib.request.Request('https://www.jra.go.jp/JRADB/accessO.html', data=urllib.parse.urlencode({'cname': cname}).encode(),
                                 headers={'User-Agent': 'Mozilla/5.0 (yasukura-keiba odds fetch)'})
    return urllib.request.urlopen(req, timeout=30).read().decode('cp932', 'ignore')


def main():
    menu = post('pw15oli00/6D')
    days = {c[9:11]: c for c in re.findall(r'(pw15orl00\d{18}/[0-9A-F]{2})', menu) if c.split('/')[0].endswith(DAY)}
    if not days:
        print('no races', DAY); return
    out = {'date': DAY, 'updated': NOW.strftime('%H:%M'), 'races': {}}
    for vc, c in sorted(days.items()):
        v = VENUE.get(vc, vc); out['races'][v] = {}
        lst = post(c)
        links = list(dict.fromkeys(re.findall(r'(pw151ouS3\d{2}\d{8}(\d{2})' + DAY + r'Z/[0-9A-F]{2})', lst)))
        for link, rno in links:
            s = post(link); r = {}
            for tr in s[s.find('<tbody'):s.find('</tbody>')].split('<tr>')[1:]:
                n = re.search(r'<td class="num">(\d+)', tr); o = re.search(r'<td class="odds_tan[^"]*">(?:<[^>]+>)*\s*([\d.]+)', tr)
                w = re.search(r'<td class="h_weight">\s*([^<]*?)\s*</td>', tr)
                fk = re.search(r'class="min">([\d.]+)<.*?class="max">([\d.]+)<', tr, re.S)
                if n: r[n.group(1)] = [float(o.group(1)) if o else None, 0, (w.group(1).strip() if w else ''), [float(fk.group(1)), float(fk.group(2))] if fk else None]
            ods = sorted([(x[0], k) for k, x in r.items() if x[0]])
            for i, (_, k) in enumerate(ods): r[k][1] = i + 1
            out['races'][v][str(int(rno))] = r
        print(v, len(links), 'races')
    os.makedirs('odds', exist_ok=True)
    json.dump(out, open(f'odds/{DAY}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    # 時系列の分析用（前日→当日のオッズの動き）に毎回のスナップショットを追記
    with open(f'odds/hist_{DAY}.jsonl', 'a') as fh: fh.write(json.dumps(out, ensure_ascii=False, separators=(',', ':')) + '\n')


if __name__ == '__main__':
    main()
