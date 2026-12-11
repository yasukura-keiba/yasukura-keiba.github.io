"""中央：JRA 公式の結果ページから「競走中の出来事等」と着順・馬番・馬名だけを取り出して保存する（GitHub Actions）  2026-12-11
新しい月から古い月へ（FROM の月まで）。1回の実行で最大 LIMIT ページ・WAIT 秒おき。取得済みは飛ばす。失敗が続いたら止める。
保存先 jraev/YYYYMMDD_場_RR.json：{rows:[[着順,馬番,馬名]], events:[...], victims:[馬番...]}"""
import re, os, sys, json, time, unicodedata, urllib.request, urllib.parse, datetime
BASE = 'https://www.jra.go.jp/JRADB/accessS.html'
OUT = 'jraev'; os.makedirs(OUT, exist_ok=True)
LIMIT = int(os.environ.get('LIMIT', 250)); WAIT = float(os.environ.get('WAIT', 3)); FROM = os.environ.get('FROM', '202601')
UA = {'User-Agent': 'Mozilla/5.0 (yasukura-keiba results fetch)'}
got = 0; fails = 0
def post(cname):
    global fails
    time.sleep(WAIT)
    try:
        s = urllib.request.urlopen(urllib.request.Request(BASE, data=urllib.parse.urlencode({'cname': cname}).encode(), headers=UA), timeout=30).read().decode('cp932', 'ignore')
        if len(s) < 3000: raise ValueError('short')
        fails = 0; return s
    except Exception as e:
        fails += 1; print('fail', cname, e, flush=True)
        if getattr(e, 'code', None) in (403, 429, 503) or fails >= 3: print('制限のサインなので終了'); sys.exit(0)
        return ''
def parse(s):
    t = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s))
    rows = []
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', s, re.S):
        rk = re.search(r'class="place"[^>]*>\s*(\d+|[^<\s]+)', tr); num = re.search(r'class="num"[^>]*>\s*(\d+)', tr); nm = re.search(r'class="horse"[^>]*>.*?<a[^>]*>\s*([^<]+?)\s*</a>', tr, re.S)
        if num and nm: rows.append([int(rk.group(1)) if rk and rk.group(1).isdigit() else 0, int(num.group(1)), nm.group(1).strip()])
    i = t.find('競走中の出来事等'); ev = []; vic = []
    if i >= 0:
        j = t.find('開催選択へ戻る', i); body = unicodedata.normalize('NFKC', t[i + 8:j if j > 0 else i + 3000]).strip()
        ev = [x.strip() for x in re.split(r'・\s', body) if x.strip()]
        vic = [int(x) for g in re.findall(r'被害馬[:：]\s*([0-9番・、\s]+)', body) for x in re.findall(r'(\d+)番', g)]
    return dict(rows=rows, events=ev, victims=vic)
top = post('pw01skl00999999/B3'); obj = dict(re.findall(r'objParam\["(\d{4})"\]="([0-9A-F]{2})"', top))
now = datetime.date.today(); y, m = now.year, now.month
while f'{y}{m:02d}' >= FROM:
    ym = f'{y}{m:02d}'; k = ym[2:]; m -= 1
    if m == 0: y -= 1; m = 12
    if k not in obj: continue
    ms = post(f'pw01skl10{ym}/{obj[k]}')
    for dc in sorted(set(re.findall(r'(pw01srl10\d{18}/[0-9A-F]{2})', ms)), reverse=True):
        date = dc.split('/')[0][-8:]; venue = dc[9:11]
        if date > now.strftime('%Y%m%d'): continue
        have = [f for f in os.listdir(OUT) if f.startswith(f'{date}_{venue}_')]
        if len(have) >= 12: continue
        ds = post(dc)
        for rc in sorted(set(re.findall(r'(pw01sde10\d{20}/[0-9A-F]{2})', ds))):
            rno = rc[19:21]; fn = os.path.join(OUT, f'{date}_{venue}_{rno}.json')
            if os.path.exists(fn): continue
            s = post(rc)
            if s and '着順' in s:
                json.dump(parse(s), open(fn, 'w'), ensure_ascii=False, separators=(',', ':')); got += 1
            if got >= LIMIT: print('上限', got); sys.exit(0)
        print(ym, date, venue, got, flush=True)
print('完了', got)
