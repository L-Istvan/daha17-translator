# Telepítés

Python 3.10 vagy újabb, Git, valamint FFmpeg/ffprobe szükséges.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

A `requirements.txt` a letöltő és fordító Python-függőségei mellett a külön
[**videa-uploader**](https://github.com/L-Istvan/videa-uploader) csomagot is
telepíti GitHubról. A feltöltő egy ellenőrzött teljes commitazonosítóhoz van kötve;
nem a szomszédos munkamappát és nem egy helyi feltöltőkód-másolatot használja.
A `yt-dlp` is ebből a fájlból települ.

## Futtatás

```bash
python3 main.py
```

Teljes videó- és hangellenőrzéssel:

```bash
python3 main.py -safe
```

A `--safe` ugyanígy használható. Kapcsoló nélkül csak a videófájl meglétét és
nem üres méretét ellenőrzi; a sérült képkockák és hangsávok észrevétlenek maradhatnak.
Pythonból a `run_pipeline(..., safe=True)` kapcsolja be a teljes ellenőrzést.
Mindkét indítás a teljes folyamatot futtatja; a kapcsoló csak az alapos
videóellenőrzést szabályozza. Az FFmpeg kapcsoló nélkül is szükséges a letöltött
videó MP4-be csomagolásához.

A `main.py` sorrendben futtatja a videóletöltést, a török felirat letöltését,
majd a magyar fordítást és az opcionális Videa-feltöltést. Bármelyik lépés hibájánál azonnal leáll; a következő
lépés nem indul el. A kért epizódszámot az `episode` változóban állítsd be.
Pythonból másik mappával is indítható:

```python
from main import run_pipeline

run_pipeline(episode=25, directory="/home/fedora/Videók")
```

A sikeres lépések és a leállások a terminálra és a célmappa `pipeline.log`
fájljába kerülnek, budapesti időponttal (UTC-eltolással), a lépés nevével és az
okkal. A napló minden indításkor bővül. A kilépési kód siker esetén 0, hibánál 1,
Ctrl+C megszakításnál 130. A napló nem tartalmaz API-kulcsot.

Meglévő videót és feliratot nem tölt újra. A videót `-safe` módban FFmpeggel ellenőrzi, a
feliratot helyben SRT-ként beolvassa; üres vagy hibás fájllal nem folytatja.
A felirat először `.srt.part` néven mentődik, és csak sikeres írás után kapja meg
a végleges nevét. A magyar kimenet meglétekor ellenőrzi a formátumot és kihagyja
a fordítást; félbeszakadt fordítást a kész adagokból folytat.

A `directory` egy már létező célmappa; a `"."` az aktuális munkamappát jelenti.
Nem létező útvonal vagy fájl megadása esetén a program még a hálózati
lekérések előtt hibával leáll; nem hoz létre mappát.
A külön használt letöltőben a `target_episode` alapból minimumot jelent;
a főprogram pontos epizódegyezést kér. Az `episode` alapján az epizódlistából
választja ki a tényleges oldalt: a 25. részhez a 25. rész archivált oldalát,
a legújabbhoz annak aktuális linkjét. Így egy új rész megjelenése nem akadályozza
a korábbi rész új letöltését. A `page_url` külön hívásnál explicit felülbírálás.
A fájlnév az oldal tényleges epizódszámát követi, például
`Daha17_25_1080p.mp4`. Meglévő MP4-et nem ír felül.

A program ellenőrzi az epizód számát, lekéri az oldal Dailymotion-videóazonosítóját,
majd ablak nélkül betölti a Dailymotion-lejátszót. A kapott HLS mesterlistából
kifejezetten a `/h264_aac_fhd/.../manifest.m3u8` címet választja ki és ellenőrzi.
Nem kell kézzel kattintani vagy Entert nyomni. A lejátszó betöltése után legfeljebb
60 másodpercig vár az FHD címre; hiányában hibával kilép.

A cím aláírást tartalmaz, ezért később lejárhat. Friss címért futtasd újra a programot.

A feliratletöltés közvetlenül a
`https://cdn.duhnet.tv/C13/2013kanald/dizi/daha17/doy<epizódszám>.srt`
címet kéri le. Egyetlen GET kérés ellenőrzi a HTTP-státuszt és tölti le a fájlt.
A feliratot az MP4 mellé menti, például `Daha17_24_1080p.tr.srt` néven.
Meglévő feliratot nem ír felül. Ellenőrzi az SRT-formátumot is. Önálló hívásnál
hibára `None`-t ad; a főprogramnak `raise_errors=True` mellett továbbadja a konkrét hibát.
A főprogram mindhárom lépéshez ugyanazt az epizódszámot használja. Ha az oldal
másik részt kínál, nem párosítja azt a kért epizód feliratával, hanem leáll.
A letöltő külön használt `run()` függvényében a régi minimum-epizódszám viselkedés
megmaradt; a főprogram `exact_episode=True` értékkel kéri a pontos egyezést.

## Magyar felirat fordítása

A `subtitleTranslation.py` memóriába tölti a török SRT-t, és 100 forrásblokkos
adagokat dolgoz fel. A `main.py` a három lépés sorrendjét és a közös leállási naplót kezeli.

A jelenlegi `main.py` teszteléshez `max_batches=6` értéket ad át: csak az első
600 forrásblokkot dolgozza fel, és `Daha17_25_1080p.hu.test600.srt` néven menti.
A jelentés csak erre a részletre vonatkozik. A meglévő, azonos modellhez tartozó
adagokat felhasználja. A teljes fordításhoz a `main.py` elején állítsd
`max_batches = None` értékre; ekkor a már kész adagokból folytatja a teljes feliratot.

A `series_memory.json` tartalmazza a jóváhagyott neveket, beceneveket,
kapcsolatokat és a 160 szavas, a 24. rész végéig ismert történeti összefoglalót.
Minden API-kérés megkapja ezt a stabil háttéranyagot. A modell nem írja át a
memóriát; új eseményeknél kézzel frissítendő. A `ready` memória összefoglalója
150–250 szavas lehet. A szereplők tudását nem szabad az elbeszélői háttértudással
azonosítani, és a háttérből nem szabad párbeszédet kitalálni.

Minden fordítási kéréshez az előző legfeljebb 10 megtartott blokk török–magyar
párja kerül előzményként, valamint a következő 5 török blokk előretekintésként.
Ezek kizárólag háttéradatok, az API csak az aktuális adagot fordítja le.
A megtartott magyar blokkok folyamatos sorszámozása alapértelmezetten 1-ről
indul; a kihagyások nem fogyasztanak magyar sorszámot. A prompt rögzíti a
természetes párbeszéd, névkövetkezetesség, megszólítások és tartalmi szűrés szabályait.

A `subtitleQuality.py` kiszámolja a megjelenési időt, a szóközökkel együtt mért
látható karakterszámot, a karakter/másodperc értéket és a sorhosszakat. A 17 CPS
feletti sebesség, a két sornál több és a 42 karakternél hosszabb sor figyelmeztetés.
A sortörések és HTML-formázó tagek nem számítanak látható karakternek. A nem
pozitív vagy hibás időzítés hibát okoz. A 15–17 CPS irányérték, a jelentés fontosabb.

Nincs külön API-s kihagyásellenőrzés vagy olvashatósági javítás. Az API-t csak
fordításra hívja; a számozást, időzítést és SRT-szerkezetet Python ellenőrzi.
A modell által kihagyott blokkokat és az olvashatósági figyelmeztetéseket helyben
listázza, nem pótolja vagy javítja automatikusan újabb modellkéréssel.

A kész `.hu.srt` mellé `.hu.review.json` jelentés kerül a kihagyott török szövegekkel
és minden magyar blokk olvashatósági mérésével. Az `omission_audits` mezőbe új
AI-döntések nem kerülnek; régi kész adagokból betöltött döntések megmaradhatnak.
A `semantic_completeness_verified` értéke hamis: nincs tartalmi garancia.
Azonos időzítésű több forrásblokk esetén a program megáll, mert az SRT-válaszból
nem lehetne biztosan párosítani őket.

### Folytatás mentett adagokból

A `.hu.checkpoints/` könyvtárban atomi JSON-fájlokba menti minden sikeres adag
kezdeti fordítását és helyben ellenőrzött kész változatát. A sikeres API-válaszokat
is megőrzi, így egy későbbi helyi hiba után a korábbi sikeres hívásokat nem ismétli.
A korábbi, API-val már ellenőrzött kész adagokat is újrahasználja. A fordítási
promptot és a mentések azonosítását ezért változatlanul hagytuk.
Az állapot a teljes forráshoz, modellhez, prompthoz, memóriához és az adagolási
beállításokhoz kötött. Ha ezek változnak, új munkamenet indul; a régi mentés
megmarad. A mentések tartalomlenyomatát beolvasáskor ellenőrzi.

Félbeszakadt fordításhoz közvetlenül a fordítást hívd újra azonos paraméterekkel,
így a már létező videót nem kell újra letölteni:

```python
from subtitleTranslation import translate_episode_subtitle

translate_episode_subtitle(
    episode=25, directory=".", model="gpt-6-sol",
    batch_size=100, start_number=1, context_blocks=10,
    lookahead_blocks=5, memory_path="series_memory.json", cache_policy="auto",
)
```

A teljes magyar SRT-t és jelentést csak minden adag sikeres feldolgozása után
menti. Meglévő végleges kimenetet nem ír felül. Új modell vagy memória kipróbálásához
előbb nevezd át a két végleges kimenetet; a checkpointok elkülönülnek. Sérült
mentésnél megáll, nem fizet automatikusan újrafordításért. Egy API-hívás szerveroldali
sikere és a helyi mentés közötti megszakadás esetén nem garantálható a kettős költség
elkerülése. A mentések és válaszfájlok feliratszöveget tartalmaznak, API-kulcsot nem.

### API és mérés

Az API-kulcsot a projekt `.env` fájljában add meg: `OPENAI_API_KEY=sajat_kulcs`.
A fordító automatikusan betölti; a már megadott környezeti változót nem írja felül.
A `.env` Gitből kizárt, és csak a tulajdonosa olvashatja/írhatja.

Az `OPENAI_API_KEY` környezeti változó szükséges. Bashben parancselőzményekbe
írás nélkül megadható:

```bash
read -rsp 'OpenAI API-kulcs: ' OPENAI_API_KEY
export OPENAI_API_KEY
python3 main.py
```

A meglévő `requests` csomagot használja. Egy új adaghoz egy fordítási API-hívás
tartozik. A helyi ellenőrzés és jelentés nem eredményez külön díjköteles hívást.
Az API megkapja a feliratot és a sorozatmemóriát, `store=False` beállítással.

A `cache_policy="auto"` GPT-5.6 és újabb modelleknél a stabil developer-prefix
végére explicit cache-határt tesz, 30 perces élettartammal. Ilyen modellnél
`"12h"` is választható. Régebbi modellnél az `auto` nem küld új cache-paramétert;
a modell és a fiók támogatása szerint `"in_memory"` vagy `"24h"` adható meg.
A cache-írás is járhat költséggel, a találat nem garantált.
Lásd az [OpenAI cache-dokumentációját](https://developers.openai.com/api/docs/guides/prompt-caching).

A `.hu.usage.jsonl` napló hívásonként tárolja a modell nevét, feladattípust,
futásidőt, bemeneti/kimeneti/összes tokeneket, cached tokeneket, cache-írási
tokeneket (ha az API közli), és a cache-találat tényét. Megkülönbözteti a helyi
válasz- és adagújrafelhasználást a szerveroldali cache-találattól. Az API-hibák,
az adagok és a sikeres teljes futás ideje is naplózva van. A mérési napló nem
tartalmaz kulcsot vagy feliratszöveget. Az API és hálózati hibákra nincs korlátlan
automatikus újrapróbálás: az újraindítás a helyi mentésekből folytat.

A letöltést a yt-dlp végzi négy párhuzamos szegmenssel (`-N 4`),
`--abort-on-unavailable-fragments` és `--remux-video mp4` beállítással.
Az MP4-be csomagolás nem kódolja újra a videót. Sikertelen letöltés esetén
a program hibával lép ki; a részleges fájlok megmaradhatnak a folytatáshoz.

A letöltés után a program elutasítja a hiányzó vagy üres fájlt. A főprogram
`-safe` kapcsolóval FFmpeggel végigolvassa és dekódolja a videót és a hangsávokat,
a már meglévő MP4-et is. Ilyenkor csak sikeres ellenőrzés után folytatja a folyamatot.
A közvetlen `downloader.run()` és `download_episode()` hívások alapból teljes
ellenőrzést végeznek; ezeknél a `safe=False` kapcsolja ki. Ez nagy fájlnál időbe telhet; a hibás MP4 megmarad, ezért újrapróbálás
előtt el kell távolítani vagy át kell nevezni.

## Egységes, géppel olvasható állapot

Minden indítás a célmappában az adott epizód `Daha17_<rész>_status.json`
fájlját frissíti, például `Daha17_26_status.json`. Ez minden fázist egy helyen
mutat; a `pipeline.log` továbbra is időrendi napló. A JSON írása atomi, így a
másik program mindig teljes fájlt olvas. A fájl csak a funkció bevezetése után
futtatott lépések eredményeit mutatja, korábbi naplókból nem talál ki állapotot.
A meglévő `.videa.json` és `reddit-state` bizonylatok továbbra is szükségesek:
az összesítő nem vezérli a kihagyást vagy az ismételt beküldés elleni védelmet.

A `schema_version` jelenleg `1`, az `episode` a rész száma. A `stages` állandó
kulcsai (ezeket használd a magyar naplószöveg feldolgozása helyett):

| Kulcs | Fázis |
|---|---|
| `video_download` | Videó letöltése |
| `subtitle_download` | Török felirat |
| `subtitle_translation` | Magyar fordítás |
| `videa_upload` | Videa-feltöltés és feliratcsatolás |
| `videa_check` | Élő Videa-ellenőrzés |
| `reddit_post` | Visszaigazolt Reddit-poszt |

Minden fázis `status` mezője az alábbiak egyike:

| Állapot | Jelentés |
|---|---|
| `pending` | Még nincs eredmény; a kért fázis nem indult el |
| `running` | A művelet elkezdődött |
| `completed` | Sikeresen visszatért |
| `failed` | Hibával leállt |
| `interrupted` | Ctrl+C megszakítás történt |

A fázisok sikeres `result` mezői:

- 1–3.: `path` a fájl útvonala; a fordításnál `partial` jelzi a tesztrészletet.
- 4. és 6.: `url` a Videa-, illetve Reddit-link.
- 5.: `verified: true` és az embernek szóló `message`.

Hibánál `error.code` a kivétel típusa (pl. `RuntimeError`), `error.message`
a részletes hiba; sikeres URL-t ilyenkor nem ír a fázishoz. Az időpontok
budapesti ISO 8601 időpontok UTC-eltolással.

A `last_run` a legutóbbi indítás állapota: `id`, `status`, `active_stage`,
`requested_stages`, `started_at`, lezárás után `finished_at` és `exit_code`.
A `status: completed` csak az adott indításban kért fázisok sikerét jelenti;
`--check-videa` után például nem igazol Reddit-posztot.
A futás beállításait a `max_batches` és `safe` mezők jelzik.

Újraindításkor a kért fázisok előző eredményei törlődnek és `pending` állapotról
indulnak, a többi fázis utolsó ismert eredménye megmarad. A fázis `run_id`
mezője jelzi, melyik futás állította elő; `null`, ha még nincs kért futása.
A legutóbbi indítás friss eredményeinél ez egyezik a `last_run.id` értékével.
Hirtelen folyamatleállás vagy áramszünet után `running` maradhat; a fájl nem
helyettesíti a folyamatfelügyeletet. Egyszerre továbbra is egy feldolgozó fusson.
Sérült vagy ismeretlen verziójú összesítőnél a program leáll a külső műveletek
előtt, és nem írja felül a sérült fájlt. Mentési hibánál nem jelent sikeres futást.

Kiolvasás egy másik Python-programból:

```python
import json
from pathlib import Path

episode = 26
path = Path(f"/a/celmappa/Daha17_{episode}_status.json")
if path.is_file():
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["schema_version"] != 1:
        raise ValueError("Ismeretlen állapotverzió")
    post = data["stages"]["reddit_post"]
    if post["status"] == "completed":
        print("Már posztolva:", post["result"]["url"])
    # Ha csak a legutóbbi futás eredménye érdekel:
    fresh = post["run_id"] == data["last_run"]["id"]
```

## 4. fázis: Videa-feltöltés

A főprogram a külön [videa-uploader](https://github.com/L-Istvan/videa-uploader)
csomag nyilvános Python-függvényeit hívja:

```python
from videa_uploader import upload_video, attach_subtitle
```

A feltöltés és a feliratcsatolás megvalósítása, valamint ezek saját tesztjei
kizárólag a külön repóban vannak. Ebben a projektben a lépések sorrendje,
a beállítások átadása és az eredmények naplózása maradt.

A negyedik fázis előbb feltölti az eredeti MP4-et, majd külön „Magyar”
feliratként csatolja a harmadik fázis kész SRT-jét. A felirat nincs ráégetve.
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

## 5. fázis: Videa-ellenőrzés

A sikeres 4. fázis után automatikusan ellenőrzi a kiválasztott epizódot.
Az epizód saját `.videa.json` mentéséből azonosítja a videót, majd élőben
lekéri a nyilvános lejátszó adatait. Lejátszható videóforrás, megjelent
„Magyar” feliratsáv és letölthető, érvényes felirattartalom szükséges.
Csak ezek meglétekor írja ki és naplózza: `IGEN FEL VAN MÁR TÖLTVE`.
Hiánynál vagy hálózati hibánál az 5. fázis hibával áll le; nem ad sikeres választ.
Nincs automatikus várakozás: a feldolgozás befejezése után az ellenőrzés újraindítható.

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
`session` volume-ba, a fenti Videa-session importtal azonos módon. A konténerben
az útvonala `/session/reddit-session.json`, módja 600; a `REDDIT_SUBREDDIT`
a host `.env` fájljából érkezik. A posztolási bizonylatok `/data/reddit-state`
alatt maradnak meg a data volume-on. A Videa és Reddit munkamenet külön fájl.

```bash
docker compose run --rm daha17 python main.py --directory /data --episode 26 --check-videa --post-reddit
```

A Reddit Chromium-indításait a build külön ellenőrzött patch-csel sandboxosra
állítja (`docker/enable_reddit_sandbox.py`), az upstream projekt módosítása nélkül.
Eltérő indítási kódnál a build leáll, a patch felülvizsgálandó.
A meglévő konténeres sandbox-próba továbbra is szükséges.
Alapból rejtett böngésző fut. Ha a Reddit ezt HTTP 403-mal blokkolja,
a posztolás hibával leáll. A csomag látható böngészős módját a
`REDDIT_HEADLESS=false` kapcsolja, de ehhez kijelző vagy Xvfb szükséges;
a jelenlegi Daha17-image nem tartalmaz Xvfb-t. Ezt a módot a külön poszter
saját Docker-környezete támogatja. Az integrált image Reddit-hozzáférését
az adott VPS-en külön kell ellenőrizni.

### Állandó fájlnév másik projekt számára

Sikeres feltöltés és feliratcsatolás után a célmappában mindig ugyanaz a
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
a legfrissebb meglévő mentés, végül a csomag alapértelmezett helye. A videóhoz és a
felirathoz ugyanazt a munkamenetet adja át. A bejelentkezési fájlokat nem másolja.

A főprogram betölti a projekt `.env` fájlját, és az opcionális `VIDEA_EMAIL`,
`VIDEA_PASSWORD` értékeket kifejezetten átadja a feltöltőnek. A könyvtár önmagában
nem tölti be ennek a projektnek a beállításait. Valódi adatot ne írj a forráskódba.

### Mentések és önálló parancsok

A videó melletti meglévő `.videa.json` mentések használhatók maradnak. Kész
videót és azonos, már csatolt feliratot nem küld újra. Bizonytalan korábbi
kísérletnél leáll, és ellenőrzést kér; nem készít automatikusan másolatot.
A negyedik fázis eredménye és hibája továbbra is a `pipeline.log` fájlba kerül.

A csomag önálló parancsai is használhatók. Az első **valódi feltöltést végez**,
a második csak egy már feltöltött videóhoz csatolja az SRT-t:

```bash
videa-uploader upload sajat_tesztvideo.mp4 --title "Teszt" --subtitle magyar.srt
videa-uploader subtitle Daha17_25_1080p.mp4 Daha17_25_1080p.hu.srt --name "Magyar"
```

Ha a régi helyi munkamenetet használod, a parancs elé a fenti `--session` opciót
is add meg. A csomag frissítéséhez a `requirements.txt` Videa-hivatkozásában
rögzített commitot kell tudatosan frissíteni és az új függőséget telepíteni;
a Videa-repóba történő push önmagában nem módosítja a telepített verziót.

## Tesztek

```bash
.venv/bin/python -m unittest -v
```

A tesztek nem töltenek le videót az internetről. Az FFmpeg ellenőrzéséhez
egy rövid helyi tesztvideót állítanak elő; ez a teszt FFmpeg nélkül kimarad.

## Fájlok

- `main.py`: a három alaplépés és az opcionális Videa-feltöltés vezérlése, naplózás.
- `downloader.py`: ellenőrzések, Dailymotion FHD cím kinyerése, videóletöltés és hibakezelés.
- `downloadSubtitle.py`: a török SRT felirat közvetlen CDN-letöltése.
- `subtitleTranslation.py`: memóriába olvasás, 100 blokkonkénti API-fordítás és magyar SRT mentése.
- `series_memory.json`, `seriesMemory.py`: jóváhagyott sorozatháttér és ellenőrzött betöltése.
- `subtitleApi.py`: fordítási API-hívás, cache-beállítás és helyi válaszmentés.
- `translationStorage.py`: atomi mentés, lenyomatok és mérési napló.
- `test_translationPipeline.py`: fordítás, helyreállítás és költségmentes API-szimuláció tesztjei.
- `subtitleQuality.py`: időtartam, olvasási sebesség, sorhossz és kihagyások ellenőrzése.
- `test_subtitleQuality.py`: olvashatósági mérés és kihagyásjelentés tesztjei.
- `test_subtitleTranslation.py`: adagolás, fordítási válaszok és API-hibák tesztjei, fizetős hívás nélkül.
- `test_downloader.py`, `test_downloadSubtitle.py`: videó- és feliratletöltési tesztek.
- `test_main.py`: sorrend, leállás, naplózás és újraindítás hálózat nélkül.
- `requirements.txt`: Python-függőségek és a külön Videa-csomag rögzített GitHub-verziója.

## Rootless Docker a Debian 13 VPS-en

Minden parancsot `feralboss` felhasználóként, sudo nélkül, a projekt
könyvtárából futtass. Példa hely: `/home/feralboss/daha17`.
A host Debian 13, az image Python 3.12 / Debian Bookworm alapú.

### Felhasználó és tartós tárhely

Az image és a Compose is `1000:1000` felhasználót állít be. Rootless
Dockerben ez a hoston alárendelt UID/GID, nem a `feralboss` azonosítója.
Nem szabad egyszerűen a host UID-ját beírni vagy a hoston `chown 1000`-et
futtatni: az nem a konténer UID 1000 tulajdonosa.

Ezért bind mount helyett két Docker által kezelt named volume-ot
használunk (`data`, `session`). Az üres volume-ok az image megfelelő
könyvtárainak 1000:1000 tulajdonosát és 700 módját öröklik. A program
umaskja 077; a munkamenetfájl elvárt módja 600. A volume-ok frissítés és
konténertörlés után megmaradnak. A host `.env` továbbra is `feralboss`
tulajdonú, 600 módú; azt a Compose olvassa be, nem csatoljuk az image-be.

Korábbi bind mountos telepítésről az alábbi import szükséges; a régi
mappákból semmi sem kerül át automatikusan. A volume-neveket a Compose
projekt neve befolyásolja, ezért a projektkönyvtár nevét ne változtasd meg.

### Első telepítés és import

A kódot Gitből vagy SSH-n másold át. A `.env`, a munkamenet és az adatok
külön SSH-n kerüljenek át; Gitből és a Docker build kontextusából kizártak.
Ha még nincs `.env`:

```bash
umask 077
cp .env.example .env
chmod 600 .env
mkdir -p data session
chmod 700 data session
```

A `.env`-be helyben írd be az API-kulcsot. A helyi működő Videa-munkamenetet
`session/session.json` néven másold át, és állítsd 600 módúra. A `data/`
mappába kerüljenek a videók, SRT-k, checkpointok, jelentések és `.videa.json`
bizonylatok. Ezek csak importmappák; a konténer későbbi kimeneteit a
Docker-volume tárolja. A `VIDEA_SESSION_PATH` értéke a konténerben mindig
`/session/session.json`. A munkamenet írható, mert a feltöltő frissíti.

```bash
docker info --format '{{json .SecurityOptions}}'
docker compose config --quiet
docker compose build
```

A Docker információjában szerepeljen a rootless mód. Első import, még
nem futó alkalmazás mellett, nem root felhasználóval:

```bash
chmod 600 session/session.json
chmod -R u=rwX,go= data session
tar -C session -cf - . | docker compose run --rm -T --entrypoint tar daha17 --no-same-owner --no-same-permissions -xf - -C /session
tar -C data -cf - . | docker compose run --rm -T --entrypoint tar daha17 --no-same-owner --no-same-permissions -xf - -C /data
```

A parancsok tulajdonost nem őriznek meg, az importált fájlok UID/GID-je
1000:1000 lesz. A projektmappát és a benne lévő előkészített titkokat csak
`feralboss` érje el; ne importálj szimbolikus linket vagy nem megbízható archívumot.
Az import meglévő fájlokat felülírhat, ezért csak az első telepítéskor vagy
szándékos visszaállításkor használd, leállított feldolgozó mellett.

### Biztonsági próba és indítás

```bash
./docker/check.sh
```

A próba nem hív API-t és nem nyit külső weboldalt. Ellenőrzi a host `.env`
módját/tulajdonosát, a rootless Engine-et, a konténer UID/GID-jét, a
no-new-privileges, seccomp és nulla capability feltételeket, a két volume
írhatóságát és 700 módját, a munkamenet 600 módját, valamint a függőségeket.
A Chromiumot explicit sandboxszal indítja, a `chrome://sandbox` oldalon
ellenőrzi a namespace és seccomp-BPF sandboxot, és vizsgálja az indítási
argumentumokat. A teljes pipeline indítása előtt ugyanez a konténerpróba fut.

**A VPS-en sikeres sandbox-próba szükséges az éles indításhoz.** Ha a
kernel vagy egy külső biztonsági szabály blokkolja a szükséges namespace
műveletet, a program leáll. Nincs automatikus `--no-sandbox` visszaesés,
seccomp-kikapcsolás vagy capability-hozzáadás. Ilyen hiba esetén előbb
vizsgáljuk meg a VPS korlátozásait; ne lazítsd a beállításokat.

### Chromium-kompatibilis seccomp-profil

A `compose.yaml` a `docker/seccomp/chromium.json` fájlt tölti be. Teljes
profil, nem az alapértelmezésre futáskor ráillesztett részlet. A fájlnak a
Docker kliens gépén kell jelen lennie; nem szükséges beépíteni az image-be.

Alapja a Docker Engine **29.10.1** által használt
[`github.com/moby/profiles/seccomp v0.3.0`](https://github.com/moby/moby/blob/docker-v29.10.1/go.mod)
[hivatalos alapértelmezett profilja](https://github.com/moby/profiles/blob/seccomp/v0.3.0/seccomp/default.json).
Az eredeti bájtok a `docker/seccomp/docker-default.json` fájlban vannak,
SHA-256: `6416b47770785a41ac59073cdc77d9fe98517df2799dc83ef207e622de3053f6`.
A mellékelt `docker/seccomp/LICENSE` az upstream Apache-2.0 licence.

A namespace-szabály eltérése a `clone`, `setns`, `unshare` hívások
engedélyezése, a [Playwright Docker-ajánlása](https://playwright.dev/python/docs/docker)
szerint. Ez engedi a Chromium számára a saját sandbox namespace-einek
létrehozását és kezelését; nem ad a konténernek Linux capability-t.
Emellett külön szabály engedi a `chroot` hívást. A Docker eredeti profilja
csak `CAP_SYS_CHROOT` mellett engedélyezi, ezért a `cap_drop: ALL` mellett
a Chromium saját user namespace-én belül is seccomp-tiltásba ütközhet.
A [Chromium sandboxja](https://chromium.googlesource.com/chromium/src/+/lkgr/sandbox/linux/services/credentials.cc)
a `/proc/self/fdinfo/` könyvtárba végzett chroottal korlátozza a fájlrendszer
elérését. A kivétel nem ad a konténernek `CAP_SYS_CHROOT` capability-t,
és nem kerüli meg a kernel capability-ellenőrzését. A hagyományos seccomp
nem tudja az útvonal karakterláncát vizsgálni, ezért ez a hívásengedély
nem szűkíthető kizárólag erre az útvonalra.

A kivételek a konténer összes folyamatára vonatkoznak. A default-deny
`SCMP_ACT_ERRNO` (EPERM) és az összes többi upstream szabály megmarad,
beleértve a `clone3` ENOSYS kezelését capability nélküli futtatáskor.
A `mount`, `bpf` és a felsoroltakon kívüli privilegizált hívások nem kapnak
új engedélyt. A tesztek az eredeti profil lenyomatát és a pontosan erre a négy hívásra
korlátozott eltérést is ellenőrzik. Engine-frissítéskor ezt a vendorizált
alapot külön át kell vizsgálni: nem követi automatikusan a Docker új profilját.

A Dockerfile a `libatomic1` csomagot is explicit telepíti, így a Chromium
futásához szükséges könyvtár nem csak egy kézzel javított konténerben van meg.
A csomag közvetlen apt-függőségként az `autoremove` után is megmarad.

Csak a profil és a Compose megváltozásához nem kell image-et építeni,
de a `libatomic1` hozzáadásához igen.
A korábbi konténert azonban a feladat befejeződése után újra kell létrehozni:
a `docker restart` nem cseréli le az induláskor betöltött seccomp-szűrőt.
Az új konfiguráció ellenőrzése, az image építése és a tényleges sandbox-próba a VPS-en:

```bash
docker compose config --quiet
docker compose build
./docker/check.sh
```

A próba új konténert hoz létre, tehát már a Chromium-profilt használja.
Ha az `unshare` ezután is EPERM hibát ad, a namespace sandbox nem igazolható,
vagy a Chromium nem indul, a feldolgozás leáll. Ilyenkor a hiba kimenetét
kell megvizsgálni; a profil nem kapcsolja ki a seccompot, és nem változtat
AppArmor-, sysctl-, kernel- vagy daemonbeállítást. A `no-new-privileges`,
`cap_drop: ALL`, `privileged: false`, UID/GID 1000 és csak olvasható
fájlrendszer változatlan.

### Böngészőindítás és feldolgozás

A letöltő explicit sandboxos Chromiumot indít. A rögzített upstream
videa-uploader még nem ad át sandbox-paramétert, ezért az image építésekor
az ellenőrzött `docker/enable_uploader_sandbox.py` patch a feltöltő és a
login két konkrét indításához hozzáadja a `chromium_sandbox=True` és a
`channel="chromium"` paramétert. Ha a várt upstream forrás eltér, a build
leáll. Ez csak az image-ben telepített csomagot módosítja, a hostét nem.

Teljes feldolgozás a beállított 25. résszel:

```bash
docker compose run --rm daha17
```

Másik rész, SSH-bontás után is futó konténerrel (26 csak példa):

```bash
docker compose run -d --name daha17-job daha17 python main.py --directory /data --episode 26
docker logs -f daha17-job
docker inspect --format '{{.State.Status}} {{.State.ExitCode}}' daha17-job
```

Egyszerre csak egy feldolgozó fusson. A `docker logs -f` megszakítása nem
állítja le a feladatot. Befejezés után: `docker rm daha17-job`.
Hibánál a mentésekből ugyanazzal a paranccsal folytatható.
Kézi böngészős login nincs a headless konténerben: a VPS-en az átmásolt
munkamenet elfogadását az első feltöltésnél külön ellenőrizni kell.

### Mentés és eredmény kiolvasása

A volume-ok közvetlen hostelérése helyett nem root konténerrel exportálj.
A mentést leállított feldolgozó mellett készítsd:

```bash
umask 077
mkdir -p backups
chmod 700 backups
docker compose run --rm -T --entrypoint tar daha17 -cf - -C /data . > backups/data.tar
docker compose run --rm -T --entrypoint tar daha17 -cf - -C /session . > backups/session.tar
```

A session-mentés titkos adat; csak védett helyen tárold. A mentéskönyvtár
Gitből és az image-ből kizárt. A visszaállítás a fenti importhoz hasonló,
`--no-same-owner --no-same-permissions` kapcsolókkal történjen.
A Reddit számára a kész link külön kiolvasható:

```bash
docker compose run --rm -T --entrypoint cat daha17 /data/latest_upload.json
```

### Függőségek, naplók és korlátok

A Docker build a `requirements.lock` minden közvetlen és tranzitív Python
függőségét pontos verzióval telepíti. A videa-uploader teljes Git-commithoz
kötött; a Playwright telepíti a saját verziójához tartozó Chromiumot.
A lock a helyi, tesztelt környezet verzióit tartalmazza; az image Python 3.12
környezetében a build és a `pip check` ellenőrzi a kompatibilitást.
Az alapimage tagje és az apt-csomagok nem digest/snapshot alapján
rögzítettek, ezért a build nem bitre azonos reprodukció. A verziórögzítés
nem helyettesít sérülékenységi vizsgálatot vagy tudatos frissítést.

A Docker stdout/stderr naplója konténerenként legfeljebb 3 × 10 MB.
A `pipeline.log` és az epizódonkénti `.usage.jsonl` fájlok külön,
alkalmazáson belül forognak: 10 MiB célméret, aktív fájl és két mentés
(`.1`, `.2`). Egyetlen bejegyzés nagyobb lehet a célméretnél. A régi mérési
bejegyzések idővel kiesnek; tartós elszámoláshoz archiválj. A videók és
checkpointok nem törlődnek automatikusan, ezért ellenőrizd a tárhelyet.

Minden capability eldobva, privileged mód tiltva, no-new-privileges aktív.
Az image fájlrendszere csak olvasható; csak a két volume, a korlátozott
`/tmp` és a megosztott memória írható. Nincs publikált port, Docker-socket,
host IPC vagy seccomp-kikapcsolás. A szolgáltatás az alább leírt, Docker
alapú Chromium-profilt használja. Korlát: 4 GB RAM, 3 CPU, 512 folyamat,
1 GB tmpfs és 1 GB shm; a VPS-en a cgroup delegálását is ellenőrizni kell.

Frissítés előtt várd meg a feladat végét, frissítsd a forrásokat és szükség
szerint a lockot, majd `docker compose build` és `./docker/check.sh`.
A volume-okat és a mentéseket őrizd meg: **ne használd a `down -v` parancsot**.

Hivatkozások: [Docker rootless UID-leképezés](https://docs.docker.com/engine/security/rootless/uid-gid-mapping/),
[Playwright Docker és sandbox](https://playwright.dev/python/docs/docker).
