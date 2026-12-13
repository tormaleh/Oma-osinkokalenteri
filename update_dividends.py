#!/usr/bin/env python3
"""1.4.2: bounded weekly checks of public issuer decisions; no paid services."""
import argparse
import datetime as dt
import json
import re
import sys
import urllib.request
import urllib.robotparser
import urllib.error
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse, urljoin
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
AGM = 'https://www.fortum.com/investors/annual-general-meeting'
TERMS = 'https://www.fortum.com/legal/legal-notice'
AGENT = 'Osinkokalenteri/1.4.2 (weekly public dividend decision check)'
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

ALLOWED = {'www.fortum.com', 'www.kesko.fi', 'www.orionpharma.com',
           'production.orionpharma.com', 'production.orion.fi', 'www.orion.fi'}
KESKO = 'https://www.kesko.fi/en/investor/share-information/dividend-policy-and-dividend/'
ORION = 'https://www.orionpharma.com/investors/corporate-governance/agm/agm-2027/'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def download(url):
    # No credentials or bypasses. Check robots for each origin and redirect.
    opener = urllib.request.build_opener(NoRedirect())
    def valid(address):
        p = urlparse(address)
        return p.scheme == 'https' and p.hostname in ALLOWED and not p.username and not p.password and p.port in (None, 443)
    def get(address):
        if not valid(address): raise ValueError('Lähde ei ole sallittu')
        req = urllib.request.Request(address, headers={'User-Agent': AGENT})
        with opener.open(req, timeout=10) as res:
            b = res.read(3_000_001)
            if len(b) > 3_000_000: raise ValueError('Liian suuri vastaus')
            return b.decode(res.headers.get_content_charset() or 'utf-8', errors='strict')
    for _ in range(4):
        if not valid(url): raise ValueError('Lähde ei ole sallittu')
        p = urlparse(url)
        rp = urllib.robotparser.RobotFileParser()
        try:
            rp.parse(get('https://' + p.hostname + '/robots.txt').splitlines())
        except urllib.error.HTTPError as e:
            if e.code != 404: raise
            rp.parse([])
        if not rp.can_fetch(AGENT, url): raise ValueError('robots.txt estää haun')
        try:
            return get(url)
        except urllib.error.HTTPError as e:
            if e.code not in (301, 302, 303, 307, 308) or not e.headers.get('Location'): raise
            url = urljoin(url, e.headers['Location'])
    raise ValueError('Liian monta uudelleenohjausta')

class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            href = dict(attrs).get('href')
            if href: self.links.append(href)

def orion_release_links(html):
    parser = Links()
    parser.feed(html)
    links = set()
    for href in parser.links:
        url = urljoin(ORION, href)
        p = urlparse(url)
        path = p.path.lower()
        if (p.scheme == 'https' and p.hostname in ALLOWED
            and 'orion' in p.hostname and '/stock-releases/2027/' in path
            and 'decisions-taken' in path and 'annual-general-meeting' in path):
            links.add(p._replace(query='', fragment='').geturl())
    return sorted(links)

NUMBER = r'(\d+(?:[.,]\d+)?)'
DATE = r'(\d{1,2})\s+(' + '|'.join(MONTHS) + r')\s+(20\d{2})'
def amount(value):
    from decimal import Decimal
    return Decimal(value.replace(',', '.'))

