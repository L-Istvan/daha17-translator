# Daha17

A kiválasztott Daha 17-rész letöltése, magyar felirat készítése, Videa-feltöltés
és opcionális Reddit-posztolás. Minden fázis ugyanahhoz az epizódhoz tartozik;
hibánál a folyamat megáll, újraindításkor a meglévő fájlokból és mentésekből folytat.

| Fázis | Feladat | Gépi azonosító |
|---|---|---|
| 1. | FHD-videó letöltése | `video_download` |
| 2. | Török felirat letöltése | `subtitle_download` |
| 3. | Magyar fordítás | `subtitle_translation` |
| 4. | Magyar felirat ráégetése és Videa-feltöltés | `videa_upload` |
| 5. | Élő videóforrás elérhetőségének ellenőrzése | `videa_check` |
| 6. | Visszaigazolt Reddit-poszt | `reddit_post` |

## Telepítés és beállítás

Python 3.10+, Git és libass/libx264 támogatású FFmpeg/ffprobe szükséges.
A felirat betűtípusa DejaVu Sans; a Docker-kép ezt is telepíti.
A parancsokat a projekt gyökeréből futtasd.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
umask 077
cp .env.example .env
chmod 600 .env
```

A `.env` fájlban töltsd ki az `OPENAI_API_KEY` és a Reddithez a
`REDDIT_SUBREDDIT` értékét (pl. `tesztecske`). Bejelentkezés helyi gépen:

```bash
videa-uploader login
reddit-poster login
```

Eltérő sessionfájlhoz a `VIDEA_SESSION_PATH` és `REDDIT_SESSION_PATH` használható.
A Daha17 a saját `.env` fájlját olvassa. A belépési fájlokat és a `.env`-et ne tedd Gitbe.

A [videa-uploader](https://github.com/L-Istvan/videa-uploader) és a
[reddit-poster](https://github.com/L-Istvan/reddit-poster) csomag GitHubról,
rögzített commitból települ; külön projektmappa a szerveren nem szükséges.

## Kézi futtatás

Epizódszám nélkül a Kanal D legújabb részét azonosítja induláskor.
A régi, már letöltött videó nem választhat ki másik részt. Korábbi epizódot
csak kifejezett `--episode N --allow-older` megadásával dolgoz fel. Azonosítási hibánál
nincs visszaesés rögzített régi epizódra.

```bash
# 1–5. fázis: teljes fordítás és Videa-feltöltés
python3 main.py

# 1–6. fázis, Reddit-publikálással
python3 main.py --post-reddit --headed

# Már feltöltött rész ellenőrzése, majd Reddit-publikálás
python3 main.py --episode 26 --check-videa --post-reddit --headed

# Csak élő Videa-ellenőrzés
python3 main.py --episode 26 --check-videa
```

A `--post-reddit` ténylegesen publikál. A cím, szöveg és link a kiválasztott
részből készül. A `--headed` helyben böngészőablakot nyit, Dockerben Xvfb-n fut;
azokon a gépeken használd, ahol a Reddit rejtett böngészővel nem működik.

A `--directory` már létező célmappát választ (alapból `.`), a `--safe` a teljes
videót és hangot FFmpeggel is ellenőrzi. Az alap CLI-beállítás a `main.py` elején
`max_batches = None` és `upload_to_videa = True`. Részleges tesztfordítást nem tölt fel.

A feltöltött fájl a `Daha17_<rész>_1080p.hu.mp4`, benne a ráégetett magyar
felirattal. Az eredeti MP4 megmarad. A ráégetés időigényes és további lemezhelyet
igényel; változatlan videó és felirat esetén újraindításkor kihagyja.
Külön feliratsávot nem csatol a Videán.

## Szerver: Docker

Rootless Dockerhez két tartós volume tartozik: `data` és `session`.
A `.env` mellett a mentett belépéseket is importálni kell:
`/session/session.json` (Videa) és `/session/reddit-session.json` (Reddit), 600 móddal.
Az első telepítés, adatimport és mentés parancsai: [szervertelepítés](docs/deployment.md).

```bash
docker compose build daha17
./docker/check.sh
```

A VPS-en sikeres sandbox-próba szükséges az éles indításhoz. A konténer
UID/GID-je `1000:1000`; a beállított sandboxot, seccomp-profilt és jogosultságokat őrizd meg.

Kézi ellenőrzés és publikálás a szerveren:

```bash
docker compose run --rm -T daha17 python main.py --directory /data --episode 26 --check-videa --post-reddit --headed
```

## Heti automatikus futtatás

A `scheduler.py` budapesti idő szerint működik:

- **Szerda 08:00:** elindul, feltöltésig kétóránként próbálkozik.
- **Sikeres 4. fázis után:** óránként csak az 5–6. fázist indítja.
- **Mindkettő `completed`:** következő szerda 08:00-kor a következő résszel folytatja.
- **Feltöltéstől számított 48 óra után:** befejezetlen 5–6. fázisnál megállítja a
  próbálkozást, és a `scheduler.log` fájlba írja az okot. Kézi folytatásig vár.

A sikertelen próbák befejezésétől számolja az időközt. A feltöltés előtti
keresésre nincs kétnapos korlát. Újraindítás után a mentett időpontokat használja;
fájlzár védi a párhuzamos feldolgozást.

```bash
# Automatikus feldolgozást és valódi publikálást engedélyez
docker compose --profile scheduler up -d scheduler
docker compose logs -f scheduler

