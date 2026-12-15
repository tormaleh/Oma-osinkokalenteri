#!/usr/bin/env python3
"""1.5.6: bounded weekly checks of public issuer decisions; no paid services."""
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
AGENT = 'Osinkokalenteri/1.5.6 (weekly public dividend decision check)'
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
           'production.orionpharma.com', 'production.orion.fi', 'www.orion.fi',
           'www.nordea.com', 'www.sampo.com', 'elisa.com', 'www.xact.se', 'xact.se',
           'www.kone.com', 'www.aktia.com', 'www.mandatum.fi', 'company.marimekko.com', 'www.noho.fi', 'harviagroup.com', 'www.kemira.com', 'www.huhtamaki.com', 'www.neste.com', 'investors.konecranes.com', 'www.upm.com',
           'www.wartsila.com', 'www.metso.com', 'www.valmet.com', 'www.storaenso.com', 'www.nokia.com', 'fiskarsgroup.com', 'www.vaisala.com', 'www.almamedia.fi', 'www.raisio.com', 'www.sanoma.com', 'www.posti.com', 'tokmannigroup.com', 'www.olvigroup.fi', 'apetit.fi',
           'www.atria.com', 'www.outokumpu.com', 'enento.com', 'www.hiabgroup.com', 'gofore.com', 'investors.orthexgroup.com', 'www.scanfil.com', 'yritys.lumo.fi', 'www.kalmarglobal.com', 'www.ponsse.com', 'www.evli.com', 'group.inderes.fi', 'relais.fi', 'capman.com', 'www.terveystalo.com', 'unitedbankers.fi', 'www.sijoittajat.lapwall.fi', 'yritys.nokianrenkaat.fi', 'www.investors.puuilo.fi', 'www.ssab.com',
           'www.fodelia.fi', 'sijoittajat.nokianpanimo.fi', 'www.teliacompany.com', 'digia.com', 'www.etteplan.com', 'anora.com',
           'www.aspo.com', 'taaleri.com', 'investors.f-secure.com', 'investor.consti.fi', 'kreategroup.fi', 'www.investorshouse.fi', 'www.loihde.com', 'sijoittajat.viafinservice.fi', 'www.tieto.com'}
KESKO = 'https://www.kesko.fi/en/investor/share-information/dividend-policy-and-dividend/'
ORION = 'https://www.orionpharma.com/investors/corporate-governance/agm/agm-2027/'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def download(url, pdf=False):
    # No credentials or bypasses. Check robots for each origin and redirect.
    opener = urllib.request.build_opener(NoRedirect())
    def valid(address):
        p = urlparse(address)
        return p.scheme == 'https' and p.hostname in ALLOWED and not p.username and not p.password and p.port in (None, 443)
    def get(address, binary=False):
        if not valid(address): raise ValueError('Lähde ei ole sallittu')
        req = urllib.request.Request(address, headers={'User-Agent': AGENT})
        with opener.open(req, timeout=10) as res:
            b = res.read(3_000_001)
            if len(b) > 3_000_000: raise ValueError('Liian suuri vastaus')
            return b if binary else b.decode(res.headers.get_content_charset() or 'utf-8', errors='strict')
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
            if pdf:
                p = urlparse(url)
                if p.hostname != 'www.olvigroup.fi' or not p.path.startswith('/app/uploads/') or not p.path.lower().endswith('.pdf') or p.query:
                    raise ValueError('Olvin PDF-lähde ei ole sallittu')
            return get(url, binary=pdf)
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
    print('1.5.6: parser and preservation self-tests passed.')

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


# Public issuer material only; no protected feeds, credentials, or copied articles.
# One bounded check per source, with one optional Nordea decision release.
NORDEA = 'https://www.nordea.com/en/news-insights/press-room/stock-exchange-releases'
NORDEA_DIV = 'https://www.nordea.com/en/investors/dividend'
SAMPO = 'https://www.sampo.com/governance/annual-general-meeting/'
ELISA = 'https://elisa.com/corporate/governance/annual-general-meeting/'
XACT = 'https://www.xact.se/sv/news'
NEW_SOURCES = {'nordea': NORDEA_DIV, 'sampo': SAMPO, 'elisa': ELISA, 'xact': XACT}
NEW_KEYS = {'nordea':'nordea','sampo':'sampo','elisa':'elisa','xact':'xact högutdelande'}

def unique(rows):
    vals = set(rows)
    return next(iter(vals)) if len(vals) == 1 else None

def payment(d, m, value, year=2027, months=MONTHS):
    value = amount(value)
    if not 0 < value <= 100: raise ValueError('Osinkomäärä ei läpäise tarkistusta')
    date = dt.date(year, [x.lower() for x in months].index(m.lower())+1, int(d))
    return [date.strftime('%m-%d'), float(value), True]

def parse_sampo(html, year=2027):
    text = html_text(html)
    p = (r'(?:The Annual General Meeting|The AGM) decided to distribute a dividend of EUR\s+' + NUMBER
         + r'\s+per share for\s+' + str(year-1) + r'\b[^.]{0,80}\.'
         + r'[\s\S]{0,450}?Dividend payment date for shareholders whose shares are registered with Euroclear Finland Oy,\s*'
         + DATE)
    rows = [r for r in re.findall(p,text,re.I) if int(r[3]) == year]
    hit = unique(rows)
    return {0:payment(hit[1],hit[2],hit[0],year)} if hit else {}

def nordea_release_links(html, year=2027):
    parser = Links(); parser.feed(html)
    urls = set()
    for href in parser.links:
        url = urljoin(NORDEA,href); p = urlparse(url)
        path = p.path.lower()
        if p.scheme=='https' and p.hostname=='www.nordea.com' and re.search(r'/en/press/'+str(year)+r'-\d{2}-\d{2}/',path):
            if 'annual-general-meeting-'+str(year)+'-and-decisions' in path:
                urls.add(p._replace(query='',fragment='').geturl())
    return sorted(urls)

def parse_nordea_ordinary(html, year=2027):
    text = html_text(html)
    p = (r'The AGM decided on a dividend payment of EUR\s+'+NUMBER+
         r'\s+per share based on the annual accounts adopted for the financial year ended on 31 December\s+'+str(year-1)+
         r'\b[^.]{0,40}\.[\s\S]{0,1000}?The dividend payment date is\s+'+DATE)
    hit = unique([r for r in re.findall(p,text,re.I) if int(r[3])==year])
    if not hit: return {}
    item = payment(hit[1],hit[2],hit[0],year)
    return {0:item} if int(item[0][:2]) <= 6 else {}

def parse_nordea_midyear(html, year=2027):
    text = html_text(html)
    p = (r'Based on the authorisation granted by the Annual General Meeting of\s+\d{1,2}\s+[A-Za-z]+\s+'+str(year)+
         r',\s*the Board of Directors decided on\s+\d{1,2}\s+[A-Za-z]+\s+'+str(year)+
         r'\s+on the distribution of a mid-year dividend of EUR\s+'+NUMBER+
         r'\s+per share\.[\s\S]{0,300}?The payment date for the mid-year dividend is\s+'+DATE)
    hit = unique([r for r in re.findall(p,text,re.I) if int(r[3])==year])
    if not hit: return {}
    item = payment(hit[1],hit[2],hit[0],year)
    return {1:item} if int(item[0][:2]) >= 7 else {}

def parse_elisa(html, year=2027):
    # The AGM page distinguishes actual decisions from preliminary schedules.
    # Do not use the latter, or a mere authorisation to distribute dividends.
    text = html_text(html)
    sections = re.findall(r'Dividend record and payment dates:\s*(.*?)(?=Preliminary record and payment dates:|AGM materials|$)',text,re.I)
    if len(sections)!=1: return {}
    p = (DATE+r'\s+Dividend record date,\s*(first|second|third|fourth) instalment EUR\s+'+NUMBER+
         r'\s+'+DATE+r'\s+Dividend payment date,\s*\4 instalment')
    rows = re.findall(p,sections[0],re.I)
    out = {}
    mapping = {'first':1,'second':2,'third':3,'fourth':0}
    for rd,rm,ry,ordinal,value,pd,pm,py in rows:
        if int(py)!=year or int(ry)!=year: continue
        slot = mapping[ordinal.lower()]
        item = payment(pd,pm,value,year)
        # A fourth instalment belongs to the preceding AGM and is paid early in the year.
        # The other instalments must be in the corresponding calendar quarter.
        month = int(item[0][:2])
        if (month-1)//3 != slot: continue
        if slot in out and out[slot]!=item: return {}
        out[slot]=item
    return out

SW_MONTHS = 'januari februari mars april maj juni juli augusti september oktober november december'.split()
SW_ALIASES = {'sep':'september','nov':'november','mar':'mars','apr':'april','jun':'juni','jul':'juli','aug':'augusti','okt':'oktober'}
def parse_xact(html, year=2027):
    text = html_text(html)
    # Require the actual annual distribution notice dated in the target year.
    head = (r'Fastställd utdelning i XACT Norden Högutdelande\s+Pressmeddelande\s+Stockholm\s+\d{1,2}\s+[A-Za-z]+\s+'
            +str(year)+r'\s+Utdelningsbeloppet[^.]{0,300}?XACT Nordic High Dividend Low Volatility \(UCITS ETF\), har fastställts till totalt SEK\s+'+NUMBER+r'\s+per fondandel')
    matches = list(re.finditer(head,text,re.I))
    if len(matches)!=1: return {}
    match = matches[0]
    section = text[match.end():match.end()+3500].split('Ovanstående gäller')[0]
    p = r'Utdelning\s+([1-4])\s*[–—-]\s*SEK\s+'+NUMBER+r'(?:(?!Utdelning\s+[1-4]).){0,600}?(\d{1,2})\s+([A-Za-z]+)\s+Utbetalningsdag'
    rows = re.findall(p,section,re.I)
    if len(rows)!=4 or {r[0] for r in rows}!={'1','2','3','4'}: return {}
    if sum(amount(r[1]) for r in rows)!=amount(match.group(1)): return {}
    out = {int(n)-1:payment(d,SW_ALIASES.get(m.lower(),m),v,year,SW_MONTHS) for n,v,d,m in rows}
    if [int(out[i][0][:2]) for i in range(4)] != [3,5,9,11]: return {}
    return out

def apply_slots(data, issuer, updates, source, today):
    row, = [c for c in data['catalog'] if NEW_KEYS[issuer] in c['names']]
    expected = {'nordea':2,'sampo':1,'elisa':4,'xact':4}[issuer]
    currency = 'SEK' if issuer=='xact' else 'EUR'
    old = row['items']
    if row['currency']!=currency or len(old)!=expected:
        return False,'Ny maksurytmi tai valuuttaristiriita; käsitarkistus.'
    old = sorted(old)
    new = list(old)
    for i,item in updates.items():
        if not 0<=i<expected: raise ValueError('Virheellinen maksuerä')
        if len(old[i])==3 and old[i][2] is True and old[i]!=item:
            return False,'Ristiriita aiemman vahvistetun erän kanssa; käsitarkistus.'
        new[i]=item
    if len({p[0] for p in new})!=expected or new!=sorted(new):
        return False,'Maksuerien järjestysristiriita; käsitarkistus.'
    if new==old: return False,'Vahvistettu tieto on jo tietokannassa.'
    row.update(items=new, source=source, note='Vahvistetut erät lähteestä; muut erät ennusteita. Tarkistettu '+today+'.')
    data['published']=today
    return True,'Päivitettiin '+str(sum(a!=b for a,b in zip(old,new)))+' maksuerää.'

def check_new(data, issuer, today):
    source = NEW_SOURCES[issuer]
    try:
        html = download(source)
        if issuer=='nordea':
            updates = parse_nordea_midyear(html)
            row, = [c for c in data['catalog'] if 'nordea' in c['names']]
            # Until ordinary dividend is confirmed, search the official release index.
            if not (len(row['items'][0])==3 and row['items'][0][2] is True):
                links = nordea_release_links(download(NORDEA))
                if len(links)==1:
                    ordinary = parse_nordea_ordinary(download(links[0]))
                    if ordinary:
                        updates.update(ordinary)
                        source = links[0] if len(updates)==1 else NORDEA_DIV
        else:
            updates = {'sampo':parse_sampo,'elisa':parse_elisa,'xact':parse_xact}[issuer](html)
        changed, msg = apply_slots(data,issuer,updates,source,today) if updates else (False,'Ei tunnistettua vahvistettua vuoden 2027 maksuerää; aiempi tieto säilytetty.')
        return {'issuer':issuer,'result':'updated' if changed else 'unchanged','message':msg,'source':source}
    except Exception as e:
        return {'issuer':issuer,'result':'error','message':type(e).__name__+': haku tai tulkinta epäonnistui; aiempi tieto säilytetty.','source':source}

