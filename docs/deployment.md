# Rootless Docker a Debian 13 VPS-en

Minden parancsot `feralboss` felhasználóként, sudo nélkül, a projekt
könyvtárából futtass. Példa hely: `/home/feralboss/daha17`.
A host Debian 13, az image Python 3.12 / Debian Bookworm alapú.

### IPv6-os feltöltési hálózat

A Compose külön `ipv6` nevű, IPv4-et és IPv6-ot is biztosító hálózatot használ.
A `data` és `session` volume neve és tartalma változatlan. A rootless Docker
külső hálózati rétegében külön engedélyezni kell az IPv6-ot; a Compose
`enable_ipv6` beállítása önmagában nem elég.
A rootless és a Compose-hálózat MTU-ja egyaránt 65520. A két virtuális hálózati
réteg eltérő MTU-ja IPv6-on TLS-elakadást okozhat; az összetartozó értékeket
együtt módosítsd, és új konténerben ellenőrizd az adatátvitelt.

Leállított feldolgozás és ütemező mellett, `feralboss` felhasználóként:

```bash
install -D -m 755 docker/rootless-ipv6.py "$HOME/.local/libexec/daha17-rootless-ipv6"
install -D -m 644 docker/rootless-ipv6.conf "$HOME/.config/systemd/user/docker.service.d/20-daha17-ipv6.conf"
systemctl --user daemon-reload
systemctl --user restart docker
docker compose config --quiet
./docker/check.sh
```

Ha már van `DOCKERD_ROOTLESS_ROOTLESSKIT_FLAGS` beállítás, a meglévő kapcsolókat
őrizd meg, és azokat egészítsd ki `--ipv6` értékkel. Újraindítás után az IPv6
útvonala néhány másodperc alatt jelenik meg. Az új hálózat létrehozásához és
használatához új konténert indíts; a már futó konténer hálózatát ne módosítsd.
A korábbi `default` hálózatot nem szükséges törölni.

Az ütemező visszaindítása előtt külön konténerben ellenőrizd a Videa IPv6-os
TLS-elérését és egy rövid adatátvitelt. Ezután a tényleges feltöltésnél is
ellenőrizni kell a választott távoli IP-címet és a haladást. Visszaállításhoz
a saját új drop-int távolítsd el vagy állítsd vissza, töltsd újra a systemd
konfigurációt, indítsd újra a felhasználói Dockert, és az előző Compose-verzióval
indíts új konténert. Az adatvolume-okat a visszaállításkor is őrizd meg.

A drop-in indítás után a saját rootless hálózati névtérben beállítja a `tap0`
`accept_ra=2` értékét is. A Docker IPv6-forwardingja mellett ez szükséges ahhoz,
hogy a routerhirdetésekből kapott cím és alapértelmezett útvonal megújuljon.
A segédprogram ellenőrzi a névtér és az UID-leképezés azonosságát; a host hálózati
sysctljét nem módosítja. Az indítási ellenőrzés helyi címre és útvonalra vár,
nem függ külső webhely elérhetőségétől.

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

A `.env`-be helyben írd be az API-kulcsot és a `REDDIT_SUBREDDIT` értékét. A helyi működő Videa-munkamenetet
`session/session.json` néven, a Reddit-munkamenetet
`session/reddit-session.json` néven másold át, mindkettőt 600 móddal. A `data/`
mappába kerüljenek a videók, SRT-k, checkpointok, jelentések, `.burn.json` és `.videa.json`
bizonylatok, epizódállapotok, `reddit-state/` és a meglévő `scheduler_state.json`.
Ezek csak importmappák; a konténer későbbi kimeneteit a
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
chmod 600 session/*.json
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
leáll. A Reddit-csomag indításait ugyanígy a `docker/enable_reddit_sandbox.py` állítja át.
A patchek csak az image-ben telepített csomagokat módosítják, a hostét nem.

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
függőségét pontos verzióval telepíti. A videa-uploader és a reddit-poster teljes Git-commithoz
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
host IPC vagy seccomp-kikapcsolás. A szolgáltatás a fent leírt, Docker
alapú Chromium-profilt használja. Korlát: 4 GB RAM, 3 CPU, 512 folyamat,
1 GB tmpfs és 1 GB shm; a VPS-en a cgroup delegálását is ellenőrizni kell.

Frissítés előtt várd meg a feladat végét, frissítsd a forrásokat és szükség
szerint a lockot, majd `docker compose build` és `./docker/check.sh`.
A volume-okat és a mentéseket őrizd meg: **ne használd a `down -v` parancsot**.

Hivatkozások: [Docker rootless UID-leképezés](https://docs.docker.com/engine/security/rootless/uid-gid-mapping/),
[Playwright Docker és sandbox](https://playwright.dev/python/docs/docker).

Heti automatikus indítás és naplózás: [ütemező](scheduler.md).