def parse_installments(html, issuer, year=2027):
    """Require a resolved total, correct financial year, complete instalments
    and exact arithmetic. Only cash payments in the target calendar year."""
    text = html_text(html)
    if issuer == 'kesko':
        head = (r'Annual General Meeting(?:\s+' + str(year) + r')?\s+resolved to distribute,\s*based on the adopted balance sheet for '
                + str(year-1) + r',\s*a dividend of\s*€\s*' + NUMBER + r'\s+per share')
        marker = r'dividend will be paid in four instalments'
        pattern = (r'The (first|second|third|fourth) instalment of\s*€\s*' + NUMBER
                   + r'\s+per share[^.!?]{0,800}?\.\s*The dividend instalment pay date is\s*' + DATE)
        count = 4
    elif issuer == 'orion':
        head = (r'The AGM resolved[^.]{0,160}?that a dividend of EUR\s+' + NUMBER
                + r'\s+per share will be paid on the basis of the Balance Sheet confirmed for the financial year that ended on 31 December\s+' + str(year-1))
        marker = r'dividend is paid in two instalments'
        pattern = (r'The record date for the (first|second) instalment of EUR\s+' + NUMBER
                   + r'\s+per share is\s+\d{1,2}\s+[A-Za-z]+\s+20\d{2}\s+and the payment date is\s+' + DATE)
        count = 2
    else:
        raise ValueError('Tuntematon yhtiö')
    headers = list(re.finditer(head, text, re.I))
    if len(headers) != 1: return None
    section = text[headers[0].end():headers[0].end()+2400]
    if not re.search(marker, section, re.I): return None
    rows = re.findall(pattern, section, re.I)
    if len(rows) != count or len({r[0].lower() for r in rows}) != count: return None
    total = amount(headers[0].group(1))
    if not 0 < total <= 20 or sum(amount(r[1]) for r in rows) != total: return None
    dates = [dt.date(int(y), MONTHS.index(m.title())+1, int(d)) for _, _, d, m, y in rows]
    if dates != sorted(set(dates)) or any(d.year not in (year, year+1) for d in dates): return None
    if issuer == 'kesko' and ([d.month for d in dates] != [4,7,10,1] or dates[-1].year != year+1): return None
    if issuer == 'orion' and any(d.year != year for d in dates): return None
    return [[d.strftime('%m-%d'), float(amount(r[1])), True] for d, r in zip(dates,rows) if d.year == year]

def apply_installments(data, issuer, items, source, today):
    row, = [c for c in data['catalog'] if issuer in c['names']]
    if row['currency'] != 'EUR': raise ValueError('Valuuttaristiriita')
    old = row['items']
    # Preserve Kesko's January cash payment from the previous AGM.
    prior = [p for p in old if issuer == 'kesko' and p[0].startswith('01-') and len(p)==3 and p[2] is True]
    if issuer == 'kesko' and len(prior) != 1: return False, 'Tammikuun vahvistettu erä puuttuu; käsitarkistus.'
    new = sorted(prior + items)
    confirmed = [p for p in old if len(p)==3 and p[2] is True]
    if any(p not in new for p in confirmed): return False, 'Ristiriita vahvistetun tiedon kanssa; käsitarkistus.'
    if new == old: return False, 'Vahvistettu tieto on jo tietokannassa.'
    row.update(items=new, source=source, note='Vahvistetut kalenterivuoden 2027 maksut. Tarkistettu '+today+'.')
    data['published'] = today
    return True, 'Vahvistetut maksuerät päivitetty.'

def check_issuer(data, issuer, today):
    source = {'fortum': AGM, 'kesko': KESKO, 'orion': ORION}[issuer]
    try:
        html = download(source)
        if issuer == 'fortum':
            item = parse_fortum(html)
            changed, msg = update(data, item, today) if item else (False, 'Ei tunnistettua vahvistettua maksuerää.')
        elif issuer == 'kesko':
            items = parse_installments(html, issuer)
            changed, msg = apply_installments(data, issuer, items, source, today) if items else (False, 'Ei tunnistettua uutta täydellistä osinkopäätöstä.')
        else:
            links = orion_release_links(html)
            if len(links) != 1:
                return {'issuer': issuer, 'result': 'unchanged', 'message': 'Ei yksiselitteistä linkkiä vuoden 2027 päätöstiedotteeseen.', 'source': source}
            source = links[0]
            items = parse_installments(download(source), issuer)
            changed, msg = apply_installments(data, issuer, items, source, today) if items else (False, 'Ei tunnistettua uutta täydellistä osinkopäätöstä.')
        return {'issuer': issuer, 'result': 'updated' if changed else 'unchanged', 'message': msg, 'source': source}
    except Exception as e:
        return {'issuer': issuer, 'result': 'error', 'message': type(e).__name__ + ': haku tai tulkinta epäonnistui; aiempi tieto säilytetty.', 'source': source}