def new_self_test():
    # Synthetic fixtures (not actual dividend decisions).
    sa = 'The AGM decided to distribute a dividend of EUR 0.40 per share for 2026. Dividend payment date for shareholders whose shares are registered with Euroclear Finland Oy, 30 April 2027'
    assert parse_sampo(sa)=={0:['04-30',.4,True]}
    assert not parse_sampo(sa.replace('decided','proposed'))
    no = 'The AGM decided on a dividend payment of EUR 0.90 per share based on the annual accounts adopted for the financial year ended on 31 December 2026. The dividend payment date is 2 April 2027.'
    assert parse_nordea_ordinary(no)=={0:['04-02',.9,True]}
    assert not parse_nordea_ordinary(no.replace('2026','2025'))
    nm = 'Based on the authorisation granted by the Annual General Meeting of 24 March 2027, the Board of Directors decided on 16 July 2027 on the distribution of a mid-year dividend of EUR 0.30 per share. The payment date for the mid-year dividend is 13 August 2027.'
    assert parse_nordea_midyear(nm)=={1:['08-13',.3,True]}
    el = 'Dividend record and payment dates: 10 February 2027 Dividend record date, fourth instalment EUR 0.60 17 February 2027 Dividend payment date, fourth instalment Preliminary record and payment dates: 7 April 2027 Dividend record date, first instalment EUR 0.60 15 April 2027 Dividend payment date, first instalment AGM materials'
    assert parse_elisa(el)=={0:['02-17',.6,True]}
    assert not parse_elisa(el.replace('Dividend record and payment dates:','Preliminary dates:',1))
    xa = 'Fastställd utdelning i XACT Norden Högutdelande Pressmeddelande Stockholm 23 januari 2027 Utdelningsbeloppet i rubricerad börshandlad fond, legalt namn XACT Nordic High Dividend Low Volatility (UCITS ETF), har fastställts till totalt SEK 8,00 per fondandel. '
    for i,m in enumerate(('mars','maj','sep','nov'),1):
        xa += 'Utdelning '+str(i)+' – SEK 2,00 10 '+m+' Avstämningsdag 15 '+m+' Utbetalningsdag '
    xa += 'Ovanstående gäller om inte annat offentliggörs.'
    assert parse_xact(xa)=={0:['03-15',2.,True],1:['05-15',2.,True],2:['09-15',2.,True],3:['11-15',2.,True]}
    assert not parse_xact(xa.replace('8,00','9,00'))
    assert not parse_xact(xa.replace('januari 2027','januari 2026'))
    data={'catalog':[{'names':['nordea'],'currency':'EUR','items':[['04-02',.9],['08-13',.34]]}]}
    assert apply_slots(data,'nordea',{0:['04-03',1.,True]},NORDEA,'2027-03-25')[0]
    assert data['catalog'][0]['items'][1]==['08-13',.34]
    assert not apply_slots(data,'nordea',{0:['04-04',1.,True]},NORDEA,'2027-03-26')[0]
    print('1.5.6: additional parser and preservation self-tests passed.')



# Conservative issuer-specific adapters: missing match is not proof of no decision.
EXTRA = {
    'kone': ('https://www.kone.com/global/en/investors/share-and-shareholders/dividends-and-splits.html', 1),
    'aktia': ('https://www.aktia.com/en/investors/shareholder-information/dividends', 1),
    'mandatum': ('https://www.mandatum.fi/en/group/investors/share/dividend/', 1),
    'marimekko': ('https://company.marimekko.com/investors/share-information/share-and-share-capital/', 1),
    'noho': ('https://www.noho.fi/en/investors/share-information/dividend/', 3),
    'harvia': ('https://harviagroup.com/harvias-share/dividend/', 2),
    'kemira': ('https://www.kemira.com/investors/share-information/dividend/', 2),
    'huhtamäki': ('https://www.huhtamaki.com/en/investors/share-and-shareholders/dividend/', 2),
    'neste': ('https://www.neste.com/investors/corporate-governance/annual-general-meeting/agm-2027', 1),
    'konecranes': ('https://investors.konecranes.com/agm-2027', 1),
    'upm': ('https://www.upm.com/investors/governance/general-meeting/', 2),
}
M = '(' + '|'.join(MONTHS) + ')'
D = r'(\d{1,2})\s+' + M + r'\s*,?\s*'
MD = M + r'\s+(\d{1,2}),?\s+'
N = r'(\d+(?:[.,]\d+)?)'

def extra_parse(html, issuer, year=2027, today=None):
    text = html_text(html)
    y, fy = str(year), str(year-1)
    today = today or dt.date.today()
    def one(pattern, paid=False):
        hit = unique(re.findall(pattern,text,re.I))
        if not hit: return {}
        value, day, month = hit
        item = payment(day,month,value,year)
        if paid and dt.date.fromisoformat(y+'-'+item[0]) > today: return {}
        return {0:item}
    if issuer == 'kone':
        return one(r'General Meeting was held in Helsinki on '+M.replace('(','(?:')+r' \d{1,2}, '+y+
                   r'\.\s*The General Meeting approved dividends[^.]{0,80}?EUR\s+\d+(?:[.,]\d+)? for each of the class A shares and EUR\s+'+N+
                   r' for each of the outstanding class B shares\.\s*The date of record for dividend distribution is [^.]{0,70}?and the payment date for dividend distribution\s+'+D+y)
    if issuer == 'aktia':
        return one(r'A dividend of EUR\s+'+N+r' per share was paid from the parent company.s distributable funds\.\s*The dividend was paid out on '+D+y,paid=True)
    if issuer == 'mandatum':
        return one(r'Year for which the dividend was paid\s+Dividend per share, EUR\s+Paid dividends, total, EUR million\s+Dividend payment date\s+'+fy+r'\s+'+N+r'\s+[\d ,.]+\s+'+D+y,paid=True)
    if issuer == 'marimekko':
        return one(r'Dividend for '+fy+r'\s+A dividend of EUR\s+'+N+r' is paid for '+fy+
                   r'\.\s*The dividend payout record date is [^.]{0,60}?and the dividend payout date '+D+y)
    if issuer == 'neste':
        return one(r'The AGM approved the Board of Directors. proposal that a dividend of EUR\s+'+N+
                   r' per share will be paid on the basis of the approved balance sheet for '+fy+
                   r'\.\s*The dividend will be paid to shareholders[^.]{0,350}?\.\s*The dividend will be paid on '+D+y)
    if issuer == 'konecranes':
        if re.search(r'(?:AGM|General Meeting) (?:also )?decided on a share issue without payment',text,re.I): return {}
        return one(r'approved the Company.s annual accounts for the fiscal year '+fy+
                   r'[^.]{0,400}\.\s*Distribution of dividend\s+The AGM approved the Board.s proposal that a dividend of EUR\s+'+N+
                   r' per share be distributed[^.]{0,130}\.\s*The dividend shall be paid to shareholders[^.]{0,400}\.\s*The dividend shall be paid on '+D+y)
    if issuer == 'harvia':
        head=r'Dividend for the year '+fy+r'\s+The Annual General Meeting held on '+D+y+r' approved[^.]{0,120}?EUR\s+'+N+r' per share be paid as dividend[^.]{0,130}\.'
        h=list(re.finditer(head,text,re.I))
        if len(h)!=1: return {}
        tail=text[h[0].end():h[0].end()+2200]
        first=unique(re.findall(r'The first instalment,\s*EUR\s+'+N+r' per share, (?:will be|was) paid to shareholders[^.]{0,400}\.\s*The dividend (?:will be|was) paid on '+D+y,tail,re.I))
        if not first or amount(first[0])>amount(h[0].group(3)): return {}
        return {0:payment(first[1],first[2],first[0],year)}
    if issuer == 'kemira':
        head=r'The Annual General Meeting, held on '+MD+y+r', approved[^.]{0,120}?dividend of EUR\s+'+N+r' per share for (?:the for )?the financial year '+fy+r'\.'
        h=list(re.finditer(head,text,re.I))
        if len(h)!=1: return {}
        tail=text[h[0].end():h[0].end()+1800]
        first=unique(re.findall(r'The first installment of EUR\s+'+N+r' per share (?:will be|was) paid to a shareholder[^.]{0,350}\.\s*The dividend (?:shall be|was) paid on '+MD+y,tail,re.I))
        if not first or amount(first[0])>amount(h[0].group(3)): return {}
        return {0:payment(first[2],first[1],first[0],year)}
    if issuer == 'noho':
        head=r'Annual General Meeting resolved that,?\s*a dividend of EUR\s+'+N+r'(?:\s*\([\d.,]+\))? per share will be paid based on the adopted balance sheet of the financial period ending on 31 December '+fy+r'\.'
        pattern=r'The (first|second|third) instalment of EUR\s+'+N+r' per share shall be paid to a shareholder[^.]{0,400}\.\s*The payment date(?: for this instalment)? is '+D+y
        count=3; us=False
    elif issuer == 'huhtamäki':
        head=r'Annual General Meeting resolved that an aggregate dividend of EUR\s+'+N+r' per share be paid based on the balance sheet adopted for the financial period ended on December 31, '+fy+r'\.'
        pattern=r'The (first|second) dividend instalment,\s*EUR\s+'+N+r' per share, (?:was|will be) paid to shareholders[^.]{0,450}\.\s*The payment date for the (?:first|second) dividend instalment (?:was|is|will be) '+MD+y
        count=2; us=True
    elif issuer == 'upm':
        head=r'Annual General Meeting adopted the financial statements for '+fy+r' and resolved on a dividend of (?:€\s*|EUR\s+)'+N+r' per share for the financial period '+fy+r'\.'
        pattern=r'The (first|second) dividend instalment of (?:€\s*|EUR\s+)'+N+r' per share will be paid to shareholders[^.]{0,450}\.\s*The payment date for the (?:first|second) dividend instalment is '+MD+y
        count=2; us=True
    else:
        return {}
    h=list(re.finditer(head,text,re.I))
    if len(h)!=1: return {}
    rows=re.findall(pattern,text[h[0].end():h[0].end()+3500],re.I)
    if len(rows)!=count or len({row[0].lower() for row in rows})!=count: return {}
    if sum(amount(row[1]) for row in rows)!=amount(h[0].group(1)): return {}
    order={'first':0,'second':1,'third':2}
    out={order[n.lower()]:payment(b if us else a,a if us else b,v,year) for n,v,a,b in rows}
    if sorted(p[0] for p in out.values())!=[out[i][0] for i in range(count)]: return {}
    if len({p[0] for p in out.values()})!=count: return {}
    return out

def extra_decision_link(html, base, issuer, year=2027):
    parser=Links(); parser.feed(html)
    found=set()
    for href in parser.links:
        url=urljoin(base,href); p=urlparse(url); path=p.path.lower()
        if p.scheme!='https' or p.hostname!=urlparse(base).hostname or p.username or p.password: continue
        if issuer=='upm':
            ok=bool(re.search(r'/news-and-stories/releases/'+str(year)+r'/\d{2}/',path) and 'decisions-of-upm' in path and 'annual-general-meeting' in path)
        else:
            ok='/press/' in path and 'resolutions-of-konecranes' in path and 'annual-general-meeting' in path
        if ok: found.add(p._replace(query='',fragment='').geturl())
    return next(iter(found)) if len(found)==1 else None

def fetch_extra(issuer, today):
    source, _ = EXTRA[issuer]
    try:
        html=download(source)
        if issuer=='upm':
            links=Links(); links.feed(html)
            pages=set()
            for href in links.links:
                u=urljoin(source,href); p=urlparse(u)
                if p.scheme=='https' and p.hostname=='www.upm.com' and p.path.rstrip('/')=='/investors/governance/general-meeting/2027':
                    pages.add(p._replace(query='',fragment='').geturl())
            if len(pages)==1:
                source=next(iter(pages)); html=download(source)
        if issuer in ('upm','konecranes'):
            link=extra_decision_link(html,source,issuer)
            if not link:
                return {},source,'unchanged','Vuoden 2027 päätöstiedotteen linkkiä ei tunnistettu.'
            source=link; html=download(source)
        updates=extra_parse(html,issuer,today=dt.date.fromisoformat(today))
        return updates,source,'unchanged','Ei tunnistettua vahvistettua maksua; aiempi tieto säilytetty.'
    except Exception as e:
        return {},source,'error',type(e).__name__+': haku tai tulkinta epäonnistui; aiempi tieto säilytetty.'

def apply_extra(data, issuer, updates, source, today):
    row,=[r for r in data['catalog'] if issuer in r['names']]
    old=sorted(row['items'])
    if row['currency']!='EUR' or len(old)!=EXTRA[issuer][1]:
        return False,'Valuutta tai maksurytmi poikkeaa; käsitarkistus.'
    new=list(old)
    for i,item in updates.items():
        if not 0<=i<len(old): raise ValueError('Virheellinen maksuerä')
        if len(old[i])==3 and old[i][2] is True and old[i]!=item:
            return False,'Ristiriita vahvistetun erän kanssa; käsitarkistus.'
        new[i]=item
    if new!=sorted(new) or len({p[0] for p in new})!=len(new):
        return False,'Maksuerien järjestysristiriita; käsitarkistus.'
    if new==old: return False,'Tunnistetut vahvistetut erät ovat jo tietokannassa.'
    row.update(items=new,source=source,note='Tunnistetut vahvistetut erät päivitetty '+today+'. Muut erät ovat ennusteita.')
    data['published']=today
    return True,'Päivitettiin '+str(sum(a!=b for a,b in zip(old,new)))+' maksuerää.'

def check_extra(data,today):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={name:pool.submit(fetch_extra,name,today) for name in EXTRA}
        results=[]
        for name,future in futures.items():
            updates,source,status,message=future.result()
            if updates:
                try:
                    changed,message=apply_extra(data,name,updates,source,today)
                    status='updated' if changed else 'unchanged'
                except Exception as e:
                    status='error';message=type(e).__name__+': tietokanta säilytetty.'
            results.append({'issuer':name,'result':status,'message':message,'source':source})
    return results

