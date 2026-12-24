# Lampyris

[English](README.md) · **Italiano**

[![Licenza: AGPL v3+](https://img.shields.io/badge/License-AGPL_v3%2B-blue.svg)](LICENSE)
![Linux](https://img.shields.io/badge/Linux-DDC%2FCI_%C2%B7_backlight-informational)
[![Internet](https://img.shields.io/badge/internet-no_access-brightgreen.svg)](#funzioni)

> *Lampyris* (latino): la lucciola. La sua luce si attenua e si riaccende piano:
> così fa lo schermo, che si abbassa quando non lo usi e torna normale appena riprendi.

Lampyris abbassa la luminosità dei monitor e dello schermo del portatile su Linux dopo un
periodo di inattività, e la riporta al valore di prima appena torni a usare il computer.
Uno schermo meno luminoso consuma meno e, sui pannelli OLED, usura meno i pixel; serve
anche come avviso che lo schermo sta per spegnersi. Funziona sia con i **monitor
esterni** (tramite **DDC/CI**) sia con lo **schermo integrato** del portatile (tramite la
retroilluminazione del kernel).

## Perché

Gli ambienti grafici che abbassano la luminosità prima di spegnere lo schermo lo fanno
tramite la retroilluminazione del kernel, che ha solo lo schermo integrato del portatile
(l'attenuazione di GNOME, per esempio, lascia com'è il monitor esterno). I monitor
esterni cambiano luminosità solo tramite DDC/CI. Lampyris abbassa allo stesso modo tutti
gli schermi collegati, esterni e integrati.

---

## Indice

- [Funzioni](#funzioni)
- [Requisiti](#requisiti)
- [Installazione](#installazione)
  - [Aggiornamento](#aggiornamento)
  - [Disinstallazione](#disinstallazione)
  - [Verifica](#verifica)
- [Uso](#uso)
- [GNOME](#gnome)
- [X11: XFCE, i3 e altri](#x11-xfce-i3-e-altri)
- [Wayland: sway, labwc, Hyprland e altri](#wayland-sway-labwc-hyprland-e-altri)
- [Impostazioni](#impostazioni)
- [Ambienti supportati](#ambienti-supportati)
- [Limiti noti](#limiti-noti)
- [Licenza ed esclusione di responsabilità](#licenza-ed-esclusione-di-responsabilità)

---

## Funzioni

- Luminosità hardware, non un filtro sull'immagine: DDC/CI (`ddcutil`) per i monitor
  esterni, retroilluminazione del kernel per lo schermo integrato.
- Due comandi, `lampyris dim` e `lampyris restore`, che qualunque programma capace di
  rilevare l'inattività può eseguire.
- `lampyris off` e `lampyris on` spengono e riaccendono l'abbassamento, in ogni
  ambiente.
- Su GNOME rileva da solo l'inattività e rispetta i programmi che la bloccano: niente
  abbassamento mentre è in riproduzione un video.
- Sugli ambienti X11 (XFCE, i3, Openbox e molti altri) `lampyris-xss-lock` rileva
  l'inattività tramite `xss-lock`; sui compositor Wayland (sway, labwc, Hyprland e molti
  altri) lo fa `lampyris-swayidle` tramite `swayidle`.
- Due impostazioni, da cambiare con `lampyris config`: la luminosità durante
  l'abbassamento (predefinita: 20 % del massimo di ogni schermo) e l'inattività prima di
  abbassare (predefinita: 300 secondi).
- La luminosità originale viene salvata in un file. Il watcher di GNOME,
  `lampyris-xss-lock` e `lampyris-swayidle` la ripristinano quando si fermano e, dopo un
  crash o una sessione finita con gli schermi abbassati, appena ripartono. Lo schermo
  integrato resta com'è se durante l'abbassamento ne hai cambiato a mano la luminosità.
- Nessun accesso a internet e nessun dato raccolto; non serve l'utente root.

## Requisiti

- Python 3.11 o successivo.
- Per i monitor esterni: `ddcutil` funzionante per il tuo utente (`ddcutil detect`
  mostra il monitor) e DDC/CI attivo nel menu del monitor (in alcuni modelli è spento di
  fabbrica).
- Per lo schermo integrato: un dispositivo in `/sys/class/backlight/` e systemd-logind,
  che permette di cambiarne la luminosità senza l'utente root.
- Per il watcher di GNOME: i binding Python di GObject (`python3-gi` su Debian).
- Per gli ambienti X11: `xss-lock` e `xset` (`xss-lock` e `x11-xserver-utils` su
  Debian).
- Per i compositor Wayland diversi da GNOME: `swayidle`.

## Installazione

Lampyris si installa solo per il tuo utente, come semplici file Python che puoi leggere:
l'utente root serve solo per i pacchetti di sistema.

1. Scopri il tuo ambiente grafico e il tipo di sessione:

   ```bash
   echo $XDG_CURRENT_DESKTOP $XDG_SESSION_TYPE
   ```

   Per esempio `GNOME wayland` oppure `XFCE x11`.

2. Installa i pacchetti che servono, con `ddcutil` per i monitor esterni e `curl` (per
   scaricare una release) oppure `git`:

   | Ambiente | Pacchetti (Debian) | Opzione di installazione |
   |---|---|---|
   | GNOME (il risultato contiene `GNOME`) | `python3-gi` | `--gnome` |
   | qualunque altro, su X11 | `xss-lock x11-xserver-utils` | `--xss-lock` |
   | qualunque altro, su Wayland | `swayidle` | `--swayidle` |

   Per esempio, su XFCE:

   ```bash
   sudo apt install curl ddcutil xss-lock x11-xserver-utils
   ```

   Dopo aver installato `ddcutil`, riavvia il computer, così il modulo `i2c-dev` viene
   caricato e il tuo utente può accedere ai monitor. Verifica con `ddcutil detect`.

3. Scarica Lampyris, in uno dei due modi.

   Da una release: una versione provata, con file che puoi verificare (vedi Verifica).
   Imposta `v` all'ultima versione della pagina
   [Releases](https://github.com/nidamanx/lampyris/releases):

   ```bash
   v=1.1.1
   curl -fLO https://github.com/nidamanx/lampyris/releases/download/v$v/lampyris-$v.tar.gz
   curl -fLO https://github.com/nidamanx/lampyris/releases/download/v$v/SHA256SUMS
   sha256sum -c SHA256SUMS
   tar -xzf lampyris-$v.tar.gz
   cd lampyris-$v
   ```

   Da git: il codice più recente del ramo principale, che cambia a ogni commit:

   ```bash
   git clone https://github.com/nidamanx/lampyris.git
   cd lampyris
   ```

4. Installalo con l'opzione del tuo ambiente:

   ```bash
   scripts/install.sh --xss-lock    # oppure --gnome, oppure --swayidle
   ```

   Tieni questa cartella: serve per disinstallare, e con git per aggiornare. Il codice
   va in `~/.local/lib/lampyris/` e `~/.local/bin/lampyris` è un breve programma di
   avvio che lo esegue.

5. Completa per il tuo ambiente:
   - GNOME: il servizio è già in esecuzione; disattiva l'attenuazione di GNOME (vedi
     GNOME).
   - X11: esci e rientra; da allora `lampyris-xss-lock` parte a ogni accesso (vedi X11).
   - Wayland: aggiungi `lampyris-swayidle` alla configurazione di avvio del compositor,
     poi esci e rientra (vedi Wayland).

6. Verifica con `lampyris --version`. Se il comando non viene trovato, `~/.local/bin`
   non è ancora nel tuo `PATH`: su Debian viene aggiunto all'accesso se la cartella
   esiste, quindi esci e rientra una volta.

Senza opzioni, `scripts/install.sh` installa solo il comando `lampyris`, per un tuo
programma che rileva l'inattività (vedi Ambienti supportati).

### Aggiornamento

Da una release: scarica ed estrai la nuova versione come al passo 3, poi nella sua
cartella esegui `scripts/install.sh`. La cartella della versione precedente si può
poi cancellare.

Da git: nella cartella clonata durante l'installazione (clonala di nuovo se non c'è
più):

```bash
git pull
scripts/install.sh
```

L'opzione non serve: l'installazione viene sostituita, e il servizio per GNOME,
`lampyris-xss-lock` o `lampyris-swayidle` installati in precedenza vengono aggiornati;
impostazioni e stato salvato restano. Il servizio per GNOME viene riavviato subito;
`lampyris-xss-lock` e `lampyris-swayidle` usano la nuova versione dal successivo
accesso.

### Disinstallazione

1. Nella cartella di una release o del clone (scaricala di nuovo se non c'è più):

   ```bash
   scripts/install.sh -u
   ```

   Toglie Lampyris, ferma e toglie il servizio per GNOME, e toglie `lampyris-xss-lock`
   con la sua voce di avvio automatico e `lampyris-swayidle`. Un `lampyris-xss-lock` o
   `lampyris-swayidle` già in esecuzione si ferma all'uscita dalla sessione.
2. Con `lampyris-swayidle`, togli la sua riga dalla configurazione del compositor; con
   `hypridle`, togli il listener di Lampyris da `hypridle.conf`.
3. Cancella le impostazioni e lo stato salvato:

   ```bash
   rm -rf ~/.config/lampyris ~/.local/state/lampyris
   ```

4. Su GNOME, se avevi disattivato l'attenuazione di GNOME, riattivala:

   ```bash
   gsettings reset org.gnome.settings-daemon.plugins.power idle-dim
   ```

5. Cancella la cartella della release o del clone, e i file scaricati.

### Verifica

Ogni release viene compilata da GitHub Actions dal codice sorgente del tag, con il file
`lampyris-X.Y.Z.tar.gz` e il suo checksum SHA-256 in `SHA256SUMS`.

- `sha256sum -c SHA256SUMS` (passo 3) controlla che il download sia completo e uguale
  al file pubblicato. Il checksum è anche nelle note di ogni release.
- L'attestazione di provenienza mostra che il file è stato creato dal workflow Release
  di questo repository. Serve la GitHub CLI 2.49 o successiva, con accesso effettuato
  (`gh auth login`):

  ```bash
  gh attestation verify lampyris-$v.tar.gz --repo nidamanx/lampyris
  ```

## Uso

```console
$ lampyris status
intel_backlight [backlight]: 2000/4882
BenQ EX240 (bus 11) [ddc]: 80/100
settings: dim to 20 % after 300 s (5 min) of inactivity
dimming: on
$ lampyris dim
intel_backlight: 2000 -> 976
BenQ EX240 (bus 11): 80 -> 20
$ lampyris restore
intel_backlight: 976 -> 2000
BenQ EX240 (bus 11): 20 -> 80
```

- `lampyris dim` salva la luminosità attuale di ogni schermo e la abbassa. Eseguirlo di
  nuovo non cambia niente e tiene i valori salvati.
- `lampyris restore` riporta la luminosità salvata. Se durante l'abbassamento hai
  cambiato a mano la luminosità dello schermo integrato, resta com'è; i monitor esterni
  tornano sempre alla luminosità salvata.
- `lampyris off` ferma l'abbassamento, qualunque programma esegua `lampyris dim`, fino
  a `lampyris on`, anche dopo un riavvio; gli schermi abbassati in quel momento vengono
  ripristinati subito. `lampyris dim` allora non cambia niente; `lampyris restore`
  funziona comunque.
- `lampyris status` mostra tutti gli schermi, i valori di `config.toml` (o quelli
  predefiniti) e se l'abbassamento è acceso; `lampyris status --json` dà le stesse
  informazioni per gli script.
- `lampyris config` mostra le impostazioni e le cambia (vedi Impostazioni).
- `lampyris --help` e `lampyris COMANDO --help` elencano le opzioni.

Codici di uscita: 0 fatto, 1 errore su almeno uno schermo (gli altri vengono gestiti),
2 uso errato, 3 nessuno schermo trovato (per `status`, solo se non resta nemmeno uno
schermo abbassato).

## GNOME

`lampyris watch --backend gnome` segue l'inattività di GNOME: esegue `dim` dopo il tempo
impostato senza attività e `restore` alla prima attività. Finché un'applicazione chiede
a GNOME di non considerare inattiva la sessione (per esempio un video in riproduzione)
non viene abbassato niente.

`scripts/install.sh --gnome` lo installa come servizio utente di systemd
`io.github.nidamanx.Lampyris.service` e lo avvia subito e a ogni accesso.

I suoi messaggi: `journalctl --user -u io.github.nidamanx.Lampyris.service`.

L'attenuazione di GNOME abbassa solo lo schermo integrato, a metà del ritardo dello
schermo nero. Disattivala, così gli schermi li abbassa solo Lampyris: Impostazioni →
Energia → Risparmio energetico → «Oscura lo schermo» (l'interruttore compare solo quando
GNOME controlla la luminosità dello schermo), oppure questo comando:

```bash
gsettings set org.gnome.settings-daemon.plugins.power idle-dim false
```

L'impostazione `delay` deve essere più breve del tempo dopo cui GNOME spegne lo schermo
(Impostazioni → Energia → Risparmio energetico → «Schermo nero automatico», «Ritardo»;
`gsettings get org.gnome.desktop.session idle-delay` lo mostra in secondi); altrimenti
il watcher scrive un avviso nei suoi messaggi.

## X11: XFCE, i3 e altri

Non ancora provato dall'autore: le segnalazioni, nelle issue di questo repository, sono
benvenute, sia che funzioni sia che no.

`lampyris-xss-lock` esegue `xss-lock`, che segue il salvaschermo di X: dopo `delay`
secondi senza attività esegue `lampyris dim`, e `lampyris restore` alla prima attività.
Esegue anche `lampyris restore` all'avvio, nel caso la sessione precedente sia finita
con gli schermi abbassati.

`scripts/install.sh --xss-lock` lo installa in `~/.local/bin/` e aggiunge
`~/.config/autostart/io.github.nidamanx.Lampyris.desktop`, che lo avvia a ogni accesso
negli ambienti che seguono lo standard XDG di avvio automatico, come XFCE (non su GNOME,
che ha il suo watcher). Con un window manager che non lo segue, come i3, avvialo dalla
sua configurazione, per esempio `exec --no-startup-id ~/.local/bin/lampyris-xss-lock`.
I suoi messaggi vanno dove la sessione scrive gli errori dei programmi, spesso
`~/.xsession-errors`.

- Imposta il timeout del salvaschermo di X a `delay` e ne spegne l'oscuramento
  (`xset s noblank`, `xset s noexpose`): il salvaschermo di X non cambia più lo
  schermo, e lo spegnimento dello schermo resta al DPMS (`xset dpms`) o al gestore
  dell'energia dell'ambiente grafico. I programmi di blocco dello schermo che contano dal
  salvaschermo di X, come light-locker, iniziano a contare da `delay`.
- xfce4-screensaver imposta il timeout del salvaschermo di X al proprio ritardo: se è in
  esecuzione, gli schermi vengono abbassati quando parte il salvaschermo.
- xfce4-power-manager sospende il salvaschermo di X in modalità presentazione e mentre
  un programma gli chiede di non considerare inattiva la sessione: in quei momenti
  neanche Lampyris abbassa la luminosità.
- xfce4-power-manager può anche abbassare da solo lo schermo integrato: disattivalo, in
  modo che solo Lampyris abbassi gli schermi (Gestore dell'energia → Schermo → Riduzione
  della luminosità → Riduci dopo: Mai, sia a batteria sia con l'alimentatore).
- Qui `delay` può valere al massimo 32767 secondi, il timeout più lungo del salvaschermo
  di X.

## Wayland: sway, labwc, Hyprland e altri

Non ancora provato dall'autore su un desktop reale: le segnalazioni, nelle issue di
questo repository, sono benvenute, sia che funzioni sia che no.

`lampyris-swayidle` esegue un proprio `swayidle`, che segue l'inattività del compositor
(il protocollo `ext-idle-notify`): dopo `delay` secondi senza attività esegue
`lampyris dim`, e `lampyris restore` alla prima attività e quando si ferma. Esegue anche
`lampyris restore` all'avvio, nel caso la sessione precedente sia finita con gli schermi
abbassati. Non legge il file di configurazione di `swayidle`: uno `swayidle` che usi già,
per il blocco dello schermo o per spegnere gli schermi, continua a funzionare come prima.

`scripts/install.sh --swayidle` lo installa in `~/.local/bin/`. Avvialo dalla
configurazione di avvio del compositor; per sway, aggiungi a `~/.config/sway/config`:

```
exec ~/.local/bin/lampyris-swayidle
```

- Mentre un programma chiede al compositor di non considerare inattiva la sessione (il
  protocollo Wayland idle-inhibit; in sway anche il comando `inhibit_idle`) non viene
  abbassato niente.
- Con `hypridle` al posto di `swayidle`, aggiungi un listener a `hypridle.conf`, con il
  percorso completo del programma di avvio, ed esegui `lampyris restore` una volta
  all'accesso:

  ```ini
  listener {
      timeout = 300
      on-timeout = /home/user/.local/bin/lampyris dim
      on-resume = /home/user/.local/bin/lampyris restore
  }
  ```

  Il tempo si imposta allora lì, non con `delay`.

## Impostazioni

Due impostazioni, da cambiare con `lampyris config`:

```console
$ lampyris config --delay 120 --level 30
saved to /home/user/.config/lampyris/config.toml: dim to 30 % after 120 s (2 min) of inactivity
lampyris: restarted io.github.nidamanx.Lampyris.service for the new delay
```

Senza opzioni mostra i valori attuali (`--json` per gli script). Scrive il file
facoltativo `~/.config/lampyris/config.toml`, che si può anche modificare a mano; il
comando riscrive tutto il file, quindi i commenti aggiunti a mano non restano:

```toml
# Lampyris settings, rewritten by `lampyris config`
delay = 300   # seconds of inactivity before dimming (1-86400)
level = 20    # brightness while dimmed, % of each screen's maximum (1-100)
```

- `delay`: secondi di inattività prima di abbassare (1–86400, un giorno). Il watcher di
  GNOME, `lampyris-xss-lock` e `lampyris-swayidle` lo leggono all'avvio.
  `lampyris config` riavvia il servizio per GNOME se è in esecuzione, come
  nell'esempio; quando non lo raggiunge, per esempio da una sessione SSH, stampa il
  comando da eseguire. Dopo una modifica a mano del file, esegui
  `systemctl --user restart io.github.nidamanx.Lampyris.service` su GNOME. Con
  `lampyris-xss-lock` e `lampyris-swayidle`, esci e rientra.
- `level`: luminosità durante l'abbassamento, in % del massimo di ogni schermo (1–100).
  Vale dal successivo abbassamento. Uno schermo già più scuro di questo livello resta
  com'è.
- Le opzioni hanno la precedenza sul file: `--level` di `dim` e `watch`, `--delay` di
  `watch`. Un valore sbagliato nel file viene segnalato e sostituito dal suo predefinito.

## Ambienti supportati

| Ambiente | Rilevamento dell'inattività | Provato |
|---|---|---|
| GNOME 48 su Wayland | integrato in Lampyris (`lampyris watch --backend gnome`) | Debian 13 |

Ambienti X11 con `lampyris-xss-lock` e compositor Wayland con `lampyris-swayidle`: non
ancora provati (vedi X11 e Wayland).

Negli altri ambienti, qualunque programma che esegue un comando dopo un tempo senza
attività e un altro alla ripresa dell'attività può eseguire `lampyris dim` e
`lampyris restore`. Lo spegnimento dello schermo resta all'ambiente grafico o a quel
programma.

## Limiti noti

- Provato solo su GNOME 48 su Wayland, con Debian 13; `lampyris-xss-lock` e
  `lampyris-swayidle` non ancora provati.
- Un monitor senza DDC/CI, o con DDC/CI spento nel suo menu, non viene abbassato:
  Lampyris cambia la luminosità hardware e non mette mai un filtro sull'immagine.
- Dopo un cambio di `delay`, `lampyris-xss-lock` e `lampyris-swayidle` lo usano dal
  successivo accesso (vedi Impostazioni).
- `ddcutil` può scrivere nel journal righe come `Device /dev/i2c-21 lacks R/W permissions`
  per bus che non sono monitor: sono innocue.

## Licenza ed esclusione di responsabilità

Copyright (C) 2026 Nicola Davide Mannarelli ([@nidamanx](https://github.com/nidamanx))

Questo programma è software libero: puoi redistribuirlo e/o modificarlo secondo i
termini della **GNU Affero General Public License** pubblicata dalla Free Software
Foundation, versione 3 o (a tua scelta) qualsiasi versione successiva
(`SPDX-License-Identifier: AGPL-3.0-or-later`). Vedi il file [LICENSE](LICENSE).

**Citazione.** Se usi questo programma, o parti del suo codice, nel tuo lavoro o in un
altro progetto, cita *Lampyris* di Nicola Davide Mannarelli con un link a questo
repository. Il pulsante **Cite this repository** di GitHub, generato da
[CITATION.cff](CITATION.cff), fornisce una citazione pronta.

**Esclusione di responsabilità.** Questo software è fornito «così com'è», senza garanzie
di alcun tipo, esplicite o implicite. In nessun caso l'autore è responsabile di danni o
altre conseguenze derivanti dall'uso o dall'uso improprio del software.