def self_test():
    # Synthetic test documents, not real forecasts or published decisions.
    k = 'Annual General Meeting 2027 resolved to distribute, based on the adopted balance sheet for 2026, a dividend of €1.00 per share. The dividend will be paid in four instalments.'
    for n, d in zip(('first','second','third','fourth'), ('8 April 2027','23 July 2027','22 October 2027','21 January 2028')):
        k += ' The '+n+' instalment of €0.25 per share is to be paid to shareholders. The dividend instalment pay date is '+d+'.'
    assert parse_installments(k,'kesko') == [['04-08',.25,True],['07-23',.25,True],['10-22',.25,True]]
    assert parse_installments(k.replace('€1.00','€1.10'),'kesko') is None
    assert parse_installments(k.replace('resolved','proposed'),'kesko') is None
    o = 'The AGM resolved that a dividend of EUR 2.00 per share will be paid on the basis of the Balance Sheet confirmed for the financial year that ended on 31 December 2026. The dividend is paid in two instalments. The record date for the first instalment of EUR 1.00 per share is 26 March 2027 and the payment date is 2 April 2027. The record date for the second instalment of EUR 1.00 per share is 20 October 2027 and the payment date is 27 October 2027.'
    assert parse_installments(o,'orion') == [['04-02',1.,True],['10-27',1.,True]]
    assert parse_installments(o.replace('December 2026','December 2025'),'orion') is None
    assert parse_installments(o.replace('resolved','proposed'),'orion') is None
    data = {'catalog':[{'names':['kesko'],'currency':'EUR','items':[['01-21',.22,True],['04-01',.20]]}]}
    assert apply_installments(data,'kesko',parse_installments(k,'kesko'),KESKO,'2027-03-25')[0]
    assert data['catalog'][0]['items'][0] == ['01-21',.22,True]
    assert not apply_installments(data,'kesko',[['04-08',.50,True]],KESKO,'2027-03-26')[0]
    print('1.4.2: parser and preservation self-tests passed.')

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
    ap = argparse.ArgumentParser()
    ap.add_argument('--fixture', type=Path)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--self-test', action='store_true')
    args = ap.parse_args()
    self_test()
    if args.self_test: return 0
    today = dt.datetime.now(ZoneInfo('Europe/Helsinki')).date().isoformat()
    file = ROOT/'dividends-2027.json'
    data = json.loads(file.read_text(encoding='utf-8'))
    if data.get('schema') != 1 or data.get('year') != 2027: raise ValueError('Väärä tietokantaversio')
    if args.fixture:
        print(parse_fortum(args.fixture.read_text(encoding='utf-8')))
        return 0
    results = [check_issuer(data, name, today) for name in ('fortum','kesko','orion')]
    changed = any(r['result']=='updated' for r in results)
    errors = any(r['result']=='error' for r in results)
    report = {
        'checked':today, 'result':'updated' if changed else ('error' if errors else 'unchanged'),
        'message':' | '.join(r['issuer'].title()+': '+r['message'] for r in results),
        'source':AGM,
        'coverage':'Fortum, Kesko, Orion (3/7); Nasdaq, Nordea, Sampo, Elisa ja XACT eivät vielä automaattisessa haussa.',
        'sources':results, 'version':'1.4.2'
    }
    print(json.dumps(report, ensure_ascii=False))
    if not args.dry_run:
        if changed: file.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        (ROOT/'update-status.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return 0

if __name__ == '__main__': sys.exit(main())