def extra_self_test():
    # Synthetic examples, not real announcements.
    k='General Meeting was held in Helsinki on March 5, 2027. The General Meeting approved dividends in line with the proposal of EUR 1.1975 for each of the class A shares and EUR 1.20 for each of the outstanding class B shares. The date of record for dividend distribution is 9 March 2027, and the payment date for dividend distribution 16 March 2027.'
    assert extra_parse(k,'kone')=={0:['03-16',1.2,True]}
    assert not extra_parse(k.replace('approved dividends','proposed dividends'),'kone')
    a='A dividend of EUR 0.60 per share was paid from the parent company’s distributable funds. The dividend was paid out on 14 April 2027.'
    assert extra_parse(a,'aktia',today=dt.date(2027,4,15))=={0:['04-14',.6,True]}
    assert not extra_parse(a,'aktia',today=dt.date(2027,4,13))
    m='Year for which the dividend was paid Dividend per share, EUR Paid dividends, total, EUR million Dividend payment date 2026 0.50 250 21 May 2027'
    assert extra_parse(m,'mandatum',today=dt.date(2027,5,22))=={0:['05-21',.5,True]}
    assert not extra_parse(m.replace('2026','2025'),'mandatum',today=dt.date(2027,5,22))
    ma='Dividend for 2026 A dividend of EUR 0.30 is paid for 2026. The dividend payout record date is 20 April 2027 and the dividend payout date 27 April 2027.'
    assert extra_parse(ma,'marimekko')=={0:['04-27',.3,True]}
    ne='The AGM approved the Board of Directors’ proposal that a dividend of EUR 0.30 per share will be paid on the basis of the approved balance sheet for 2026. The dividend will be paid to shareholders registered on 27 March 2027. The dividend will be paid on 7 April 2027.'
    assert extra_parse(ne,'neste')=={0:['04-07',.3,True]}
    kc='The meeting approved the Company’s annual accounts for the fiscal year 2026, and the proposals. Distribution of dividend The AGM approved the Board’s proposal that a dividend of EUR 0.60 per share be distributed from the assets. The dividend shall be paid to shareholders registered on 30 March 2027. The dividend shall be paid on 8 April 2027.'
    assert extra_parse(kc,'konecranes')=={0:['04-08',.6,True]}
    assert not extra_parse(kc+' The AGM also decided on a share issue without payment.','konecranes')
    ha='Dividend for the year 2026 The Annual General Meeting held on 15 April 2027 approved the proposal that EUR 0.80 per share be paid as dividend. The first instalment, EUR 0.40 per share, will be paid to shareholders registered on 17 April 2027. The dividend will be paid on 24 April 2027.'
    assert extra_parse(ha,'harvia')=={0:['04-24',.4,True]}
    ke='The Annual General Meeting, held on March 19, 2027, approved a dividend of EUR 0.80 per share for the financial year 2026. The first installment of EUR 0.40 per share will be paid to a shareholder registered on March 23, 2027. The dividend shall be paid on April 8, 2027.'
    assert extra_parse(ke,'kemira')=={0:['04-08',.4,True]}
    no='Annual General Meeting resolved that, a dividend of EUR 0.30 per share will be paid based on the adopted balance sheet of the financial period ending on 31 December 2026.'
    for n,d in zip(('first','second','third'),('15 May','19 August','18 November')):
        no+=' The '+n+' instalment of EUR 0.10 per share shall be paid to a shareholder on the record date. The payment date is '+d+' 2027.'
    assert extra_parse(no,'noho')=={0:['05-15',.1,True],1:['08-19',.1,True],2:['11-18',.1,True]}
    assert not extra_parse(no.replace('0.30','0.40'),'noho')
    hu='Annual General Meeting resolved that an aggregate dividend of EUR 1.00 per share be paid based on the balance sheet adopted for the financial period ended on December 31, 2026.'
    up='Annual General Meeting adopted the financial statements for 2026 and resolved on a dividend of EUR 1.00 per share for the financial period 2026.'
    for n,d in zip(('first','second'),('May 11','October 8')):
        hu+=' The '+n+' dividend instalment, EUR 0.50 per share, was paid to shareholders on the record date. The payment date for the '+n+' dividend instalment was '+d+', 2027.'
        up+=' The '+n+' dividend instalment of EUR 0.50 per share will be paid to shareholders on the record date. The payment date for the '+n+' dividend instalment is '+d+', 2027.'
    for issuer,fixture in [('huhtamäki',hu),('upm',up)]:
        assert extra_parse(fixture,issuer)=={0:['05-11',.5,True],1:['10-08',.5,True]}
        assert not extra_parse(fixture.replace('resolved','proposed'),issuer)
    data={'catalog':[{'names':['harvia'],'currency':'EUR','items':[['04-24',.3],['10-26',.4]]}]}
    assert apply_extra(data,'harvia',{0:['04-25',.4,True]},EXTRA['harvia'][0],'2027-04-15')[0]
    assert data['catalog'][0]['items'][1]==['10-26',.4]
    assert not apply_extra(data,'harvia',{0:['04-26',.4,True]},EXTRA['harvia'][0],'2027-04-16')[0]
    print('1.5.6: extra issuer checks passed.')



# 1.5.6: all remaining catalogue entries have an official source monitor.
# Never infer payment dates from invitations, authorisations, or generic dates.
LAST_SOURCES = {
    'wärtsilä': ('https://www.wartsila.com/investors/governance/general-meeting', 2),
    'metso': ('https://www.metso.com/corporate/investors/governance/agm/', 2),
    'valmet': ('https://www.valmet.com/investors/governance/annual-general-meeting/', 2),
    'stora enso': ('https://www.storaenso.com/en/investors/governance/annual-general-meeting', 2),
    'nokia': ('https://www.nokia.com/about-us/investors/stock-information/dividend/', 4),
    'fiskars': ('https://fiskarsgroup.com/investors/corporate-governance/annual-general-meeting-of-shareholders/', 4),
    'vaisala': ('https://www.vaisala.com/en/investors/corporate-governance/general-meetings', 1),
    'alma media': ('https://www.almamedia.fi/en/investors/governance/general-meeting/', 1),
    'raisio': ('https://www.raisio.com/en/investors/corporate-governance/annual-general-meeting/', 1),
    'sanoma': ('https://www.sanoma.com/en/investors/corporate-governance/annual-general-meetings/', 3),
    'posti': ('https://www.posti.com/en/investors/agm', 2),
    'tokmanni': ('https://tokmannigroup.com/en/investors/corporate-governance/general-meetings/', 2),
    'olvi': ('https://www.olvigroup.fi/en/investors/corporate-governance/annual-general-meeting-shareholders/', 2),
    'apetit': ('https://apetit.fi/en/for-investors/governance/annual-general-meeting/', 1),
}

class LabelledLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]; self.href=None; self.label=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':
            self.href=dict(attrs).get('href'); self.label=[]
    def handle_data(self,data):
        if self.href: self.label.append(data)
    def handle_endtag(self,tag):
        if tag=='a' and self.href:
            self.links.append((self.href,' '.join(self.label)))
            self.href=None; self.label=[]

def decision_links(html,base,year=2027,annual=False):
    p=LabelledLinks();p.feed(html);found=set()
    for href,label in p.links:
        u=urlparse(urljoin(base,href))
        words=re.sub(r'[-_/]+',' ',u.path+' '+label).lower()
        if u.scheme!='https' or u.hostname!=urlparse(base).hostname or u.username or u.password or u.port not in (None,443): continue
        if re.search(r'\.(pdf|docx?|xlsx?|zip|pptx?)$',u.path,re.I): continue
        if re.search(r'\b(notice|invitation|proposals?|registration|minutes|webcast)\b',words):continue
        if not re.search(r'\b(annual general meeting|agm)\b',words):continue
        if annual:
            if not re.search(r'\b'+str(year)+r'\b',words) or re.search(r'\b(resolutions?|decisions?)\b',words):continue
            if '/investor' not in u.path and '/governance' not in u.path:continue
        else:
            if not re.search(r'\b(resolutions?|decisions?|decided)\b',words):continue
            if re.search(r'\b20\d{2}\b',words) and not re.search(r'\b'+str(year)+r'\b',words):continue
        url=u._replace(fragment='').geturl()
        if url.rstrip('/')!=base.rstrip('/'):found.add(url)
    return sorted(found)

def last_parse(html,issuer,year=2027):
    text=html_text(html);y,fy=str(year),str(year-1)
    def single(pattern,us=False,slot=0):
        hit=unique(re.findall(pattern,text,re.I))
        if not hit:return {}
        v,a,b=hit
        return {slot:payment(b if us else a,a if us else b,v,year)}
    if issuer=='wärtsilä':
        # The approved total includes any explicitly decided extraordinary dividend.
        head=(r'The Meeting approved the Board of Directors.s? proposal that a (?:base )?dividend of EUR\s+'+N+r' per share'
              +r'(?: plus an extraordinary dividend of EUR\s+'+N+r' per share, totalling EUR\s+'+N+r' per share)?'
              +r',? shall be paid for the financial year '+fy+r'\.\s*The dividend shall be paid in two instalments\.')
        h=list(re.finditer(head,text,re.I))
        if len(h)!=1:return {}
        base,extra,total=h[0].groups()
        if extra is not None and amount(base)+amount(extra)!=amount(total):return {}
        expected=amount(total if total is not None else base)
        tail=text[h[0].end():h[0].end()+2200]
        first=unique(re.findall(r'The first instalment(?: of the base dividend)? of EUR\s+'+N+
                    r' per share(?: plus an extraordinary dividend of EUR\s+'+N+r' per share, totalling EUR\s+'+N+r' per share)?'
                    +r',? shall be paid to the shareholders[^.]{0,600}\.\s*The payment day for this instalment is '+D+y,tail,re.I))
        second=unique(re.findall(r'The second instalment of EUR\s+'+N+
                    r' per share shall be paid in [A-Za-z]+\s+'+y+r'\.[^.]{0,650}\.\s*The second instalment is paid on '+D+y,tail,re.I))
        if not first or not second:return {}
        v,e,t,d,m=first;v2,d2,m2=second
        if bool(e)!=bool(extra):return {}
        if e and (amount(v)+amount(e)!=amount(t) or amount(e)!=amount(extra)):return {}
        v1=t if t else v
        if amount(v1)+amount(v2)!=expected:return {}
        one,two=payment(d,m,v1,year),payment(d2,m2,v2,year)
        return {0:one,1:two} if one[0]<two[0] else {}
    if issuer=='nokia':
        p=(r'On '+D+r'20\d{2}, the Board resolved to distribute a dividend of EUR\s+'+N+
           r' per share\.\s*The dividend record date (?:was|is|will be) '+D+y+
           r' and the dividend (?:was paid|will be paid) on '+D+y)
        out={}
        for bd,bm,v,rd,rm,pd,pm in re.findall(p,text,re.I):
            item=payment(pd,pm,v,year);slot=(int(item[0][:2])-1)//3
            if slot in out and out[slot]!=item:return {}
            out[slot]=item
        return out
    if issuer=='vaisala':
        if not re.search(r'Annual General Meeting was held on '+MD+y,text,re.I):return {}
        return single(r'Annual General Meeting resolved a dividend of EUR\s+'+N+
                      r' per share\.\s*The record date for the dividend payment is '+M.replace('(','(?:')+r'\s+\d{1,2},?\s+'+y+
                      r', and the payment date is '+MD+y,True)
    if issuer=='alma media':
        return single(r'AGM resolved to pay a dividend of EUR\s+'+N+r' per share for the financial year '+fy+
                      r'\.\s*The dividend shall be paid to shareholders[^.]{0,450}\.\s*The dividend payment date is '+D+y)
    if issuer=='apetit':
        return single(r'Annual General Meeting decided, in accordance with the Board of Director.s proposal, that a dividend of EUR\s+'+N+
                      r' per share will be paid for the financial year '+fy+
                      r'\.\s*The dividend will be paid to a shareholder[^.]{0,450}\.\s*The dividend is to be paid on '+D+y)
    if issuer=='tokmanni':
        if not re.search(r'Annual General Meeting was held on '+D+y,text,re.I):return {}
        return single(r'In accordance with the Board.s proposal, the first instalment of the dividend, EUR\s+'+N+
                      r' per share, will be paid to shareholders[^.]{0,500}\.\s*The first dividend payment date will be '+D+y)
    if issuer=='metso':
        head=r'AGM resolved to approve[^.]{0,100}?to pay a dividend of EUR\s+'+N+r' per share for the financial year '+fy+r' in two installments\.'
        pat=r'The first dividend instalment of EUR\s+'+N+r' per share shall be paid on '+MD+y
        us=True
    elif issuer=='valmet':
        head=r'Annual General Meeting decided to pay a dividend of EUR\s+'+N+r' per share for the financial year which ended on December 31, '+fy+r'\.'
        pat=r'The first instalment of EUR\s+'+N+r' per share will be paid to shareholders[^.]{0,500}\.\s*The dividend will be paid on '+MD+y
        us=True
    elif issuer=='fiskars':
        head=r'Annual General Meeting decided, in accordance with the proposal of the Board of Directors, to pay a dividend of EUR\s+'+N+r' per share for the financial period that ended on December 31, '+fy+r'\.'
        pat=r'The first instalment of EUR\s+'+N+r' per share shall be paid to a shareholder[^.]{0,500}\.\s*The payment date for this instalment is '+MD+y
        us=True
    elif issuer=='posti':
        head=r'Annual General Meeting resolved[^.]{0,120}?that a dividend of EUR\s+'+N+r' per share be paid based on the balance sheet adopted for the financial year '+fy+r'\.'
        pat=r'The (first|second) dividend instalment of EUR\s+'+N+r' per share will be paid to shareholders[^.]{0,500}\.\s*The payment date for the (?:first|second) dividend instalment is '+MD+y
        us=True
    elif issuer=='sanoma':
        if not re.search(r'Annual General Meeting \(AGM\) was held on '+D+y,text,re.I):return {}
        head=r'AGM resolved that a dividend (?:on|of) EUR\s+'+N+r' per share shall be paid\.'
        pat=r'The (first|second|third) instalment of EUR\s+'+N+r' per share shall be paid[^.]{0,500}\.\s*(?:The (?:first|second|third) instalment shall be paid[^.]{0,500}\.\s*)?The payment date for this instalment is '+D+y
        us=False
    elif issuer=='stora enso':
        head=r'AGM resolved[^.]{0,150}?distribute a dividend of EUR\s+'+N+r' per share for the year '+fy+r' in two instalments'
        h=list(re.finditer(head,text,re.I))
        if len(h)!=1:return {}
        tail=text[h[0].end():h[0].end()+2600]
        rows=re.findall(r'The (first|second) dividend instalment, EUR\s+'+N+r' per share, shall be paid[^.]{0,600}\.\s*The (?:first|second) dividend instalment shall be paid on(?: or about)? '+D+y,tail,re.I)
        if len(rows)!=2 or {r[0].lower() for r in rows}!={'first','second'} or sum(amount(r[1]) for r in rows)!=amount(h[0].group(1)):return {}
        return {0 if n.lower()=='first' else 1:payment(d,m,v,year) for n,v,d,m in rows if re.search(r'\bDividend payment:\s*'+re.escape(d)+r'\s+'+re.escape(m)+r'\s+'+y,tail,re.I)}
    else:return {}
    heads=list(re.finditer(head,text,re.I))
    if len(heads)!=1:return {}
    h=heads[0];tail=text[h.end():h.end()+2800]
    if issuer in ('metso','valmet','fiskars'):
        hit=unique(re.findall(pat,tail,re.I))
        if not hit:return {}
        v,a,b=hit
        if amount(v)>amount(h.group(1)):return {}
        return {0:payment(b,a,v,year)}
    rows=re.findall(pat,tail,re.I);count=LAST_SOURCES[issuer][1]
    order={'first':0,'second':1,'third':2}
    if len(rows)!=count or len({row[0].lower() for row in rows})!=count:return {}
    if sum(amount(row[1]) for row in rows)!=amount(h.group(1)):return {}
    out={order[n.lower()]:payment(b if us else a,a if us else b,v,year) for n,v,a,b in rows}
    return out if [out[i][0] for i in range(count)]==sorted({p[0] for p in out.values()}) else {}

