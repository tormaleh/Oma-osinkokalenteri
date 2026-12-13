#!/usr/bin/env python3
"""Conservative pilot. Only published Fortum AGM decisions, no estimates promoted."""
import argparse
import datetime as dt
import json
import re
import sys
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
AGM = 'https://www.fortum.com/investors/annual-general-meeting'
TERMS = 'https://www.fortum.com/legal/legal-notice'
AGENT = 'Osinkokalenteri/1.4.1 (weekly public dividend decision check)'
MONTHS = 'January February March April May June July August September October November December'.split()

class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript', 'template'): self.skip += 1
    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript', 'template') and self.skip: self.skip -= 1
    def handle_data(self, data):
        if not self.skip: self.parts.append(data)
    def text(self):
        return re.sub(r'\s+', ' ', ' '.join(self.parts)).strip()

def html_text(html):
    p = Text(); p.feed(html); return p.text()

def download(url):
    # No credentials, retries, or bypasses; respect robots and HTTP restrictions.
    def get(address):
        req = urllib.request.Request(address, headers={'User-Agent': AGENT})
        with urllib.request.urlopen(req, timeout=20) as res:
            if urlparse(res.geturl()).hostname != 'www.fortum.com':
                raise ValueError('Odottamaton uudelleenohjaus')
            b = res.read(3_000_001)
            if len(b) > 3_000_000: raise ValueError('Liian suuri vastaus')
            return b.decode(res.headers.get_content_charset() or 'utf-8', errors='strict')
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(get('https://www.fortum.com/robots.txt').splitlines())
    if not rp.can_fetch(AGENT, url): raise ValueError('robots.txt estää haun')
    return get(url)

def parse_fortum(html, year=2027):
    text = html_text(html)
    # Require explicit resolution, a single per-share value, prior financial year,
    # and payment date (not record date). Never infer status from a mere proposal.
    pattern = (r'Annual General Meeting resolved that a dividend of EUR\s+(\d+(?:[.,]\d+)?)\s+per share will be paid for the financial year that ended on 31 December\s+'
               + str(year-1) + r'\b[^.]{0,350}\.\s*(?:The record date of the dividend payment is [^.]{0,180}?\s+and the dividend will be paid on|The dividend will be paid on|The dividend will be paid to the shareholders on)\s+(\d{1,2})\s+(' + '|'.join(MONTHS) + r')\s+' + str(year) + r'\b')
    matches = re.findall(pattern, text, flags=re.I)
    if len(set(matches)) != 1: return None
    # Multiple or special instalments require a separate adapter and manual review.
    if re.search(r'dividend[^.]{0,100}(?:instalments|installments|second instalment|second installment)', text, re.I): return None
    amount, day, month = matches[0]
    amount = float(amount.replace(',', '.'))
    if not 0 < amount <= 20: return None
    date = dt.date(year, MONTHS.index(month.title())+1, int(day))
    return [date.strftime('%m-%d'), amount, True]

def update(data, item, today):
    if data.get('schema') != 1 or data.get('year') != 2027: raise ValueError('Väärä tietokantaversio')
    row, = [c for c in data['catalog'] if 'fortum' in c['names']]
    if row['currency'] != 'EUR' or len(row['items']) != 1:
        return False, 'Ristiriita: nykyinen Fortum-sääntö ei ole yksieräinen EUR-sääntö; säilytetty.'
    old = row['items'][0]
    if old == item: return False, 'Vahvistettu tieto on jo tietokannassa.'
    if len(old) == 3 and old[2]: return False, 'Ristiriita vahvistetun maksun kanssa; tarkistettava käsin.'
    row.update(items=[item], source=AGM, note='Fortumin julkinen yhtiökokouspäätös. Tarkistettu '+today+'.')
    data['published'] = today
    return True, 'Fortumin vahvistettu 2027 maksuerä päivitetty.'

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--fixture', type=Path); ap.add_argument('--dry-run', action='store_true'); args = ap.parse_args()
    today = dt.datetime.now(ZoneInfo('Europe/Helsinki')).date().isoformat()
    file = ROOT/'dividends-2027.json'
    data = json.loads(file.read_text(encoding='utf-8'))
    changed = False
    try:
        html = args.fixture.read_text(encoding='utf-8') if args.fixture else download(AGM)
        item = parse_fortum(html)
        if item: changed, message = update(data, item, today)
        else: message = 'Ei yksiselitteistä vahvistettua vuoden 2027 maksuerää tunnistetussa muodossa. Aiempi tieto säilytetty.'
        result = 'updated' if changed else 'unchanged'
    except Exception as e:
        result = 'error'; message = 'Haku tai tulkinta epäonnistui: '+type(e).__name__+'. Aiempi tieto säilytetty.'
    report = {'checked': today, 'result': result, 'message': message, 'source': AGM, 'coverage': 'Fortum (pilotti); Nasdaq ei käytössä; muut omistukset eivät päivity automaattisesti.'}
    print(json.dumps(report, ensure_ascii=False))
    if not args.dry_run and not args.fixture:
        if changed: file.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        (ROOT/'update-status.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return 0

if __name__ == '__main__': sys.exit(main())
