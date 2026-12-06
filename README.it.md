# Lampyris

[English](README.md) · **Italiano**

[![Licenza: AGPL v3+](https://img.shields.io/badge/License-AGPL_v3%2B-blue.svg)](LICENSE)
![Linux](https://img.shields.io/badge/Linux-DDC%2FCI_%C2%B7_backlight-informational)

> *Lampyris* (latino): la lucciola. La sua luce si attenua e si riaccende piano:
> così fa lo schermo, che si abbassa quando non lo usi e torna normale appena riprendi.

Lampyris abbassa la luminosità degli schermi dopo un periodo di inattività, come avviso
prima che lo schermo si spenga, e la riporta al valore di prima appena torni a usare il
computer. Funziona sia con i **monitor esterni** (tramite **DDC/CI**) sia con lo **schermo
integrato** del portatile (tramite la retroilluminazione del kernel).

## Perché

Gli ambienti grafici abbassano la luminosità solo dello schermo del portatile, che ha una
retroilluminazione controllata dal kernel, e non tutti lo fanno.
I monitor esterni non hanno quella retroilluminazione: la loro luminosità si cambia solo
via DDC/CI, quindi il passaggio «abbassa prima di spegnere» su di loro non fa niente.
Lampyris tratta allo stesso modo tutti gli schermi collegati, in qualunque ambiente
grafico o window manager.

## Funzioni

- Luminosità hardware, non un filtro sull'immagine: DDC/CI (`ddcutil`) per i monitor
  esterni, retroilluminazione del kernel per lo schermo integrato.
- Comandi semplici, uguali in ogni ambiente grafico: `lampyris dim` e `lampyris restore`.
- Si collega ai programmi che rilevano l'inattività, come `xidlehook`, `xss-lock`,
  `swayidle`, `hypridle` e molti altri.
- Su GNOME funziona da solo e rispetta i programmi che bloccano l'inattività: niente
  abbassamento mentre guardi un video.
- Due impostazioni: quanto abbassare la luminosità (predefinito: al 50 % di quella
  attuale) e dopo quanto tempo di inattività (predefinito: 5 minuti). Imposta un'attesa
  più breve del tempo dopo cui lo schermo si spegne.
- La luminosità originale viene salvata e ripristinata anche dopo un'interruzione
  improvvisa.
- Nessun accesso a internet e nessun dato raccolto; non serve l'utente root.

## Requisiti

- Per i monitor esterni: `ddcutil` funzionante per il tuo utente (`ddcutil detect`
  mostra il monitor) e DDC/CI attivo nel menu del monitor (in alcuni modelli è spento di
  fabbrica).
- Per lo schermo integrato: un dispositivo in `/sys/class/backlight/` e systemd-logind,
  che permette di cambiarne la luminosità senza l'utente root.
- Python 3.11 o successivo.

## Ambienti supportati

Tranne su GNOME, dove ha un rilevamento integrato, Lampyris non rileva l'inattività da
solo: lo avvia un programma che la rileva. Lo spegnimento dello schermo resta all'ambiente
grafico o a quel programma.

| Ambiente | Rilevamento dell'inattività |
|---|---|
| GNOME (Wayland e X11) | integrato in Lampyris |
| XFCE e altri window manager X11 (i3, Openbox e molti altri) | `xidlehook` o `xss-lock` |
| Compositor wlroots (sway, labwc, river e molti altri) | `swayidle` |
| Hyprland | `hypridle` |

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