def last_fetch(issuer):
    if issuer=='olvi':return olvi_fetch_decision()
    source,count=LAST_SOURCES[issuer]
    try:
        html=download(source);updates=last_parse(html,issuer)
        if updates:return updates,source,'unchanged',''
        annual=decision_links(html,source,annual=True)
        if len(annual)==1:
            source=annual[0];html=download(source);updates=last_parse(html,issuer)
            if updates:return updates,source,'unchanged',''
        decisions=decision_links(html,source)
        if len(decisions)==1:
            source=decisions[0];html=download(source);updates=last_parse(html,issuer)
            if updates:return updates,source,'unchanged',''
            return {},source,'review','Päätöstiedote löytyi, mutta maksueriä ei voitu vahvistaa koneellisesti.'
        if len(decisions)>1:return {},source,'review','Useita päätöslinkkejä; tarkista lähde.'
        # Report target-year minutes and release references without downloading
        # documents or third-party sites, including Nasdaq.
        if issuer in ('raisio','olvi'):
            p=LabelledLinks();p.feed(html)
            for href,label in p.links:
                words=re.sub(r'[-_/]+',' ',urlparse(href).path+' '+label).lower()
                if re.search(r'\b2027\b',words) and re.search(r'\b(minutes|resolutions?|decisions?|stock exchange release)\b',words) and not re.search(r'\b(notice|proposals?|invitation)\b',words):
                    return {},source,'review','Vuoden 2027 päätösasiakirjan viite löytyi; tarkista yhtiön lähdesivu käsin.'
        return {},source,'unchanged','Ei tunnistettua vahvistettua maksua. Aiempi tieto säilytetty.'
    except Exception as e:
        return {},source,'error',(type(e).__name__+(' HTTP '+str(e.code) if isinstance(e,urllib.error.HTTPError) else ''))+': lähdehaku epäonnistui; aiempi tieto säilytetty.'

def last_apply(data,issuer,updates,source,today):
    row,=[r for r in data['catalog'] if issuer in r['names']]
    old=sorted(row['items'])
    if row['currency']!='EUR' or len(old)!=LAST_SOURCES[issuer][1]:
        return 'review','Maksurytmi tai valuutta muuttunut; tarkista käsin.'
    new=list(old)
    for i,item in updates.items():
        if not 0<=i<len(old):return 'review','Tuntematon maksuerä.'
        if len(old[i])==3 and old[i][2] is True and old[i]!=item:
            return 'review','Ristiriita aiemman vahvistetun erän kanssa.'
        new[i]=item
    if new!=sorted(new) or len({p[0] for p in new})!=len(new):return 'review','Maksupäivien ristiriita.'
    if new==old:return 'unchanged','Tunnistetut maksut ovat jo tietokannassa.'
    row.update(items=new,source=source,note='Tunnistetut vahvistetut erät tarkistettu '+today+'. Muut erät ennusteita.')
    data['published']=today
    return 'updated','Vahvistettuja eräpäivityksiä: '+str(sum(a!=b for a,b in zip(old,new)))

def check_last(data,today):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures={name:pool.submit(last_fetch,name) for name in LAST_SOURCES}
        results=[]
        for name,f in futures.items():
            updates,source,status,message=f.result()
            if updates:
                try:status,message=last_apply(data,name,updates,source,today)
                except Exception as e:status,message='error',type(e).__name__+': aiempi tieto säilytetty.'
            results.append({'issuer':name,'result':status,'message':message,'source':source,
                            'mode':'monitor' if name=='raisio' else 'parser'})
        return results

def last_self_test():
    samples={
      'alma media':('AGM resolved to pay a dividend of EUR 0.50 per share for the financial year 2026. The dividend shall be paid to shareholders on the record date. The dividend payment date is 20 April 2027.',{0:['04-20',.5,True]}),
      'vaisala':('Annual General Meeting was held on March 24, 2027. The Annual General Meeting resolved a dividend of EUR 0.80 per share. The record date for the dividend payment is March 26, 2027, and the payment date is April 2, 2027.',{0:['04-02',.8,True]}),
      'apetit':('Annual General Meeting decided, in accordance with the Board of Director’s proposal, that a dividend of EUR 0.60 per share will be paid for the financial year 2026. The dividend will be paid to a shareholder on the record date. The dividend is to be paid on 24 April 2027.',{0:['04-24',.6,True]}),
      'metso':('AGM resolved to approve the proposal to pay a dividend of EUR 0.40 per share for the financial year 2026 in two installments. The first dividend instalment of EUR 0.20 per share shall be paid on May 4, 2027. The second payment date would be October 30, 2027.',{0:['05-04',.2,True]}),
      'valmet':('Annual General Meeting decided to pay a dividend of EUR 1.40 per share for the financial year which ended on December 31, 2026. The first instalment of EUR 0.70 per share will be paid to shareholders on the record date. The dividend will be paid on April 9, 2027.',{0:['04-09',.7,True]}),
      'fiskars':('Annual General Meeting decided, in accordance with the proposal of the Board of Directors, to pay a dividend of EUR 0.80 per share for the financial period that ended on December 31, 2026. The first instalment of EUR 0.20 per share shall be paid to a shareholder on the record date. The payment date for this instalment is March 20, 2027.',{0:['03-20',.2,True]}),
      'tokmanni':('Annual General Meeting was held on 28 April 2027. In accordance with the Board’s proposal, the first instalment of the dividend, EUR 0.20 per share, will be paid to shareholders on the record date. The first dividend payment date will be 13 May 2027.',{0:['05-13',.2,True]}),
      'nokia':('On 23 January 2027, the Board resolved to distribute a dividend of EUR 0.04 per share. The dividend record date is 28 January 2027 and the dividend will be paid on 6 February 2027.',{0:['02-06',.04,True]}),
      'posti':('Annual General Meeting resolved that a dividend of EUR 0.80 per share be paid based on the balance sheet adopted for the financial year 2026. The first dividend instalment of EUR 0.40 per share will be paid to shareholders on the record date. The payment date for the first dividend instalment is April 24, 2027. The second dividend instalment of EUR 0.40 per share will be paid to shareholders on the record date. The payment date for the second dividend instalment is October 26, 2027.',{0:['04-24',.4,True],1:['10-26',.4,True]}),
      'sanoma':('Annual General Meeting (AGM) was held on 7 May 2027. AGM resolved that a dividend on EUR 0.42 per share shall be paid. The first instalment of EUR 0.14 per share shall be paid to shareholders. The payment date for this instalment is 19 May 2027. The second instalment of EUR 0.14 per share shall be paid to shareholders. The payment date for this instalment is 22 September 2027. The third instalment of EUR 0.14 per share shall be paid to shareholders. The payment date for this instalment is 10 November 2027.',{0:['05-19',.14,True],1:['09-22',.14,True],2:['11-10',.14,True]}),
      'stora enso':('AGM resolved that the Company shall distribute a dividend of EUR 0.25 per share for the year 2026 in two instalments. The first dividend instalment, EUR 0.13 per share, shall be paid to shareholders. The first dividend instalment shall be paid on or about 8 April 2027. The second dividend instalment, EUR 0.12 per share, shall be paid to shareholders. The second dividend instalment shall be paid on or about 2 October 2027. Dividend payment: 8 April 2027 Dividend payment: 2 October 2027',{0:['04-08',.13,True],1:['10-02',.12,True]})
    }
    for name,(fixture,expected) in samples.items():
        assert last_parse(fixture,name)==expected,name
        assert not last_parse(fixture.replace('2027','2025'),name),name
    wa='The Meeting approved the Board of Directors’ proposal that a base dividend of EUR 0.60 per share plus an extraordinary dividend of EUR 0.40 per share, totalling EUR 1.00 per share, shall be paid for the financial year 2026. The dividend shall be paid in two instalments. The first instalment of the base dividend of EUR 0.30 per share plus an extraordinary dividend of EUR 0.40 per share, totalling EUR 0.70 per share, shall be paid to the shareholders on the record date. The payment day for this instalment is 23 March 2027. The second instalment of EUR 0.30 per share shall be paid in September 2027. The dividend record date is 16 September 2027. The second instalment is paid on 23 September 2027.'
    assert last_parse(wa,'wärtsilä')=={0:['03-23',.7,True],1:['09-23',.3,True]}
    regular=wa.replace('a base dividend of EUR 0.60 per share plus an extraordinary dividend of EUR 0.40 per share, totalling EUR 1.00 per share,','a dividend of EUR 0.60 per share').replace('of the base dividend of EUR 0.30 per share plus an extraordinary dividend of EUR 0.40 per share, totalling EUR 0.70 per share,','of EUR 0.30 per share')
    assert last_parse(regular,'wärtsilä')=={0:['03-23',.3,True],1:['09-23',.3,True]}
    assert not last_parse(wa.replace('approved','considered'),'wärtsilä')
    assert not last_parse(wa.replace('EUR 1.00','EUR 1.10'),'wärtsilä')
    assert not last_parse(samples['nokia'][0].replace('resolved','proposed'),'nokia')
    assert not last_parse(samples['posti'][0].replace('0.80','0.90'),'posti')
    assert not last_parse(samples['stora enso'][0].split('Dividend payment:')[0],'stora enso')
    base=LAST_SOURCES['alma media'][0]
    html='<a href="/en/investors/governance/general-meeting/2027/">Annual General Meeting 2027</a><a href="https://evil.example/agm/2027">AGM 2027</a><a href="/notice-agm-2027">Notice AGM 2027</a>'
    assert decision_links(html,base,annual=True)==[base+'2027/']
    d={'catalog':[{'names':['metso'],'currency':'EUR','items':[['05-04',.2],['10-30',.2]]}]}
    assert last_apply(d,'metso',{0:['05-05',.3,True]},base,'2027-04-25')[0]=='updated'
    assert last_apply(d,'metso',{0:['05-06',.3,True]},base,'2027-04-26')[0]=='review'
    assert d['catalog'][0]['items'][1]==['10-30',.2]
    print('1.5.6: remaining issuer parser, source and preservation tests passed.')