# Leállítás
docker compose stop scheduler
```

Az első részt alapból a Kanal D legújabb epizódjából választja. Új teljes
feldolgozás előtt a mentett célszámnál újabb részt is ellenőrzi és előrelép rá.
A kész részt nem posztolja újra; a már feltöltött rész ellenőrzését az eredeti
részhez kötve fejezi be. Ha az első heti szerda 08:00 már elmúlt,
bekapcsoláskor rögtön ellenőriz.

Helyben: `python3 scheduler.py --directory . --headed`.
További kapcsolók, állapotolvasás és határidő utáni folytatás: [ütemező](docs/scheduler.md).

A sima `docker compose up -d` csak az ütemezőt indítja. A `daha17`
kézi szolgáltatás `manual` profilban van, és csak kifejezett
`docker compose run ... daha17 ...` vagy `--profile manual` használatával indul.
A `--episode` önmagában nem engedélyez régi részre teljes feldolgozást.

## Állapot és naplók

Minden a célmappában van, Dockerben `/data` alatt:

| Fájl/mappa | Tartalom |
|---|---|
| `Daha17_<rész>_status.json` | Mind a hat fázis állapota, eredménye és hibája |
| `scheduler_state.json` | Következő rész, indítás és a 48 órás határidő |
| `pipeline.log`, `scheduler.log` | Feldolgozási és ütemezési napló |
| `latest_upload.json` | Legutóbbi sikeres 4. fázis epizódja és Videa-linkje |
| `*.videa.json`, `reddit-state/` | Feltöltési és posztolási bizonylatok |
| `*.hu.mp4`, `*.hu.burn.json` | Ráégetett feliratos videó és az újrafelhasználást ellenőrző mentés |
| `*.hu.checkpoints/` | Folytatható fordítási adagok |

A fázisok állapotai: `pending`, `running`, `completed`, `failed`, `interrupted`.
A JSON `schema_version` értéke 1. A Reddit-link: `stages.reddit_post.result.url`,
ha a fázis `status` mezője `completed`. Részletek: [gépi állapot](docs/status.md).
A bizonylatokat és checkpointokat őrizd meg: ezek biztosítják a folytatást és az
ismételt beküldés elleni védelmet. Bizonytalan Reddit-beküldést kézzel ellenőrizz.

## Frissítés és tesztek

A külön feltöltő/poszter javítását annak saját repójában végezd. Az új commitot
itt a `requirements.txt` és `requirements.lock` fájlban is frissítsd, majd helyben
telepítsd újra a függőségeket, szerveren pedig építsd újra az image-et és futtasd a
sandbox-próbát. Az ütemezőt frissítéshez állítsd le; az adatvolume-okat őrizd meg.

```bash
python -m unittest discover
```

A tesztek nem hívnak fizetős API-t és nem publikálnak. A tényleges VPS-es
sandbox- és bejelentkezési próba külön szükséges.

További részletek: [fordítás](docs/translation.md), [Videa és Reddit](docs/publishing.md),
[szervertelepítés és mentés](docs/deployment.md). A volume-ok megőrzéséhez ne használd a `docker compose down -v` parancsot.
