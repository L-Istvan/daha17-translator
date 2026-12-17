# 4. fázis: Videa-feltöltés

A főprogram a külön [videa-uploader](https://github.com/L-Istvan/videa-uploader)
csomag nyilvános Python-függvényeit hívja:

```python
from videa_uploader import upload_video
```

A feltöltés megvalósítása és saját tesztjei a külön repóban vannak.
A felirat ráégetését ebben a projektben a `subtitleBurn.py` végzi.

A negyedik fázis a harmadik fázis kész magyar SRT-jét FFmpeggel ráégeti
egy új `Daha17_<rész>_1080p.hu.mp4` fájlba, majd ezt tölti fel.
Az eredeti videó megmarad; a Videán nincs külön feliratcsatolási lépés.
A kódolás H.264 (libx264, CRF 18, medium), a hangot változatlanul másolja.
A fehér, körvonalas magyar szöveget libass rajzolja DejaVu Sans betűtípussal.
Ehhez FFmpeg libass/libx264 támogatás és a betűtípus szükséges;
a Docker-kép mindet telepíti.

A ráégetés időigényes, és az eredeti mellett a feliratos videónak is kell hely.
A kész fájl mellé `.hu.burn.json` mentés kerül: az eredeti videó azonosságát,
a felirat tartalmának hashét, a kódolási beállításokat és a kimenet azonosságát
ellenőrzi. Egyezéskor nem kódol újra. Hibánál vagy Ctrl+C megszakításnál
a félkész fájl nem kerül a végleges MP4 helyére, feltöltés sem indul.
Ha már van feltöltési mentés, de a ráégetés bemenete vagy kimenete megváltozott,
a program ellenőrzést kér, és nem írja felül a feltöltéshez tartozó helyi fájlt.

A feliratos feltöltés külön `.hu.videa.json` bizonylatot kap. A korábbi
`.videa.json` megmarad, és nem számít a feliratos változat feltöltésének.
Az első ilyen futás új videót tölt fel; a régi videót nem törli a Videáról.
A `main.py` elején kapcsolható be a teljes folyamat:

```python
max_batches = None
upload_to_videa = True
```

Az új feltöltés címe, leírása és címkéi mindig a beállított epizódszámból készülnek.
Például a 25. résznél:

- Cím: `Daha 17 25 rész magyar felirattal`
- Leírás: `Daha 17 25 rész magyar felirattal. Török sorozat magyar feliratos epizódja.`
  Üres sor után: `Magyar felirat: AI segítségével fordítva.`
- Címkék: `Daha 17 25 rész magyar felirattal`, `Daha 17 25 rész`, `Daha 17 25`.

A már kész feltöltés adatlapját az újraindítás nem írja át. A feltöltő normál Videát használ,
`film/animáció` kategóriával; a további részleteket a csomag README-je írja le.
A program nem ad át `force=True` értéket: a duplikálást megelőző ellenőrzések
bekapcsolva maradnak.
A főprogram `headless=True` értékkel indítja a feltöltőt, ezért nem jelenik meg
böngészőablak. A `videa-uploader login` kézi bejelentkezése továbbra is látható.

### Már feltöltött piszkozat folytatása

A 0.3.1-es feltöltő magyar és angol űrlappal is működik. Ha a fájlátvitel sikeres,
de az adatlap kitöltése hibázott (`status: "uploaded"` a `.videa.json` fájlban),
az eredeti paranccsal folytatható. A program ellenőrzi a helyi videó azonosságát,
a mentett Videa-azonosítót és a saját, szerkeszthető piszkozatot. Csak az adatlapot
menti; nem küldi fel újra a videót. Az eredeti bizonylatot őrizd meg.

```bash
docker compose build daha17
./docker/check.sh
docker compose run --rm -T daha17 python main.py --directory /data --episode 26 --post-reddit --headed
```

A parancs a feliratos videó adatlapjának mentését és Reddit-publikálást is elvégezheti.
`publishing` állapotnál a program új mentés nélkül, csak GET kérésekkel
visszaellenőrzi a saját szerkesztőoldalon a videóazonosítót, címet, leírást és
címkéket, majd a videólistában a végleges hivatkozást és kategóriát. Csak teljes
egyezésnél állítja készre a bizonylatot; hiánynál vagy eltérésnél továbbra is
leáll. A Videa 30 karakteres címkerövidítését figyelembe veszi.
`transferring` állapotnál kézi ellenőrzés kell; a videólistában látható link
önmagában nem bizonyít sikeres adatlapmentést.

A feltöltő fájlválasztás előtt megvárja a Videa fájlkezelőjének elkészültét,
30 másodpercenként naplózza az elküldött bájtokat, és a bizonylat
`transfer` mezőjében megőrzi az utolsó mérést. Hálózati vagy HTTP-hibánál,
illetve 180 másodpercnyi előrehaladás nélküli várakozásnál leáll, és külön
jelzi az el nem indult küldést, az adatátvitelt vagy a szerver válaszára várást.
A Daha17 a több GB-os epizódok lassú feltöltésére legfeljebb 8 órát enged;
a 3 perces elakadásfigyelés közben is működik. Hibánál a bizonytalan bizonylat
megmarad, így az ütemező nem indít ellenőrizetlenül ismételt feltöltést.
A csomag `.videa.json.lock` fájlja párhuzamos könyvtárhívások ellen véd; hirtelen
leállás után csak a korábbi folyamat és a bizonylat ellenőrzésével törölhető.

## 5. fázis: Videa-ellenőrzés

A sikeres 4. fázis után automatikusan ellenőrzi a kiválasztott epizód videóját.
Az epizód saját `.hu.videa.json` mentéséből azonosítja a videót, majd élőben
lekéri a nyilvános lejátszó adatait. Ha van videóadat és nem üres videóforrás,
sikeresnek jelöli az 5. fázist, és naplózza: `IGEN FEL VAN MÁR TÖLTVE`.
A magyar felirat a képen van, ezért nincs szükség a lejátszó külön feliratsávjára.
Ha nincs `.hu.videa.json`, az önálló ellenőrzés és a Reddit-posztolás a korábbi
`.videa.json` mentést is olvassa. Ha van új bizonylat, mindig azt használja;
félkész új feltöltésnél nem lép vissza a régi videóra.
Hiányzó videóforrásnál vagy hálózati hibánál az ellenőrzés leáll.
A főprogram egyszer ellenőriz, az ütemező szükség esetén óránként újrapróbálja.

Önállóan, letöltés, fordítás és feltöltés nélkül:

```bash
python3 main.py --check-videa --episode 25 --directory .
```

Dockerben:

```bash
docker compose run --rm daha17 python main.py --check-videa --episode 25 --directory /data
```

A helyi MP4 nem szükséges az önálló ellenőrzéshez, a részhez tartozó
feltöltési mentés igen. A `latest_upload.json` továbbra is a 4. fázis eredménye,
nem az élő ellenőrzés igazolása. Az ellenőrzés nem módosítja a Videa tartalmát.

## 6. fázis: Reddit-poszt a külön csomaggal

A posztolást a külön `reddit-poster` Python-csomag végzi. Ebben a projektben
csak a meghívás és az epizód alapján előállított cím/szöveg van (`redditPhase.py`).
A `--post-reddit` kapcsoló engedélyezi a publikálást; nélküle nincs Reddit-poszt.
Csak sikeres 5. fázis után indul. A `--check-videa` önmagában továbbra is csak ellenőriz.

A [reddit-poster](https://github.com/L-Istvan/reddit-poster) csomagot
közvetlenül a publikus GitHub-repóból telepítjük, a `requirements.txt` és
`requirements.lock` fájlban rögzített teljes commithoz kötve.
A szerverre csak a Daha17 projekt kell, külön reddit-poster munkamappa nem.
Nem használunk `sys.path` módosítást, és a posztoló forrása nincs ebbe a repóba másolva.

Javításkor a külön reddit-poster repóban módosítsd és publikáld a kódot, majd
itt mindkét követelményfájlban frissítsd a commitazonosítót az ellenőrzött új
verzióra. Ezután telepítés/frissítés a Daha17 könyvtárából:

```bash
.venv/bin/python -m pip install --upgrade -r requirements.txt
```

A `.env` fájlban add meg a célközösséget: `REDDIT_SUBREDDIT=sajat_kozosseg`.
Belépéshez használd a külön csomag `reddit-poster login` parancsát.
A `REDDIT_SESSION_PATH` megadhatja a már elmentett Reddit-munkamenetet;
üresen a csomag alapértelmezése érvényes. A `REDDIT_STATE_DIR` üresen
a célmappa `reddit-state/` könyvtára. Ezt tartósan őrizd meg: a csomag
itt védi az azonos subreddit/cím/szöveg ismételt beküldését. Bizonytalan
beküldést nem ismétel automatikusan; ilyenkor kövesd a poszter hibaüzenetét.

Teljes feldolgozás és **valódi Reddit-publikálás** (a 26 csak példa):

```bash
python3 main.py --episode 26 --post-reddit
```

Már feltöltött rész élő ellenőrzése és utána **valódi publikálás**, az első
négy fázis újrafuttatása nélkül:

```bash
python3 main.py --episode 26 --check-videa --post-reddit
```

A cím: `Daha 17 – 26. rész magyar felirattal`. A szöveg az adott rész
elkészült magyar feliratát jelzi és annak Videa-lejátszólinkjét tartalmazza.
Minden részszám a kiválasztott `--episode` értékből készül. A linket az epizód
saját `.videa.json` bizonylatából veszi, nem a `latest_upload.json` fájlból.
Reddit-hibánál a 6. fázis leáll, a korábbi fázisok eredménye megmarad.

Ha a Reddit csak `--headed` módban működik, itt is használhatod:

```bash
python3 main.py --episode 25 --check-videa --post-reddit --headed
```

A célközösséget a **Daha17 saját `.env` fájljában** add meg:
`REDDIT_SUBREDDIT=tesztecske` (a saját közösséged nevével).
A külön reddit-poster projekt `.env` fájlját a hívó nem tölti be automatikusan.
A `--headed` a `REDDIT_HEADLESS` értékétől függetlenül `headless=False` értéket
ad át a Reddit-csomagnak; a Videa működését nem változtatja meg.
Dockerben ugyanez a kapcsoló elindítja az Xvfb virtuális kijelzőt is:

```bash
docker compose run --rm -T daha17 python main.py --directory /data --episode 25 --check-videa --post-reddit --headed
```

### Reddit a meglévő Docker-konténerben

A Docker-build a `requirements.lock` alapján GitHubról telepíti a posztert.
Nem kell szomszédos projektmappa vagy külön buildkontextus. A rögzített
commit frissítése után építsd újra az image-et:

```bash
docker compose build daha17
```

A konténer induláskor mind a videa-uploader, mind a reddit-poster telepített
Git-commitját összeveti a lockban szereplővel.

A mentett Reddit-belépést `reddit-session.json` néven importáld a meglévő
`session` volume-ba a [telepítési leírás](deployment.md) szerint. A konténerben
az útvonala `/session/reddit-session.json`, módja 600; a `REDDIT_SUBREDDIT`
a host `.env` fájljából érkezik. A posztolási bizonylatok `/data/reddit-state`
alatt maradnak meg a data volume-on. A Videa és Reddit munkamenet külön fájl.

```bash
docker compose run --rm daha17 python main.py --directory /data --episode 26 --check-videa --post-reddit
```

A Reddit Chromium-indításait a build külön ellenőrzött patch-csel sandboxosra
állítja (`docker/enable_reddit_sandbox.py`), az upstream projekt módosítása nélkül.
Eltérő indítási kódnál a build leáll, a patch felülvizsgálandó.
A [konténeres sandbox-próba](deployment.md) továbbra is szükséges.
Alapból rejtett böngésző fut. Ha a Reddit ezt HTTP 403-mal blokkolja,
a posztolás hibával leáll. A csomag látható böngészős módját a
`REDDIT_HEADLESS=false` vagy a `--headed` kapcsoló engedélyezi. A Daha17-image
Xvfb-t is tartalmaz: Dockerben az entrypoint automatikusan virtuális kijelzőt
indít, helyben látható böngészőablak nyílik. Az integrált image Reddit-hozzáférését
az adott VPS-en külön kell ellenőrizni.

### Állandó fájlnév másik projekt számára

Sikeres ráégetés és feltöltés után a célmappában mindig ugyanaz a
`latest_upload.json` fájl frissül, például:

```json
{"episode": 25, "url": "https://videa.hu/player?v=abcdefghijkl1234"}
```

A másik projektnek csak ezt az állandó útvonalat kell ismernie, és az `url`
mezőt kiolvasnia. Az első sikeres futás előtt a fájl még nem létezik.
Sikertelen futáskor az előző eredmény megmarad; az `episode` mutatja, melyik
részhez tartozik. Újraindításkor a már kész feltöltés linkje is kikerül ide.
A fájl cseréje atomi, így az olvasó nem kap félkész JSON-t.
A Videa videófeldolgozása a link mentésekor még tarthat.
Ez a helyi eredményfájl nem kerül Gitbe. Kiolvasás a másik projektben:

```python
import json
from pathlib import Path

latest = Path("/a/letoltesi/celmappa/latest_upload.json")
if latest.is_file():
    result = json.loads(latest.read_text(encoding="utf-8"))
    episode = result["episode"]
    url = result["url"]
```

### Bejelentkezés és meglévő munkamenet

Új telepítésnél:

```bash
videa-uploader login
```

Ez csak kézi bejelentkezést és munkamenetmentést végez. A csomag alapértelmezett
helye `~/.config/videa-uploader/session.json` (`XDG_CONFIG_HOME` figyelembevételével).

Az átállás a korábbi projektbeli `.videa-session.json` fájlt is felismeri.
Ha mindkét helyen van mentés, a legutóbb mentettet használja, egyező időpontnál
a csomag alapértelmezettjét. Így a `videa-uploader login` friss belépését nem
árnyékolja be a korábbi helyi fájl. A kiválasztott útvonal a negyedik fázis
indulásakor megjelenik a terminálon és a `pipeline.log` fájlban.
Kifejezetten a régi helyi mentés frissítéséhez:

```bash
videa-uploader --session "$PWD/.videa-session.json" login
```

A `.env` fájlban a `VIDEA_SESSION_PATH` felülbírálhatja a munkamenet helyét.
A kiválasztás sorrendje: explicit `VIDEA_SESSION_PATH`, a két ismert hely közül
a legfrissebb meglévő mentés, végül a csomag alapértelmezett helye.
A kiválasztott munkamenetet a feltöltő kapja. A bejelentkezési fájlokat nem másolja.

A főprogram betölti a projekt `.env` fájlját, és az opcionális `VIDEA_EMAIL`,
`VIDEA_PASSWORD` értékeket kifejezetten átadja a feltöltőnek. A könyvtár önmagában
nem tölti be ennek a projektnek a beállításait. Valódi adatot ne írj a forráskódba.

### Mentések és önálló parancsok

A feliratos videó melletti `.hu.videa.json` mentéssel kész videót nem küld újra. Bizonytalan korábbi
kísérletnél leáll, és ellenőrzést kér; nem készít automatikusan másolatot.
A negyedik fázis eredménye és hibája továbbra is a `pipeline.log` fájlba kerül.

A ráégetés és feltöltés teljes folyamatához a `main.py` használható.
A csomag önálló feltöltőparancsa is használható már elkészített feliratos
videóval; ez **valódi feltöltést végez**:

```bash
videa-uploader upload Daha17_25_1080p.hu.mp4 --title "Daha 17 25 rész magyar felirattal"
```

Ha a régi helyi munkamenetet használod, a parancs elé a fenti `--session` opciót
is add meg. A csomag frissítéséhez a `requirements.txt` Videa-hivatkozásában
rögzített commitot kell tudatosan frissíteni és az új függőséget telepíteni;
a Videa-repóba történő push önmagában nem módosítja a telepített verziót.