# 1.5.6: source coverage is separate from historical forecast coverage.
MORE_SOURCES = {
    'atria': ('https://www.atria.com/en/investors/general-meetings/', 1, 'parser'),
    'outokumpu': ('https://www.outokumpu.com/en/investors/governance/agm-information', 2, 'parser'),
    'enento': ('https://enento.com/general-meetings/', 2, 'partial'),
    'hiab': ('https://www.hiabgroup.com/en/investor-relations/governance/shareholder-meetings/', 1, 'parser'),
    'gofore': ('https://gofore.com/en/invest/governance/general-meetings/', 1, 'parser'),
    'orthex': ('https://investors.orthexgroup.com/share/dividend-payout/', 2, 'parser'),
    'scanfil': ('https://www.scanfil.com/investors-old/corporate-governance/annual-general-meetings', 1, 'parser'),
    'lumo': ('https://yritys.lumo.fi/sijoittajat/hallinnointi/yhtiokokoukset/', 1, 'parser'),
    'kalmar': ('https://www.kalmarglobal.com/investors/governance/general-meeting/', 1, 'parser'),
    'ponsse': ('https://www.ponsse.com/en/company/investors/annual-general-meeting', 1, 'parser'),
    'evli': ('https://www.evli.com/en/investor-relations/corporate-governance/general-meeting-of-shareholders', 1, 'monitor'),
    'inderes': ('https://group.inderes.fi/fi/hallinnointi/hallinnoinnin_periaatteet/yhtiokokous', 1, 'monitor'),
    'relais': ('https://relais.fi/en/governance/annual-general-meetings/', 2, 'monitor'),
    'capman': ('https://capman.com/shareholders/governance/general-meetings/', 2, 'monitor'),
    'terveystalo': ('https://www.terveystalo.com/en/company/investors/corporate-governance/annual-general-meeting', 2, 'monitor'),
    'united bankers': ('https://unitedbankers.fi/en/united-bankers-plc/share/dividend-policy/', 2, 'monitor'),
    'lapwall': ('https://www.sijoittajat.lapwall.fi/fi/sijoittajat/hallinnointi/yhtiokokous', 1, 'monitor'),
    'nokian renkaat': ('https://yritys.nokianrenkaat.fi/sijoittajat/hallinnointi/yhtiokokous/', 1, 'monitor'),
    'puuilo': ('https://www.investors.puuilo.fi/fi/hallinnointi/yhtiokokous', 2, 'monitor'),
    'ssab': ('https://www.ssab.com/en/company/investors/corporate-governance/general-meetings', 1, 'monitor'),
    'fodelia': ('https://www.fodelia.fi/fodelia-sijoittajille/hallinto/', 1, 'monitor'),
    'nokian panimo': ('https://sijoittajat.nokianpanimo.fi/fi/osake_ja_osakkeenomistajat/osinko_ja_osinkopolitiikka', 1, 'parser'),
    'telia': ('https://www.teliacompany.com/en/annual-general-meeting', 4, 'monitor'),
    'digia': ('https://digia.com/sijoittajat/hallinnointi/yhtiokokoukset/yhtiokokous-2027', 1, 'monitor'),
    'etteplan': ('https://www.etteplan.com/investors/corporate-governance/annual-general-meeting/', 1, 'monitor'),
    'anora': ('https://anora.com/en/investors/governance/general-meeting-of-shareholders', 1, 'monitor'),
    'aspo': ('https://www.aspo.com/investors/shareholders/dividend', 1, 'parser'),
    'taaleri': ('https://taaleri.com/governance/general-meetings/', 2, 'parser'),
    'f-secure': ('https://investors.f-secure.com/en/corporate_governance/governing_model/annual_general_meeting', 2, 'parser'),
    'consti': ('https://investor.consti.fi/en/corporate-governance/general-meeting', 2, 'partial'),
    'kreate': ('https://kreategroup.fi/en/governance/general-meeting/', 2, 'monitor'),
    'investors house': ('https://www.investorshouse.fi/fi/sijoittajat/hallinnointi/yhtiokokous', 2, 'monitor'),
    'loihde': ('https://www.loihde.com/sijoittajille/hallinnointi/yhtikokous', 1, 'parser'),
    'viafin service': ('https://sijoittajat.viafinservice.fi/fi/sijoittajat/hallinnointi/yhtiokokous', 1, 'parser'),
    'tieto': ('https://www.tieto.com/en/investors/governance/shareholders-meetings/', 2, 'parser'),
}
# Date expressions and monetary values are captured only in explicit decisions.
FI_DATE = r'(\d{1,2})\.(\d{1,2})\.'
def parse_more(html,issuer,year=2027):
    text=html_text(html);y,fy=str(year),str(year-1)
    def single(pattern,us=False,slot=0):
        hit=unique(re.findall(pattern,text,re.I))
        if not hit:return {}
        v,a,b=hit
        return {slot:payment(b if us else a,a if us else b,v,year)}
    # Explicit decisions only; do not promote a board proposal or authorisation.
    if issuer=='tieto':
        if not re.search(r'Annual General Meeting was held on '+D+y,text,re.I) or not re.search(r'adopted the annual accounts for the financial year '+fy,text,re.I):return {}
        head=r'Annual General Meeting decided, in accordance with the proposal of the Board of Directors, to pay a dividend in the total amount of EUR\s+'+N+r' per share from the distributable funds of the company\. The dividend will be paid in two instalments as follows:'
        h=list(re.finditer(head,text,re.I))
        if len(h)!=1:return {}
        tail=text[h[0].end():h[0].end()+3500]
        pat=r'The (first|second) dividend instalment of EUR\s+'+N+r' per share in aggregate shall be paid to shareholders[^.]{0,800}\.\s*For shareholders whose shares are registered with Euroclear Finland Oy, the payment date is on '+D+y
        rows=re.findall(pat,tail,re.I)
        if len(rows)!=2 or {n.lower() for n,*_ in rows}!={'first','second'} or sum(amount(v) for n,v,d,m in rows)!=amount(h[0].group(1)):return {}
        out={0 if n.lower()=='first' else 1:payment(d,m,v,year) for n,v,d,m in rows}
        return out if out[0][0]<out[1][0] else {}
    if issuer in ('loihde','viafin service'):
        if issuer=='loihde':
            head=r'Yhtiökokous päätti maksaa 31\.12\.'+fy+r' päättyneeltä tilikaudelta osinkoa '+N+r' euroa osakkeelta\.'
        else:
            head=r'Yhtiökokous päätti hallituksen esityksen mukaisesti, että 31\.12\.'+fy+r' päättyvältä tilikaudelta maksetaan osinkoa '+N+r' euroa osakkeelta\.'
        h=list(re.finditer(head,text,re.I))
        if len(h)!=1:return {}
        hit=unique(re.findall(r'Osinko maksetaan (?:\w+\s+)?'+FI_DATE+y,text[h[0].end():h[0].end()+700],re.I))
        if not hit:return {}
        val=amount(h[0].group(1))
        if not 0<val<100:return {}
        day,month=hit
        return {0:[dt.date(year,int(month),int(day)).strftime('%m-%d'),float(val),True]}
    if issuer=='aspo':
        return single(r'Annual General Meeting approved the payment of a dividend totaling EUR\s+'+N+r' per share for the '+fy+r' financial year, to be paid in one instalment\.\s*The dividend record date (?:was|is) [A-Za-z]+\s+\d{1,2},?\s+'+y+r', and the payment date (?:was|is) '+MD+y,True)
    if issuer=='consti':
        h=list(re.finditer(r'General Meeting resolved that a dividend of EUR\s+'+N+r' per share for the financial year '+fy+r' shall be paid\. The dividend shall be paid in two instalments\.',text,re.I))
        if len(h)!=1:return {}
        hit=unique(re.findall(r'The first instalment, EUR\s+'+N+r' per share, will be paid to shareholders[^.]{0,600}\. It was resolved that this instalment of the dividend will be paid on '+D+y,text[h[0].end():h[0].end()+1300],re.I))
        if not hit or amount(hit[0])>amount(h[0].group(1)):return {}
        return {0:payment(hit[1],hit[2],hit[0],year)}
    if issuer in ('taaleri','f-secure'):
        if issuer=='taaleri':
            head=r'General Meeting decided according to the proposal of the Board of Directors that a dividend of EUR\s+'+N+r' per share be paid based on the balance sheet adopted for the financial year ended 31 December '+fy+r'\.'
            pattern=r'The (first|second) instalment of the dividend, amounting to EUR\s+'+N+r' per share, be paid to shareholders[^.]{0,600}\. The \1 instalment of the dividend be paid on '+D+y
        else:
            head=r'Annual General Meeting resolved that based on the balance sheet for the financial year that ended on 31 December '+fy+r', a dividend of EUR\s+'+N+r' per share be paid\. The dividend will be paid in two instalments as follows:'
            pattern=r'The (first|second) dividend instalment of EUR\s+'+N+r' per share will be paid to shareholders[^.]{0,600}\. The \1 dividend instalment will be paid on '+D+y
        h=list(re.finditer(head,text,re.I))
        if len(h)!=1:return {}
        rows=re.findall(pattern,text[h[0].end():h[0].end()+2200],re.I)
        if len(rows)!=2 or {n.lower() for n,*_ in rows}!={'first','second'} or sum(amount(v) for n,v,d,m in rows)!=amount(h[0].group(1)):return {}
        out={0 if n.lower()=='first' else 1:payment(d,m,v,year) for n,v,d,m in rows}
        return out if out[0][0]<out[1][0] else {}
    # Exact decision language, financial year and payment date.
    if issuer=='atria':
        return single(r'General Meeting resolved, in accordance with the proposal of the Board of Directors, that a dividend of EUR\s+'+N+r' per share be distributed for the financial period which ended on 31 December '+fy+r'\.[\s\S]{0,800}?the date of payment is '+D+y)
    if issuer=='gofore':
        return single(r'Annual General Meeting confirmed a dividend of EUR\s+'+N+r' per share to be paid for the financial period of 1 January\s*[–—-]\s*31 December '+fy+r'\.[\s\S]{0,550}?the dividend payment date '+D+y)
    if issuer=='ponsse':
        return single(r'Annual General Meeting decided that a dividend of EUR\s+'+N+r' per share will be paid for the financial year of 1 January\s*[–—-]\s*31 December '+fy+r'\.[\s\S]{0,550}?The dividend will be paid on '+D+y)
    if issuer=='hiab':
        return single(r'Annual General Meeting approved a distribution of a dividend of EUR\s+\d+(?:[.,]\d+)? per each class A share and a dividend of EUR\s+'+N+r' per each outstanding class B share to be paid for the financial period ended 31 December '+fy+r'\.[\s\S]{0,550}?The dividend payment day (?:will be|is) '+D+y)
    if issuer=='kalmar':
        if not re.search(r'Annual General Meeting of Kalmar Corporation was held on [^.]{0,40}'+y,text,re.I):return {}
        return single(r'AGM decided to distribute a dividend of EUR\s+\d+(?:[.,]\d+)? per each class A share and a dividend of EUR\s+'+N+r' per each outstanding class B share\.[\s\S]{0,200}?Dividend payment date,\s*'+D+y)
    if issuer=='scanfil':
        if not re.search(r'Annual General Meeting adopted the Financial Statements for '+fy,text,re.I):return {}
        return single(r'Annual General Meeting decided to distribute a dividend total of EUR\s+'+N+r' per outstanding share\.[\s\S]{0,180}?the date of payment of the dividend is '+D+y)
    if issuer=='enento':
        if not re.search(r'Annual General Meeting approved the Financial Statements[^.]{0,400}?financial year '+fy,text,re.I):return {}
        return single(r'Annual General Meeting approved the Board of Directors.s? proposal to distribute funds of EUR\s+'+N+r' per share as dividend\.[\s\S]{0,400}?The dividend will be paid on '+D+y)
    if issuer=='nokian panimo':
        hits=unique(re.findall(r'varsinaine[nm] yhtiökokous päätti hallituksen ehdotuksen mukaisesti, että tilikaudelta 1\.1\.'+fy+r'\s*[–—-]\s*31\.12\.'+fy+r'[^.]{0,150}?jaetaan osinkoa '+N+r'\s*(?:€|euroa) per osake[\s\S]{0,500}?Osinko maksetaan '+FI_DATE+y,text,re.I))
        if not hits:return {}
        value,day,month=hits
        val=amount(value)
        if not 0<val<100:return {}
        return {0:[dt.date(year,int(month),int(day)).strftime('%m-%d'),float(val),True]}
    if issuer=='lumo':
        hits=unique(re.findall(r'Yhtiökokous päätti hallituksen ehdotuksen mukaan, että tilikaudelta '+fy+r' maksetaan osinkoa '+N+r' euroa osakkeelta\.[\s\S]{0,500}?Osinko maksetaan '+FI_DATE+y,text,re.I))
        if not hits:return {}
        value,day,month=hits
        date=dt.date(year,int(month),int(day))
        val=amount(value)
        if not 0<val<100:return {}
        return {0:[date.strftime('%m-%d'),float(val),True]}
    if issuer=='outokumpu':
        head=r'Annual General Meeting decided that a dividend of, in total, EUR\s+'+N+r' per share be paid based on the balance sheet adopted for the financial year ended on December 31, '+fy+r'\.'
        h=list(re.finditer(head,text,re.I))
        if len(h)!=1:return {}
        rows=re.findall(r'The (first|second) instalment of EUR\s+'+N+r' per share will be paid to shareholders[^.]{0,600}\.\s*The (?:first|second) dividend instalment will be paid on '+MD+y,text[h[0].end():h[0].end()+2200],re.I)
        if len(rows)!=2 or {n.lower() for n,*_ in rows}!={'first','second'} or sum(amount(v) for n,v,m,d in rows)!=amount(h[0].group(1)):return {}
        out={0 if n.lower()=='first' else 1:payment(d,m,v,year) for n,v,m,d in rows}
        return out if out[0][0]<out[1][0] else {}
    if issuer=='orthex':
        h=list(re.finditer(r'Annual General Meeting held on '+D+y+r' decided that for the financial year ended on 31 December '+fy+r' shareholders be paid a dividend of EUR\s+'+N+r' per share[^.]{0,150}?in two instalments',text,re.I))
        # The total may contain a decimal number in the intervening text.
        if not h:
            h=list(re.finditer(r'Annual General Meeting held on '+D+y+r' decided that for the financial year ended on 31 December '+fy+r' shareholders be paid a dividend of EUR\s+'+N+r' per share.{0,150}?in two instalments',text,re.I))
        if len(h)!=1:return {}
        tail=text[h[0].end():h[0].end()+2200]
        rows=re.findall(fy+r'\s+Dividend\s+'+N+r'\s+'+D+y+r'\s+'+D+y+r'\s+'+D+y,tail,re.I)
        if len(rows)!=2 or sum(amount(r[0]) for r in rows)!=amount(h[0].group(3)):return {}
        items=sorted(payment(r[5],r[6],r[0],year) for r in rows)
        return dict(enumerate(items)) if items[0][0]!=items[1][0] else {}
    return {}

