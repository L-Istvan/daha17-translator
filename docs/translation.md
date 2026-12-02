# Magyar felirat fordítása

A `subtitleTranslation.py` memóriába tölti a török SRT-t, és 100 forrásblokkos
adagokat dolgoz fel. A `main.py` a fázisok sorrendjét és a közös leállási naplót kezeli.

A `main.py` jelenlegi beállítása `max_batches = None`, tehát teljes fordítást
készít. Teszteléshez korlátozható például `max_batches = 6` értékre; ekkor az első
600 forrásblokkot `Daha17_<rész>_1080p.hu.test600.srt` néven menti. Részleges
fordítás után a főprogram nem enged automatikus Videa-feltöltést. A Pythonból
hívott `run_pipeline()` alapértelmezése továbbra is 6 tesztadag és `upload=False`;
teljes futáshoz add át a `max_batches=None, upload=True` paramétereket.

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
