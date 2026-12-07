# Egységes, géppel olvasható állapot

Minden indítás a célmappában az adott epizód `Daha17_<rész>_status.json`
fájlját frissíti, például `Daha17_26_status.json`. Ez minden fázist egy helyen
mutat; a `pipeline.log` továbbra is időrendi napló. A JSON írása atomi, így a
másik program mindig teljes fájlt olvas. A fájl csak a funkció bevezetése után
futtatott lépések eredményeit mutatja, korábbi naplókból nem talál ki állapotot.
A meglévő `.videa.json` és `reddit-state` bizonylatok továbbra is szükségesek:
ezeket használja a pipeline a lépések kihagyásához és a duplikálás elleni védelemhez.
Az ütemező az összesítőből olvassa ki a fázisok sikerét és a feltöltés időpontját.

A `schema_version` jelenleg `1`, az `episode` a rész száma. A `stages` állandó
kulcsai (ezeket használd a magyar naplószöveg feldolgozása helyett):

| Kulcs | Fázis |
|---|---|
| `video_download` | Videó letöltése |
| `subtitle_download` | Török felirat |
| `subtitle_translation` | Magyar fordítás |
| `videa_upload` | Magyar felirat ráégetése és Videa-feltöltés |
| `videa_check` | Élő videóforrás ellenőrzése |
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
- 5.: `verified: true`, `scope: "video"` és az embernek szóló `message`.
  A siker a videóforrás elérhetőségét jelenti; a lejátszó feliratsávját nem vizsgálja.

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