def more_links(html,base,year=2027):
    # Finnish and English issuer pages; no cross-domain links or documents.
    p=LabelledLinks();p.feed(html);annual=set();decision=set()
    for href,label in p.links:
        u=urlparse(urljoin(base,href))
        if u.scheme!='https' or u.hostname!=urlparse(base).hostname or u.username or u.password or u.port not in (None,443):continue
        if re.search(r'\.(pdf|docx?|xlsx?|zip|pptx?)$',u.path,re.I):continue
        words=re.sub(r'[-_/]+',' ',u.path+' '+label).lower()
        if re.search(r'\b(notice|invitation|proposals?|registration|webcast|kutsu|ehdotukset|ilmoittautuminen)\b',words):continue
        on_target=bool(re.search(r'\b'+str(year)+r'\b',re.sub(r'[-_/]+',' ',urlparse(base).path)))
        direct_decision=bool(re.search(r'^(?:yhtiökokouksen päätökset|resolutions of the annual general meeting)$',label.strip(),re.I))
        if not re.search(r'\b'+str(year)+r'\b',words) and not (on_target and direct_decision):continue
        if not re.search(r'annual general meeting|\bagm\b|yhtiökokou|yhtiokokou',words):continue
        url=u._replace(fragment='').geturl()
        if url.rstrip('/')==base.rstrip('/'):continue
        if re.search(r'resolutions?|decisions?|päätökse|paatokse',words):decision.add(url)
        elif not re.search(r'minutes|pöytäkirja|poytakirja',words):annual.add(url)
    return sorted(annual),sorted(decision)

def more_fetch(issuer):
    source,_,mode=MORE_SOURCES[issuer]
    try:
        html=download(source);updates=parse_more(html,issuer)
        if updates:return updates,source,'unchanged',''
        annual,decisions=more_links(html,source)
        if not decisions and len(annual)==1:
            source=annual[0];html=download(source);updates=parse_more(html,issuer)
            if updates:return updates,source,'unchanged',''
            _,decisions=more_links(html,source)
        if len(decisions)==1:
            source=decisions[0]
            if mode=='monitor':return {},source,'review','Vuoden 2027 päätöslinkki löytyi; käsitarkistus.'
            updates=parse_more(download(source),issuer)
            if updates:return updates,source,'unchanged',''
            return {},source,'review','Päätöslinkki löytyi, mutta maksutietoja ei tunnistettu varmasti.'
        if len(decisions)>1:return {},source,'review','Useita päätöslinkkejä; käsitarkistus.'
        return {},source,'unchanged','Ei tunnistettua vahvistettua maksua tai päätöslinkkiä; aiempi tieto säilytetty.'
    except Exception as e:
        return {},source,'error',(type(e).__name__+(' HTTP '+str(e.code) if isinstance(e,urllib.error.HTTPError) else ''))+': lähdehaku epäonnistui; aiempi tieto säilytetty.'

def more_apply(data,issuer,updates,source,today):
    row,=[r for r in data['catalog'] if r['names'][0]==issuer]
    old=sorted(row['items']);new=list(old)
    if row['currency']!='EUR' or len(old)!=MORE_SOURCES[issuer][1]:
        return 'review','Valuutta tai maksurytmi poikkeaa; käsitarkistus.'
    for i,item in updates.items():
        if not 0<=i<len(old) or (len(old[i])==3 and old[i][2] is True and old[i]!=item):
            return 'review','Ristiriita aiemman maksun kanssa; käsitarkistus.'
        new[i]=item
    if new!=sorted(new) or len({p[0] for p in new})!=len(new):return 'review','Maksupäivien ristiriita.'
    if new==old:return 'unchanged','Tunnistetut maksut ovat jo tietokannassa.'
    row.update(items=new,source=source,note='Tunnistetut vahvistetut erät tarkistettu '+today+'. Muut erät ennusteita.')
    data['published']=today
    return 'updated','Vahvistettuja eräpäivityksiä: '+str(sum(a!=b for a,b in zip(old,new)))

def check_more(data,today):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures={n:pool.submit(more_fetch,n) for n in MORE_SOURCES}
        results=[]
        for n,f in futures.items():
            updates,source,status,message=f.result()
            if updates:
                try:status,message=more_apply(data,n,updates,source,today)
                except Exception as e:status,message='error',type(e).__name__+': aiempi tieto säilytetty.'
            results.append({'issuer':n,'result':status,'message':message,'source':source,'mode':MORE_SOURCES[n][2]})
        return results

def more_self_test():
    # Synthetic decision-shaped inputs; no assertion of real 2027 dividends.
    samples={
      'atria':('General Meeting resolved, in accordance with the proposal of the Board of Directors, that a dividend of EUR 0.60 per share be distributed for the financial period which ended on 31 December 2026. The record date is 27 April 2027, and the date of payment is 5 May 2027.',{0:['05-05',.6,True]}),
      'gofore':('Annual General Meeting confirmed a dividend of EUR 0.50 per share to be paid for the financial period of 1 January–31 December 2026. The dividend payment date 28 April 2027.',{0:['04-28',.5,True]}),
      'ponsse':('Annual General Meeting decided that a dividend of EUR 0.40 per share will be paid for the financial year of 1 January – 31 December 2026. The dividend will be paid on 17 April 2027.',{0:['04-17',.4,True]}),
      'hiab':('Annual General Meeting approved a distribution of a dividend of EUR 1.09 per each class A share and a dividend of EUR 1.10 per each outstanding class B share to be paid for the financial period ended 31 December 2026. The dividend payment day will be 2 April 2027.',{0:['04-02',1.1,True]}),
      'kalmar':('Annual General Meeting of Kalmar Corporation was held on Tuesday 31 March 2027. The AGM decided to distribute a dividend of EUR 0.99 per each class A share and a dividend of EUR 1.00 per each outstanding class B share. Dividend payment date, 13 April 2027',{0:['04-13',1.,True]}),
      'scanfil':('Annual General Meeting adopted the Financial Statements for 2026. The Annual General Meeting decided to distribute a dividend total of EUR 0.30 per outstanding share. The record date is 28 April 2027, and the date of payment of the dividend is 6 May 2027.',{0:['05-06',.3,True]}),
      'enento':('Annual General Meeting approved the Financial Statements for the financial year 2026. The Annual General Meeting approved the Board of Directors’ proposal to distribute funds of EUR 0.40 per share as dividend. The dividend will be paid on 15 April 2027.',{0:['04-15',.4,True]}),
      'lumo':('Yhtiökokous päätti hallituksen ehdotuksen mukaan, että tilikaudelta 2026 maksetaan osinkoa 0,10 euroa osakkeelta. Osinko maksetaan 8.4.2027.',{0:['04-08',.1,True]}),
      'outokumpu':('Annual General Meeting decided that a dividend of, in total, EUR 0.20 per share be paid based on the balance sheet adopted for the financial year ended on December 31, 2026. The first instalment of EUR 0.10 per share will be paid to shareholders on the record date. The first dividend instalment will be paid on April 8, 2027. The second instalment of EUR 0.10 per share will be paid to shareholders on the record date. The second dividend instalment will be paid on October 22, 2027.',{0:['04-08',.1,True],1:['10-22',.1,True]}),
      'orthex':('Annual General Meeting held on 14 April 2027 decided that for the financial year ended on 31 December 2026 shareholders be paid a dividend of EUR 0.20 per share in two instalments. 2026 Dividend 0.10 30 September 2027 1 October 2027 8 October 2027 2026 Dividend 0.10 15 April 2027 16 April 2027 23 April 2027',{0:['04-23',.1,True],1:['10-08',.1,True]})
    }
    for name,(fixture,expected) in samples.items():
        assert parse_more(fixture,name)==expected,name
        assert not parse_more(fixture.replace('2027','2025'),name),name
    assert not parse_more(samples['outokumpu'][0].replace('0.20','0.30'),'outokumpu')
    assert not parse_more(samples['lumo'][0].replace('päätti','ehdotti'),'lumo')
    panimo='Yhtiön varsinainen yhtiökokous päätti hallituksen ehdotuksen mukaisesti, että tilikaudelta 1.1.2026 – 31.12.2026 vahvistetun taseen perusteella jaetaan osinkoa 0,04 € per osake osakkeenomistajille. Osinko maksetaan 3.9.2027.'
    assert parse_more(panimo,'nokian panimo')=={0:['09-03',.04,True]}
    assert not parse_more(panimo.replace('päätti','ehdotti'),'nokian panimo')
    d={'catalog':[{'names':['enento'],'currency':'EUR','items':[['04-15',.5],['11-09',.5]]}]}
    assert more_apply(d,'enento',{0:['04-16',.4,True]},MORE_SOURCES['enento'][0],'2027-03-26')[0]=='updated'
    assert d['catalog'][0]['items'][1]==['11-09',.5]
    assert more_apply(d,'enento',{0:['04-17',.4,True]},MORE_SOURCES['enento'][0],'2027-03-27')[0]=='review'
    tieto="The Annual General Meeting was held on 16 March 2027 at the company's premises. The Annual General Meeting adopted the annual accounts for the financial year 2026. The Annual General Meeting decided, in accordance with the proposal of the Board of Directors, to pay a dividend in the total amount of EUR 0.88 per share from the distributable funds of the company. The dividend will be paid in two instalments as follows: The first dividend instalment of EUR 0.44 per share in aggregate shall be paid to shareholders on the record date. For shareholders whose shares are registered with Euroclear Finland Oy, the payment date is on 2 April 2027. Outside of Finland, the first instalment may occur at a later date. The second dividend instalment of EUR 0.44 per share in aggregate shall be paid to shareholders on the record date. For shareholders whose shares are registered with Euroclear Finland Oy, the payment date is on 2 October 2027."
    assert parse_more(tieto,'tieto')=={0:['04-02',.44,True],1:['10-02',.44,True]}
    assert not parse_more(tieto.replace('0.88','0.90'),'tieto')
    assert not parse_more(tieto.replace('decided','proposed'),'tieto')
    lo='Yhtiökokous päätti maksaa 31.12.2026 päättyneeltä tilikaudelta osinkoa 1,00 euroa osakkeelta. Osinko maksetaan osakkeenomistajille, jotka on merkitty osakasluetteloon täsmäytyspäivänä 30.4.2027. Osinko maksetaan 8.5.2027.'
    vi='Yhtiökokous päätti hallituksen esityksen mukaisesti, että 31.12.2026 päättyvältä tilikaudelta maksetaan osinkoa 0,75 euroa osakkeelta. Osinko maksetaan osakkeenomistajalle, joka on merkitty osakasluetteloon. Osinko maksetaan 11.5.2027.'
    assert parse_more(lo,'loihde')=={0:['05-08',1.,True]}
    assert parse_more(vi,'viafin service')=={0:['05-11',.75,True]}
    assert not parse_more(lo.replace('päätti','ehdotti'),'loihde')
    aspo='The Annual General Meeting approved the payment of a dividend totaling EUR 0.25 per share for the 2026 financial year, to be paid in one instalment. The dividend record date was April 21, 2027, and the payment date was April 28, 2027.'
    assert parse_more(aspo,'aspo')=={0:['04-28',.25,True]}
    assert not parse_more(aspo.replace('approved','proposed'),'aspo')
    consti='The General Meeting resolved that a dividend of EUR 0.72 per share for the financial year 2026 shall be paid. The dividend shall be paid in two instalments. The first instalment, EUR 0.36 per share, will be paid to shareholders on the record date. It was resolved that this instalment of the dividend will be paid on 20 April 2027.'
    assert parse_more(consti,'consti')=={0:['04-20',.36,True]}
    ta='The General Meeting decided according to the proposal of the Board of Directors that a dividend of EUR 0.30 per share be paid based on the balance sheet adopted for the financial year ended 31 December 2026.'
    fs='The Annual General Meeting resolved that based on the balance sheet for the financial year that ended on 31 December 2026, a dividend of EUR 0.04 per share be paid. The dividend will be paid in two instalments as follows:'
    for n,d,fd in [('first','17 April','8 April'),('second','16 October','7 October')]:
        ta+=' The '+n+' instalment of the dividend, amounting to EUR 0.15 per share, be paid to shareholders on the record date. The '+n+' instalment of the dividend be paid on '+d+' 2027.'
        fs+=' The '+n+' dividend instalment of EUR 0.02 per share will be paid to shareholders on the record date. The '+n+' dividend instalment will be paid on '+fd+' 2027.'
    assert parse_more(ta,'taaleri')=={0:['04-17',.15,True],1:['10-16',.15,True]}
    assert parse_more(fs,'f-secure')=={0:['04-08',.02,True],1:['10-07',.02,True]}
    assert not parse_more(fs.replace('0.04','0.06'),'f-secure')
    print('1.5.6: additional decision parsing and preservation tests passed.')



# Board proposals are kept separately from resolutions and historical estimates.
# These four pilot issuers have explicit wording in their previous releases.
PROPOSAL_SOURCES = {
    'fortum': 'https://www.fortum.com/investors/calendar-and-events/results-news-conferences',
    'kesko': 'https://www.kesko.fi/en/investor/reports-and-presentations/',
    'orion': 'https://www.orionpharma.com/investors/reports-and-presentations/financial-reports/',
    'huhtamäki': 'https://www.huhtamaki.com/en/investors/reports-and-releases/releases/',
    'kone': 'https://www.kone.com/global/en/investors/investor-events/general-meetings.html',
    'taaleri': 'https://taaleri.com/share/dividend-and-dividend-policy/',
    'aspo': 'https://www.aspo.com/stock-releases/all',
    'kreate': 'https://kreategroup.fi/en/stock-releases/',
    'olvi': 'https://www.olvigroup.fi/en/releases-and-publications/financial-releases/',
}

