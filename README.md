# Industrial Fieldbus Lab - PROFIBIU DP & IO-Link

Interaktiivinen teollisuuden kenttäväylien harjoitus- ja pakettianalyysiympäristö, joka mallintaa PROFIBUS DP (RS-485)- ja IO-Link (IEC 61131-9) -protokollien tavutason toiminnan, syklisen ja asyklisen tiedonsiirron, vikatilanteet sekä laboratoriosarjan kysymykset (Q1-Q16).

## Järjestelmäarkkitehtuuri

- PROFIBIU DP -simulaattori (protocols/profibus_dp.py):
  - Master (osoite 2) keskustelee syklisesti kenttälaitteiden kanssa (Slave 4: ET200SP Remote I/O SIEM81AB�GSD, Slave 7: SINAMICS G120 SI0281E5.GSD).
  - Mallintaa aidot kehystyypit (SD1 0x10, SD2 0x68, ED 0x16), LE/LEr-pituusvarmistuksen, FCS-tarkistussumman, RS-485-päätevastusten puuttumisesta johtuvat heijastusvirheet sekà Slave_Diag-diagnöstiikkakehylkset (FC = 0x0A).
- IO-Link Master & Smart Sensor -simulaattori (protocols/iolink.py):
  - Point-to-point-liitentä IO-Link Master Port 1:n ja optisen etäisyysanturin (COM, 230.4 kbps) välillä.
  - Tukee SIO-tilaa (24 V binäärikytkentä), PREOPERATE-herätystä (WURQ ja IODD-parametrit) sekä OPERATE-tilan M-sekvenssikehyksiä (TYPE_2_V), asyklisiä ISDU-kyselyitä (Index / Subindex) ja Event-hälytyksiä (0x8DF0, 0x5101).
- Web-pakettianalysaattori & Labra (web-lab/app.py & web-lab/index.html):
  - FastAPI-palvelin ja selainkäyttöliittymä reaaliaikaiseen pakettikaappaukseen, vikasimulointiin sekä Q1-Q16 (ARVO / SELITYS) -tehtävien tarkistukseen ja answers.txt-vientiin.
- Testaus ja CI (tests/ & .github/workflows/ci.yml):
  - Automaattiset pytest-yksikkö- ja rajapintatestit.

## Käyttönotto ja ajaminen paikallisesti

1. Luo virtuaaliympäristö ja asenna riippuvuudet:
   python -m venv venv
   pip install -r requirements.txt

2. Käynnistä kenttäväyllälabra:
   uvicorn app:app --app-dir web-lab --host 127.0.0.1 --port 8000

3. Avaa selaimessa osoite http://127.0.0.1:8000

4. Aja yksikkö- ja rajapintatestit:
   python -m pytest -v
