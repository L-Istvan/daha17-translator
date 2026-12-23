# Heti automatikus indítás (`scheduler.py`)

A vezérlő **budapesti idő szerint szerda 08:00-kor** kezdi az aktuális rész
feldolgozását. A feltöltésig kétóránként indítja a teljes, 1–6. fázisos
folyamatot. A sikertelen kísérlet befejezésétől számolja a következő két órát,
folyamatban lévő munka mellé nem indít újabbat.

Ha a 4. fázis (`videa_upload`) `completed`, óránként már csak az 5–6. fázist
indítja (`--check-videa --post-reddit`). A sikeres feltöltés időpontjától
**48 óra** áll rendelkezésre az 5–6. fázis befejezésére. A határidőt a futó
feldolgozás közben is figyeli, és lejártakor leállítja a gyermekfolyamatot.
A meglévő mentésekből folytatás és a Reddit-csomag duplikálás elleni védelme
változatlanul működik.

Ha az 5. és 6. fázis is `completed`, az adott rész kész: többé nem próbálja
újra, a részszámot pontosan eggyel növeli, és a következő szerda 08:00-ig vár.
A siker időpontját követő első szerdát választja, tehát nincs visszamenőleges
heti felzárkóztatás. A következő teljes feldolgozás előtt újra ellenőrzi a
legújabb részt, és szükség esetén a már elérhető újabb epizódra ugrik.

Ha lejár a 48 óra, `stopped` állapotba kerül: kiírja a `scheduler.log` fájlba,
melyik fázis hiányzik és mi volt az utolsó hiba. Nem lépteti a részszámot,
és a következő héten sem kezdi újra magától. A vezérlő szolgáltatás ilyenkor
várakozva fut tovább, feldolgozást csak kézi `--resume` után enged. A feltöltés
előtti keresést a kétnapos korlát nem érinti; újabb epizód megjelenésekor
a következő teljes feldolgozás már azt célozza.

A tartós célmappában:

- `scheduler_state.json`: aktuális/következő rész, `status`, `next_run_at`,
  `upload_completed_at`, `deadline_at`, `last_error`, `last_cycle`; atomi JSON-mentés.
- `scheduler.log`: indítások, következő próbák, siker és a leállás pontos oka;
  ugyanúgy forog, mint a `pipeline.log`.
- `.scheduler.lock`: egyszerre egy vezérlő; `.pipeline.lock`: egyszerre egy
  tényleges pipeline ugyanabban a célmappában, kézi indításkor is. Foglalt zárnál
  a kilépési kód 75. A zárfájlt nem kell törölni: leálláskor a kernel elengedi.

A meglévő epizód-összesítő eredményeit ismeri: ha például a 25. rész 5–6.
fázisa már kész, azt nem posztolja újra, hanem a következő szerdára a 26. részt
ütemezi. A `--episode` az első rész száma, **csak az ütemezőállapot első
létrehozásakor számít**. Alapból az oldalról olvassa ki a legújabb részt.
Később a mentett célszámról indul, de teljes feldolgozás előtt előrelép az
annál újabb elérhető részre. A feltöltött videó ellenőrzése és Reddit-bizonylata
mindig az eredeti részhez marad kötve.
Az első heti kezdés az aktuális naptári hét szerdája; ha az már elmúlt,
indításkor rögtön ellenőriz, ha még előtte vagyunk, szerda reggelig vár.

### Indítás szerveren

A meglévő Videa- és Reddit-beállítások, session volume és adatmentések kellenek.
A `scheduler` Compose-szolgáltatás ugyanazt a korlátozott image-et, felhasználót,
sandbox-profilt és a két tartós volume-ot használja. A `--headed` kapcsoló miatt
Xvfb-n fut; nem kell grafikus asztal. Ez automatikus **valódi feltöltést,
fordítási API-hívást és Reddit-publikálást** engedélyez a megadott időrendben.

A VPS-en sikeres sandbox-próba után:

```bash
docker compose build daha17
./docker/check.sh
docker compose --profile scheduler up -d scheduler
docker compose logs -f scheduler
```

A vezérlő újraindul a Dockerrel (`unless-stopped`), a mentett állapotból folytat.
Az óránkénti/többórás időpontokat újraindítás nem nullázza, a 48 órás keret sem
indul újra. Ha a következő próba idején a gép nem futott, induláskor egyszer
pótolja az esedékes próbát; nem indít egymás után minden kimaradt kísérletet.

A Compose-parancsban nincs rögzített epizódszám: az alapérték a legújabb
elérhető rész. A `--episode` új állapot létrehozásakor kezdő célszámot adhat,
de az automatikus teljes feldolgozás újabb elérhető részre lép előre.
Korábbi rész kézi feldolgozásához a `main.py --episode N --allow-older` használható.
A sima `docker compose up -d` csak az ütemezőt indítja. A kézi `daha17`
szolgáltatás a `manual` profil mögött van, ezért alapindításkor nem indul el
második feldolgozóként. A kézi szolgáltatást mindig név szerint indítsd.

Állapot olvasása (nem indít feldolgozást):

```bash
docker compose run --rm -T --entrypoint python daha17 scheduler.py --directory /data --status
```

Leállítás, majd későbbi változatlan folytatás:

```bash
docker compose stop scheduler
docker compose --profile scheduler up -d scheduler
```

A határidő miatti `stopped` állapotot az újraindítás nem oldja fel. A hiba
javítása után explicit újraengedélyezés ugyanahhoz a részhez, új 48 órás kerettel
(ez azonnal indíthat valódi feldolgozást/publikálást):

```bash
docker compose stop scheduler
docker compose run --rm -T scheduler python scheduler.py --directory /data --headed --resume --once
docker compose --profile scheduler up -d scheduler
```

### Helyi futtatás vagy külső timer

```bash
python3 scheduler.py --episode 25 --directory . --headed
```

Folyamatos vezérlőként fut. A `--once` csak egyszer ellenőrzi az esedékességet,
majd kilép; külső timer például percenként hívhatja ugyanezzel a kapcsolóval.
Az ütemezőn belüli következő indítás, heti várakozás és határidő ettől még érvényes.
Kilépési kódok: 0 sikeres ellenőrzés, 1 vezérlőhiba, 2 határidő miatt `stopped`
állapot (`--once` esetén), 75 foglalt zár, 130 megszakítás. Ctrl+C vagy a
konténer szabályos leállítása a gyermekfolyamatot is leállítja; a folytatható
állapot megmarad. Áramszünet után is a tartós volume-ból folytat.
A vezérlő nem telepít hostszintű időzítést és nem kapcsol be magától szolgáltatást.