def proposal_links(html,base,year=2027):
    p=LabelledLinks();p.feed(html);found=set()
    for href,label in p.links:
        u=urlparse(urljoin(base,href))
        if u.scheme!='https' or u.hostname!=urlparse(base).hostname or u.username or u.password or u.port not in (None,443):continue
        if re.search(r'\.(pdf|docx?|xlsx?|zip|pptx?)$',u.path,re.I):continue
        # Exclude publication-year folders: FY 2025 was released in 2026.
        words=re.sub(r'[-_/]+',' ',u.path.rstrip('/').rsplit('/',1)[-1]+' '+label).lower()
        if re.search(r'\b(publishes|webcast|presentation|transcript|calendar|resolutions?|decisions?|remuneration|nomination)\b',words):continue
        if not re.search(r'\b'+str(year-1)+r'\b',words) or not re.search(r'financial statements? (?:release|bulletin)|results january|full year results',words):continue
        found.add(u._replace(fragment='').geturl())
    return sorted(found)

def parse_extended_proposal(text,issuer,year):
    y,fy=str(year),str(year-1)
    if issuer=='kone':
        # Repeated identical notice text is acceptable; contradictory values are not.
        h=unique(re.findall(r'The Board of Directors proposes that a dividend of EUR\s+\d+(?:[.,]\d+)? be paid for each class A share and a dividend of EUR\s+'+N+r' be paid for each class B share for the financial year '+fy+r'\.',text,re.I))
        if h is None:return None
        total=amount(h)
        # Payment date must directly follow the same proposal, not the record date.
        hits=unique(re.findall(r'for each class B share for the financial year '+fy+r'\.\s*The date of record for dividend distribution is [^.]{0,100}?, and the dividend is paid on '+D+y,text,re.I))
        items=[[y+'-'+payment(hits[0],hits[1],str(total),year)[0],float(total)]] if hits and total>0 else []
    elif issuer=='taaleri':
        h=unique(re.findall(r'The Board proposes to the Annual General Meeting that a dividend of EUR\s+'+N+r' per share be paid for '+fy+r'\b',text,re.I))
        if h is None:return None
        total=amount(h)
        rows=set(re.findall(r'The Board proposes that the (first|second) instalment of EUR\s+'+N+r' per share be paid to shareholders[^.]{0,600}\. The Board proposes that the \1 instalment of the dividend be paid on '+D+y,text,re.I))
        items=[]
        if len(rows)==2 and {n.lower() for n,*_ in rows}=={'first','second'} and sum(amount(v) for n,v,d,m in rows)==total:
            out={n.lower():[y+'-'+payment(d,m,v,year)[0],float(amount(v))] for n,v,d,m in rows}
            if out['first'][0]<out['second'][0]:items=[out['first'],out['second']]
    elif issuer=='aspo':
        h=unique(re.findall(r'The Board of Directors proposes to the Annual General Meeting of Aspo Plc to be held on [A-Za-z]+\s+\d{1,2},?\s+'+y+r', that EUR\s+'+N+r' per share be distributed in dividends for the '+fy+r' financial year',text,re.I))
        if h is None:return None
        total=amount(h)
        hits=unique(re.findall(r'The Board proposes that the payment date for the dividend will be '+MD+y,text,re.I))
        items=[[y+'-'+payment(hits[1],hits[0],str(total),year)[0],float(total)]] if hits and total>0 else []
    elif issuer=='kreate':
        h=unique(re.findall(r'The Board of Directors proposes to the Annual General Meeting to be held on \d{1,2}\s+[A-Za-z]+\s+'+y+r' that a dividend of EUR\s+'+N+r' per share be paid for the financial year '+fy+r'\b',text,re.I))
        if h is None:return None
        total=amount(h);items=[] # exact second payment day not yet decided
    else:return None
    if not 0<=total<100:return None
    return {'financialYear':year-1,'total':float(total),'currency':'EUR','items':items}

def parse_proposal(html,issuer,year=2027):
    text=html_text(html);y,fy=str(year),str(year-1)
    if issuer in ('kone','taaleri','aspo','kreate'):
        return parse_extended_proposal(text,issuer,year)
    if issuer=='fortum':
        head=r'The Board of Directors proposes that a dividend of EUR\s+'+N+r' per share be paid for the financial year '+fy
        pattern=r'The Board of Directors proposes that the dividend be paid on '+DATE
        count=1
    elif issuer=='kesko':
        head=r'The Board of Directors of Kesko Corporation proposes to the Annual General Meeting to be held on \d{1,2}\s+[A-Za-z]+\s+'+y+r' that a dividend of €\s*'+N+r' per share be paid for the year '+fy
        pattern=r'The (first|second|third|fourth) instalment of €\s*'+N+r' per share[^.]{0,800}\.\s*The Board proposes that the dividend instalment pay date be '+DATE
        count=4
    elif issuer=='orion':
        head=r'The Board of Directors proposes to the Annual General Meeting of Orion Corporation to be held on \d{1,2}\s+[A-Za-z]+\s+'+y+r' that a dividend of EUR\s+'+N+r' per share be paid on the basis of the Balance Sheet confirmed for the financial year that ended on 31 December '+fy
        pattern=r'The (first|second) instalment of EUR\s*'+N+r' per share[^.]{0,800}\.\s*The Board of Directors proposes that the \1 instalment would be paid on '+DATE
        count=2
    elif issuer=='huhtamäki':
        head=r'The Board of Directors proposes to the AGM that an aggregate dividend of EUR\s+'+N+r' per share be paid based on the balance sheet adopted for the financial period ended on December 31, '+fy
        pattern=r'The (first|second) dividend instalment,\s*EUR\s*'+N+r' per share, is proposed to be paid[^.]{0,800}\.\s*The Board of Directors proposes that the payment date for the \1 dividend instalment would be '+MD+r'(20\d{2})'
        count=2
    else:return None
    h=list(re.finditer(head,text,re.I))
    if len(h)!=1:return None
    total=amount(h[0].group(1))
    if not 0<=total<100:return None
    tail=text[h[0].end():h[0].end()+3500]
    rows=re.findall(pattern,tail,re.I)
    items=[]
    if issuer=='fortum':
        if len(rows)==1 and total>0:
            day,month,yr=rows[0]
            items=[[str(yr)+'-'+payment(day,month,str(total),int(yr))[0],float(total)]]
    elif len(rows)==count and len({r[0].lower() for r in rows})==count and sum(amount(r[1]) for r in rows)==total:
        for ordinal,v,a,b,yr in rows:
            day,month=(b,a) if issuer=='huhtamäki' else (a,b)
            items.append([str(yr)+'-'+payment(day,month,v,int(yr))[0],float(amount(v))])
    # Partial proposals are informative but cannot replace calendar estimates.
    items.sort()
    if (len(items)!=count or len({p[0] for p in items})!=len(items)
        or any(int(p[0][:4]) not in (year,year+1) for p in items)):
        items=[]
    if issuer=='kesko' and items and not (all(p[0].startswith(y+'-') for p in items[:3]) and items[3][0].startswith(str(year+1)+'-01-')):
        items=[]
    elif issuer!='kesko' and any(not p[0].startswith(y+'-') for p in items):
        items=[]
    return {'financialYear':year-1,'total':float(total),'currency':'EUR','items':items}

def proposal_fetch(issuer,today):
    if issuer=='olvi':return olvi_fetch_proposal(today)
    base=PROPOSAL_SOURCES[issuer];source=base
    try:
        # Do not treat reporting schedules published during 2026 as FY 2026 proposals.
        if dt.date.fromisoformat(today).year<2027:
            return None,base,'unchanged','Tilikausi 2026 ei ole vielä päättynyt.'
        html=download(base)
        links=proposal_links(html,base)
        if issuer=='kone':
            # Link to a specific year's AGM page, not an earlier year's notice.
            links=decision_links(html,base,annual=True)
        if len(links)>1:
            return None,base,'review','Useita tilinpäätöstiedotteita; käsitarkistus.'
        if links:
            source=links[0];html=download(source)
        proposal=parse_proposal(html,issuer)
        if proposal is None:
            return None,source,'unchanged','Ei tunnistettua tilikauden 2026 osinkoehdotusta.'
        proposal.update(source=source,checked=today)
        return proposal,source,'updated','Hallituksen ehdotus tunnistettu; ei vahvistettu päätös.'
    except Exception as e:
        return None,source,'error',type(e).__name__+': ehdotushaku epäonnistui; aiempi tieto säilytetty.'

def proposal_apply(row,proposal):
    old=row.get('proposal')
    if row['currency']!=proposal['currency']:return False
    if old and old['checked']>proposal['checked']:return False
    # Keep original recognition date when unchanged.
    if old and all(old.get(k)==proposal[k] for k in ('financialYear','total','currency','items','source')):return False
    row['proposal']=proposal
    return True

def check_proposals(data,today):
    from concurrent.futures import ThreadPoolExecutor
    changed=False;results=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures={n:pool.submit(proposal_fetch,n,today) for n in PROPOSAL_SOURCES}
        for n,f in futures.items():
            proposal,source,status,message=f.result()
            if proposal:
                row,=[r for r in data['catalog'] if r['names'][0]==n]
                if proposal_apply(row,proposal):changed=True
                else:status='unchanged';message='Ehdotus on jo tallennettu tai ristiriitainen.'
            results.append({'issuer':n,'result':status,'message':message,'source':source})
    if changed:data['published']=today
    return changed,results

def proposal_self_test():
    f='The Board of Directors proposes that a dividend of EUR 0.80 per share be paid for the financial year 2026, which corresponds to a payout ratio. The Board of Directors proposes that the dividend be paid on 14 April 2027.'
    assert parse_proposal(f,'fortum')['items']==[['2027-04-14',.8]]
    assert parse_proposal(f.split(' The Board')[0],'fortum')['items']==[]
    assert parse_proposal(f.replace('2026','2025'),'fortum') is None
    assert parse_proposal(f.replace('proposes','decided'),'fortum') is None
    k='The Board of Directors of Kesko Corporation proposes to the Annual General Meeting to be held on 26 March 2027 that a dividend of €0.92 per share be paid for the year 2026.'
    for n,d in zip(('first','second','third','fourth'),('8 April 2027','23 July 2027','22 October 2027','21 January 2028')):
        k+=' The '+n+' instalment of €0.23 per share is to be paid to shareholders registered on the record date. The Board proposes that the dividend instalment pay date be '+d+'.'
    assert parse_proposal(k,'kesko')['items']==[['2027-04-08',.23],['2027-07-23',.23],['2027-10-22',.23],['2028-01-21',.23]]
    assert parse_proposal(k.replace('0.92','0.93'),'kesko')['items']==[]
    o='The Board of Directors proposes to the Annual General Meeting of Orion Corporation to be held on 24 March 2027 that a dividend of EUR 2.00 per share be paid on the basis of the Balance Sheet confirmed for the financial year that ended on 31 December 2026.'
    h='The Board of Directors proposes to the AGM that an aggregate dividend of EUR 2.00 per share be paid based on the balance sheet adopted for the financial period ended on December 31, 2026.'
    for n,d,us in [('first','2 April 2027','April 2, 2027'),('second','27 October 2027','October 27, 2027')]:
        o+=' The '+n+' instalment of EUR 1.00 per share would be paid to a shareholder on the record date. The Board of Directors proposes that the '+n+' instalment would be paid on '+d+'.'
        h+=' The '+n+' dividend instalment, EUR 1.00 per share, is proposed to be paid to shareholders on the record date. The Board of Directors proposes that the payment date for the '+n+' dividend instalment would be '+us+'.'
    for issuer,fixture in [('orion',o),('huhtamäki',h)]:
        assert parse_proposal(fixture,issuer)['items']==[['2027-04-02',1.],['2027-10-27',1.]]
        assert parse_proposal(fixture.replace('2.00','3.00'),issuer)['items']==[]
    base=PROPOSAL_SOURCES['fortum']
    html='<a href="/media/2027/02/financial-statements-bulletin-2026">Financial Statements Bulletin 2026</a><a href="/media/2026/financial-statements-bulletin-2025">Financial Statements Bulletin 2025</a><a href="https://evil.example/financial-statements-bulletin-2026">Financial Statements Bulletin 2026</a>'
    assert proposal_links(html,base)==['https://www.fortum.com/media/2027/02/financial-statements-bulletin-2026']
    row={'currency':'EUR','items':[['04-14',.74,True]]}
    p=parse_proposal(f,'fortum');p.update(source=base,checked='2027-02-02')
    assert proposal_apply(row,p) and row['items']==[['04-14',.74,True]]
    assert not proposal_apply(row,{**p,'checked':'2027-02-03'})
    k2='The Board of Directors proposes that a dividend of EUR 1.7975 be paid for each class A share and a dividend of EUR 1.80 be paid for each class B share for the financial year 2026. The date of record for dividend distribution is 9 March 2027, and the dividend is paid on 16 March 2027.'
    assert parse_proposal(k2+' '+k2,'kone')['items']==[['2027-03-16',1.8]]
    assert parse_proposal(k2.replace('2026','2025'),'kone') is None
    ta='The Board proposes to the Annual General Meeting that a dividend of EUR 0.30 per share be paid for 2026.'
    for n,d in [('first','17 April'),('second','16 October')]:
        ta+=' The Board proposes that the '+n+' instalment of EUR 0.15 per share be paid to shareholders on the record date. The Board proposes that the '+n+' instalment of the dividend be paid on '+d+' 2027.'
    assert parse_proposal(ta,'taaleri')['items']==[['2027-04-17',.15],['2027-10-16',.15]]
    assert parse_proposal(ta.replace('0.30','0.40'),'taaleri')['items']==[]
    asp='The Board of Directors proposes to the Annual General Meeting of Aspo Plc to be held on April 17, 2027, that EUR 0.25 per share be distributed in dividends for the 2026 financial year. The Board proposes that the payment date for the dividend will be April 28, 2027.'
    assert parse_proposal(asp,'aspo')['items']==[['2027-04-28',.25]]
    kr='The Board of Directors proposes to the Annual General Meeting to be held on 26 March 2027 that a dividend of EUR 0.60 per share be paid for the financial year 2026.'
    assert parse_proposal(kr,'kreate')['total']==.6 and parse_proposal(kr,'kreate')['items']==[]
    print('1.5.6: proposal parsing, year separation and decision protection tests passed.')



