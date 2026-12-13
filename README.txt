Osinkokalenteri 1.4.1 — viikkopäivityksen pilotti

Päivitys EI vielä kata Nasdaqia eikä kaikkia omistuksia. Nasdaqin julkisilla
sivuilla on rajoittavia käyttöehtoja; RSS:n käyttöoikeus tietokannan
rakentamiseen ja uudelleenjulkaisuun on varmistamatta. Ei automaattista hakua
Nasdaqista. Fortumin käyttöehdot sallivat julkisten tiedotteiden käytön
lähde mainiten. Pilotti lukee Fortumin yhtiökokoussivun julkisen päätöksen.
Ei maksullisia API-avaimia, ei maksullisia tekoälypalveluita.

ASENNUS (nykyinen julkinen GitHub-repositorio, main):
1. Varmuuskopioi sovelluksen tiedot JSON-tiedostoon. Älä julkaise varmuuskopiota.
2. Pura ZIP. Lataa juuritason tiedostot (ei ZIP-tiedostoa) GitHubiin.
3. Avaa Settings > Pages > Source ja vaihda GitHub Actions -vaihtoehtoon.
   Vanha haarasta julkaisu ei päivity automaattisesti GITHUB_TOKEN-pushista.
4. Jos .github/workflows/dividends.yml ei siirtynyt kansiolatauksessa,
   valitse Add file > Create new file, nimeksi .github/workflows/dividends.yml,
   liitä ZIP:n kyseisen tiedoston sisältö ja Commit changes.
   Windows voi piilottaa pisteellä alkavan kansion. Tarvittaessa avaa
   workflow-tiedosto tekstieditorilla erillisestä latauksesta.
5. Actions > Osinkokalenterin viikkopäivitys ja julkaisu > Run workflow > main.
   Tarkista build ja deploy. Ensimmäinen ajo voi ilmoittaa, ettei 2027 päätöstä
   löydy; se ei ole uusi osinkotieto. Jos GitHub ilmoittaa oikeusvirheestä,
   tarkista Settings > Actions > General ja että Actions on sallittu.
6. Avaa iPhonen sovellus verkossa ja valitse Maksut > Päivitä osinkotiedot verkosta.
   Tarkista versionumero 1.4.1 ja viikkohaun tila.

Ajastus torstaisin 08.07 Suomen aikaa (poikkeama tasatunnista kuormituksen
vähentämiseksi). Manuaalinen ajo myös mahdollinen. Käyttää vain tavallista
ubuntu-latest-runneria julkisessa repositoriossa; ei yksityisessä repositoriossa.
GitHub voi viivästyttää ajastuksia tai poistaa ne käytöstä 60 päivän passiivisuuden
jälkeen. Varmista ajoittain, että Actions näyttää tuoreen ajon.

Osinkotietokannan seitsemän aiempaa arvopaperia ja omat säännöt säilyvät.
Aiemmin lisättyjä kalenterimaksuja ei muuteta; ennustelaskenta ohittaa ne
omistukset, joilla on jo 2027 maksu. Jos haluat laskea uuden ennusteen kyseiselle
omistukselle, poista vain sen vanhat ennustemaksut käsin (älä poista toteutuneita).
Tietokannan published on viimeinen sisältömuutos, checked on viimeisin hakuyritys.
Jos Fortumin sivu muuttuu, haku estetään tai teksti ei vastaa tarkkaa mallia,
vanha tieto säilytetään. Ristiriitainen vahvistettu erä vaatii käsintarkistuksen.

Lähteet:
https://www.nasdaq.com/legal
https://subscribe.news.eu.nasdaq.com/rss
https://www.fortum.com/legal/legal-notice
https://www.fortum.com/investors/annual-general-meeting
https://docs.github.com/en/actions/concepts/billing-and-usage
https://docs.github.com/en/actions/concepts/security/github_token
