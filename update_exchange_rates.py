#!/usr/bin/env python3
"""Public ECB reference rate. EUR is the base; SEK per EUR."""
import argparse
import datetime as dt
import json
import math
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
FILE = ROOT / 'exchange-rates.json'
SOURCE = 'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml'
NS = '{http://www.ecb.int/vocabulary/2002-08-01/eurofxref}'

def validate_quote(date, rate, today):
    if not isinstance(date, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
        raise ValueError('Virheellinen päivämäärä')
    day = dt.date.fromisoformat(date)
    if day > today or day.weekday() > 4:
        raise ValueError('Virheellinen viitekurssin päivä')
    if type(rate) not in (int,float) or not math.isfinite(rate) or not 1 <= rate <= 100:
        raise ValueError('Virheellinen SEK/EUR-kurssi')
    return date, float(rate)

def parse_xml(raw, today):
    if len(raw) > 128_000 or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('Virheellinen XML')
    root = ET.fromstring(raw)
    days = root.findall('.//' + NS + 'Cube[@time]')
    if len(days) != 1: raise ValueError('Odotettiin yhtä viitepäivää')
    values = days[0].findall(NS+'Cube[@currency="SEK"]')
    if len(values) != 1: raise ValueError('SEK puuttuu tai on moninkertainen')
    return validate_quote(days[0].attrib['time'],float(values[0].attrib['rate']),today)

def merge(old, quote, today):
    date, rate = validate_quote(*quote,today)
    validate_quote(old['date'],old['rate'],today)
    if date < old['date']: raise ValueError('Aiempi viitepäivä')
    return {'schema':1,'base':'EUR','currency':'SEK','date':date,'rate':rate,
            'checked':today.isoformat(),'result':'updated' if (date,rate)!=(old['date'],old['rate']) else 'unchanged',
            'source':SOURCE}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def download():
    request=urllib.request.Request(SOURCE,headers={'User-Agent':'Osinkokalenteri/1.5 (weekly public ECB reference rate)','Accept':'application/xml,text/xml'})
    with urllib.request.build_opener(NoRedirect()).open(request,timeout=12) as res:
        if res.geturl()!=SOURCE: raise ValueError('Odottamaton osoite')
        return res.read(128_001)

def self_test():
    today=dt.date(2027,1,7)
    fixture=b'<Envelope xmlns="http://www.gesmes.org/xml/2002-08-01" xmlns:e="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><e:Cube><e:Cube time="2027-01-06"><e:Cube currency="USD" rate="1.2"/><e:Cube currency="SEK" rate="10.5"/></e:Cube></e:Cube></Envelope>'
    quote=parse_xml(fixture,today)
    assert quote==('2027-01-06',10.5)
    assert 105/quote[1]==10
    old={'date':'2027-01-05','rate':10.4}
    assert merge(old,quote,today)['result']=='updated'
    assert merge({'date':quote[0],'rate':quote[1]},quote,today)['result']=='unchanged'
    for raw in (fixture.replace(b'SEK',b'NOK'), fixture.replace(b'10.5',b'0'),fixture.replace(b'2027-01-06',b'2027-01-08'),b'<!DOCTYPE x>'+fixture,fixture.replace(b'<e:Cube currency="USD" rate="1.2"/>',b'<e:Cube currency="SEK" rate="11"/>')):
        try: parse_xml(raw,today)
        except (ValueError,ET.ParseError): pass
        else: raise AssertionError('Virheellinen XML hyväksyttiin')
    try: merge({'date':'2027-01-07','rate':10.4},quote,today)
    except ValueError: pass
    else: raise AssertionError('Vanhempi päivämäärä hyväksyttiin')
    print('EKP: 10 ohjelmallista tarkistusta läpäisty.')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--self-test',action='store_true')
    args=parser.parse_args()
    self_test()
    if args.self_test: return
    today=dt.datetime.now(ZoneInfo('Europe/Helsinki')).date()
    old=json.loads(FILE.read_text(encoding='utf-8'))
    if old.get('schema')!=1 or old.get('base')!='EUR' or old.get('currency')!='SEK' or old.get('source')!=SOURCE:
        raise ValueError('Virheellinen paikallinen kurssitiedosto')
    validate_quote(old['date'],old['rate'],today)
    try:
        report=merge(old,parse_xml(download(),today),today)
    except Exception as e:
        report={**old,'checked':today.isoformat(),'result':'error','message':type(e).__name__+': aiempi viitekurssi säilytetty.'}
    tmp=FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    tmp.replace(FILE)
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__': main()