# Olvi publishes the signed AGM record and proposals as issuer-hosted PDFs.
OLVI_AGM = 'https://www.olvigroup.fi/en/investors/corporate-governance/annual-general-meeting-shareholders/the-annual-general-meeting-of-shareholders-2027/'
OLVI_REPORTS = 'https://www.olvigroup.fi/en/releases-and-publications/financial-releases/'

def olvi_pdf_links(html,base,kind,year=2027):
    p=LabelledLinks();p.feed(html);found=set()
    for href,label in p.links:
        u=urlparse(urljoin(base,href))
        if u.scheme!='https' or u.hostname!='www.olvigroup.fi' or u.username or u.password or u.port not in (None,443) or u.query:continue
        if not u.path.startswith('/app/uploads/') or not u.path.lower().endswith('.pdf'):continue
        words=re.sub(r'[-_/]+',' ',label).lower()
        # Require explicit English label and document-specific year.
        if kind=='minutes':
            ok=bool(re.search(r'\bminutes\b',words) and re.search(r'\b'+str(year)+r'\b',words) and re.search(r'agm|annual general meeting',words))
        elif kind=='notice':
            ok=bool(re.search(r'\bnotice\b',words) and re.search(r'\b'+str(year)+r'\b',words) and re.search(r'agm|annual general meeting',words))
        else:
            ok=bool(re.search(r'financial statements?(?: bulletin)?\s+'+str(year-1)+r'\b',words) and 'olvi' in words)
        if ok:found.add(u._replace(fragment='').geturl())
    return sorted(found)

def olvi_pdf_text(url):
    import subprocess
    raw=download(url,pdf=True)
    if not raw.startswith(b'%PDF-'):raise ValueError('Lähde ei ole PDF')
    # No shell, no OCR or external service; limit document pages and runtime.
    out=subprocess.run(['pdftotext','-f','1','-l','25','-enc','UTF-8','-','-'],
                       input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15,check=True)
    if len(out.stdout)>2_000_000:raise ValueError('PDF-teksti liian suuri')
    return re.sub(r'\s+',' ',out.stdout.decode('utf-8')).strip()

def olvi_decision(text,year=2027):
    text=re.sub(r'\s+',' ',text)
    fy,y=str(year-1),str(year)
    # The year of the meeting and the adopted accounts must both match.
    if not re.search(r'Olvi\s+plc.s Annual General Meeting.{0,180}?'+D+y,text,re.I):return {}
    if not re.search(r'financial statements and consolidated financial statements for '+fy+r'\s+were adopted',text,re.I):return {}
    # Only the resolution on profit distribution; never a proposal in an appendix.
    h=list(re.finditer(r'8\s*§\s*Use of the profit shown on the balance sheet and resolution on the payment of dividend',text,re.I))
    if len(h)!=1:return {}
    section=re.split(r'9\s*§',text[h[0].end():h[0].end()+3500],maxsplit=1)[0]
    total=unique(re.findall(r'it was decided to distribute a dividend of EUR\s+'+N+r' to both Series A and Series K shares',section,re.I))
    if total is None:return {}
    rows=re.findall(r'(first|second|other) instalment of '+N+r' euros(?: per)? share will be paid on '+D+y,section,re.I)
    if len(rows)!=2 or {0 if n.lower()=='first' else 1 for n,*_ in rows}!={0,1} or sum(amount(v) for n,v,d,m in rows)!=amount(total):return {}
    out={0 if n.lower()=='first' else 1:payment(d,m,v,year) for n,v,d,m in rows}
    return out if out[0][0]<out[1][0] else {}

def olvi_proposal(text,year=2027):
    text=re.sub(r'\s+',' ',text)
    fy,y=str(year-1),str(year)
    # The proposal can appear in the AGM notice or financial statements bulletin.
    head=r'(?:The Board of Directors proposes that a dividend of EUR|A dividend of EUR)\s+'+N+r'(?:\s*\([\d.,]+\))?\s+shall be paid for '+fy+r' on each Series K and Series A share'
    h=list(re.finditer(head,text,re.I))
    if len(h)!=1:return None
    # In a financial bulletin the preceding board-proposal heading is essential.
    if not re.search(r'Board of Directors.{0,300}proposes',text[max(0,h[0].start()-700):h[0].end()],re.I):return None
    total=amount(h[0].group(1))
    if not 0<=total<100:return None
    tail=text[h[0].end():h[0].end()+2000]
    rows=re.findall(r'The (first|second) instalment\s*\(EUR\s+'+N+r' per share\)\s+shall be paid on '+D+y,tail,re.I)
    items=[]
    if len(rows)==2 and {n.lower() for n,*_ in rows}=={'first','second'} and sum(amount(v) for n,v,d,m in rows)==total:
        out={n.lower():[y+'-'+payment(d,m,v,year)[0],float(amount(v))] for n,v,d,m in rows}
        if out['first'][0]<out['second'][0]:items=[out['first'],out['second']]
    return {'financialYear':year-1,'total':float(total),'currency':'EUR','items':items}

def olvi_fetch_decision():
    source=OLVI_AGM
    try:
        links=olvi_pdf_links(download(source),source,'minutes')
        if not links:return {},source,'unchanged','Vuoden 2027 pöytäkirjaa ei vielä tunnistettu.'
        if len(links)!=1:return {},source,'review','Useita Olvin pöytäkirjoja; käsitarkistus.'
        source=links[0];updates=olvi_decision(olvi_pdf_text(source))
        return (updates,source,'unchanged','') if updates else ({},source,'review','Pöytäkirja löytyi; maksueriä ei tunnistettu varmasti.')
    except Exception as e:
        return {},source,'error',type(e).__name__+(' HTTP '+str(e.code) if isinstance(e,urllib.error.HTTPError) else '')+': Olvin lähdehaku epäonnistui; aiempi tieto säilytetty.'

def olvi_fetch_proposal(today):
    source=OLVI_REPORTS
    try:
        if dt.date.fromisoformat(today).year<2027:return None,source,'unchanged','Tilikausi 2026 ei ole vielä päättynyt.'
        for base,kind in ((OLVI_REPORTS,'report'),(OLVI_AGM,'notice')):
            source=base;links=olvi_pdf_links(download(base),base,kind)
            if len(links)>1:return None,source,'review','Useita ehdotusasiakirjoja; käsitarkistus.'
            if links:
                source=links[0];p=olvi_proposal(olvi_pdf_text(source))
                if p is not None:
                    p.update(source=source,checked=today)
                    return p,source,'updated','Olvin hallituksen ehdotus tunnistettu; ei päätös.'
        return None,source,'unchanged','Ei tunnistettua Olvin osinkoehdotusta.'
    except Exception as e:
        return None,source,'error',type(e).__name__+': Olvin ehdotushaku epäonnistui; aiempi tieto säilytetty.'

def olvi_self_test():
    # Historical-format synthetic fixture, not a 2027 decision.
    minutes="Olvi plc’s Annual General Meeting Aika: 1 April 2027 at 11:00. The financial statements and consolidated financial statements for 2026 were adopted. 8 § Use of the profit shown on the balance sheet and resolution on the payment of dividend In accordance with the proposal of the Board of Directors, it was decided to distribute a dividend of EUR 1.40 to both Series A and Series K shares. The dividend will be paid in two instalments so that the first instalment of 0.70 euros per share will be paid on 30 April 2027 to shareholders on the record date, 7 April 2027. The other instalment of 0.70 euros share will be paid on 30 September 2027 to shareholders. 9 § Resolution"
    assert olvi_decision(minutes)=={0:['04-30',.7,True],1:['09-30',.7,True]}
    assert not olvi_decision(minutes.replace('was decided','was proposed'))
    assert not olvi_decision(minutes.replace('1.40','1.50'))
    assert not olvi_decision(minutes.replace('2026','2025'))
    proposal='The Board of Directors proposes that a dividend of EUR 1.40 (1.35) shall be paid for 2026 on each Series K and Series A share. The first instalment (EUR 0.70 per share) shall be paid on 30 April 2027 to shareholders. The second instalment (EUR 0.70 per share) shall be paid on 30 September 2027.'
    assert olvi_proposal(proposal)['items']==[['2027-04-30',.7],['2027-09-30',.7]]
    assert olvi_proposal(proposal.replace('1.40','1.50'))['items']==[]
    assert olvi_proposal(proposal.replace('proposes','decided')) is None
    html='<a href="/app/uploads/2027/minutes.pdf">Olvi Plc Annual General Meeting 2027 Minutes</a><a href="/app/uploads/2026/minutes.pdf">Olvi Plc Annual General Meeting 2026 Minutes</a><a href="https://example.org/app/uploads/2027/minutes.pdf">AGM 2027 Minutes</a>'
    assert olvi_pdf_links(html,OLVI_AGM,'minutes')==['https://www.olvigroup.fi/app/uploads/2027/minutes.pdf']
    d={'catalog':[{'names':['olvi'],'currency':'EUR','items':[['04-30',.67],['09-30',.68]]}]}
    assert last_apply(d,'olvi',olvi_decision(minutes),OLVI_AGM,'2027-04-01')[0]=='updated'
    assert last_apply(d,'olvi',{0:['04-30',.8,True]},OLVI_AGM,'2027-04-02')[0]=='review'
    print('1.5.6: Olvi document recognition, proposal and decision protection tests passed.')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fixture', type=Path)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--self-test', action='store_true')
    args = ap.parse_args()
    self_test()
    new_self_test()
    extra_self_test()
    last_self_test()
    more_self_test()
    proposal_self_test()
    olvi_self_test()
    file = ROOT/'dividends-2027.json'
    data = json.loads(file.read_text(encoding='utf-8'))
    assert data.get('schema') == 1 and data.get('year') == 2027
    aliases = set()
    for row in data['catalog']:
        assert row['currency'] in ('EUR','SEK') and row['source'].startswith('https://')
        assert row['names'] and (bool(row['items']) != (row.get('distribution')=='accumulating'))
        if row.get('distribution')=='accumulating':
            assert urlparse(row['source']).hostname=='www.ishares.com' and any(re.fullmatch(r'ie[a-z0-9]{10}',n) for n in row['names'])
        for name in row['names']:
            key = ' '.join(name.lower().split())
            assert key not in aliases, 'Duplicate alias: '+key
            aliases.add(key)
        dates = set()
        for item in row['items']:
            assert len(item) in (2,3) and (len(item)==2 or type(item[2]) is bool)
            assert dt.date.fromisoformat('2027-'+item[0]) and item[0] not in dates
            assert type(item[1]) in (int,float) and 0 < item[1] < 100
            dates.add(item[0])
    configured = set(('fortum','kesko','orion')) | set(NEW_KEYS.values()) | set(EXTRA) | set(LAST_SOURCES) | set(MORE_SOURCES)
    baseline_only = {row['names'][0] for row in data['catalog'] if row.get('updateMode')=='baseline'}
    assert baseline_only <= {'ishares stoxx europe 600 health care ucits etf'}
    assert not (configured & baseline_only)
    assert configured | baseline_only == {row['names'][0] for row in data['catalog'] if row['items']}, 'Source coverage mismatch'
    directory = data.get('directory', [])
    directory_aliases = set()
    for entry in directory:
        assert isinstance(entry['name'], str) and entry['name']
        assert isinstance(entry['aliases'], list) and entry['aliases']
        for alias in entry['aliases']:
            key = ' '.join(alias.lower().split())
            assert key not in directory_aliases, 'Duplicate directory alias: '+key
            directory_aliases.add(key)
        assert entry.get('catalogId') is None or entry['catalogId'] in {row['names'][0] for row in data['catalog']}
    print('Catalogue validation passed: '+str(len(data['catalog']))+' groups.')
    if args.self_test: return 0
    today = dt.datetime.now(ZoneInfo('Europe/Helsinki')).date().isoformat()
    if args.fixture:
        print(parse_fortum(args.fixture.read_text(encoding='utf-8')))
        return 0
    results = [check_issuer(data, name, today) for name in ('fortum','kesko','orion')]
    results.extend(check_new(data,name,today) for name in NEW_SOURCES)
    results.extend(check_extra(data,today))
    results.extend(check_last(data,today))
    results.extend(check_more(data,today))
    assert len(results)==len(configured)
    proposal_changed,proposal_results=check_proposals(data,today)
    changed = proposal_changed or any(r['result']=='updated' for r in results)
    errors = any(r['result']=='error' for r in results+proposal_results)
    review = any(r['result']=='review' for r in results+proposal_results)
    report = {
        'checked':today, 'result':'updated' if changed else ('error' if errors else ('review' if review else 'unchanged')),
        'message':' | '.join(r['issuer'].title()+': '+r['message'] for r in results),
        'source':AGM,
        'coverage':'Viikkohaku: '+str(len(results))+'/'+str(len(configured)+len(baseline_only))+' maksavia arvopaperiryhmää. '+str(len(baseline_only))+' perusennustetta ilman automaattista hakua. 49 ryhmällä maksujen tulkintamoduuli (osa eristä), 18 ryhmällä lähdeseuranta ja käsitarkistus. Lisäksi 3 erikseen tunnistettua kasvuosuutta. Nasdaq ei käytössä.',
        'sources':results, 'proposal_sources':proposal_results, 'proposal_coverage':str(len(proposal_results))+' yhtiötä', 'version':'1.7.3'
    }
    print(json.dumps(report, ensure_ascii=False))
    if not args.dry_run:
        if changed: file.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        (ROOT/'update-status.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return 0

if __name__ == '__main__': sys.exit(main())
