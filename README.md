<p align="center">
  <img src="https://raw.githubusercontent.com/Sythos/Classeviva-Dashboard/main/docs/banner.jpg" width="800" alt="CVV Dashboard: il registro ClasseViva dentro Home Assistant">
</p>

# CVV Dashboard

[![Disponibile nel Marketplace di Home Assistant](https://img.shields.io/badge/Home%20Assistant-Marketplace-41BDF5.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Sythos&repository=Classeviva-Dashboard&category=integration)
[![Versione](https://img.shields.io/github/v/release/Sythos/Classeviva-Dashboard?label=versione&style=flat)](https://github.com/Sythos/Classeviva-Dashboard/releases)
[![Validation](https://github.com/Sythos/Classeviva-Dashboard/actions/workflows/validate.yml/badge.svg?branch=main&event=schedule)](https://github.com/Sythos/Classeviva-Dashboard/actions/workflows/validate.yml)

[Guida utente in inglese](https://sythos.github.io/Classeviva-Dashboard/en/) · [Guida utente in italiano](https://sythos.github.io/Classeviva-Dashboard/it/)

Integrazione per **Home Assistant** che porta il registro elettronico **ClasseViva**
(Gruppo Spaggiari) in una dashboard completa: medie, voti, bacheca, agenda, annotazioni,
scrutini e compiti, più i calendari integrati in Home Assistant.

> Progetto indipendente, non affiliato né supportato da Gruppo Spaggiari.
> Accede solo ai dati del proprio account, come farebbe l'app ufficiale.

## Cos'è la Dashboard

CVV Dashboard raccoglie in un'unica **card Lovelace** tutto ciò che il registro mostra su
più pagine. La card trova da sola le entità dell'integrazione: non serve indicare nessun
`entity_id`.

| Scheda | Contenuto |
|---|---|
| **Medie** | Media generale in un grafico con quadrimestri |
| **Voti** | Cerchio con la media generale, barra per materia, ultimi voti; clic sulla materia per il dettaglio |
| **Bacheca** | Comunicazioni con testo e allegati, filtro "solo da leggere"; il testo HTML è mostrato formattato (link in una nuova scheda, senza script) |
| **Agenda** | Eventi, compiti e annotazioni raggruppati per giorno |
| **Annotazioni** | Annotazioni dei docenti e note disciplinari |
| **Scrutini** | Pagelle e pagellini pubblicati, scaricabili |
| **Compiti** | Compiti assegnati, raggruppati per giorno |
| **Assenze e Ritardi** | Assenze, ritardi e uscite dell'anno, dalla più recente; verde se giustificate, rosso se da giustificare, **Stato non confermato** se il registro non lo indica in modo chiaro (in sola lettura) |
| **Colloqui** | Slot di ricevimento dei docenti per oggi e i 27 giorni dopo, in sola lettura (account genitore). Un colloquio prenotato mostra lo stato **Prenotato**; aprendo la riga compaiono i dettagli che il registro restituisce (docente, materia, data, orario, luogo, modalità). Link della riunione e messaggi compaiono solo se il registro li restituisce. Se la lettura non riesce, le righe salvate restano visibili con un messaggio e sono segnate come non aggiornate. |

Il colore va in modo continuo dal rosso al verde in base al voto, con animazioni di
ingresso e un layout che si adatta alla larghezza della card. Quando la card è larga da
301 a 460 px, le schede mostrano le icone e solo la scheda attiva mostra anche il nome.
A 300 px e meno le schede mostrano le sole icone.
Da tastiera, le frecce sinistra e destra, Home e Fine cambiano scheda. Gli screen reader
leggono il nome della scheda a ogni larghezza.

## Novità dall'inizio

- **0.1.0, la prima versione.** Integrazione e card in un solo pacchetto HACS: medie, voti, bacheca,
  agenda, annotazioni, scrutini e compiti. Quattro calendari per studente in Home Assistant, servizi per
  aggiornare i dati e leggere le comunicazioni, allegati con link firmati e una pagina a schermo intero
  per il menu laterale.
- **0.2.x, il selettore dell'anno scolastico.** Un menu a tendina nella card cambia anno: *Automatico*
  segue l'anno in corso (il nuovo anno parte il 1° settembre) e la scelta resta nel browser. Gli anni
  passati si scaricano al momento, senza un secondo login e senza aggiungere l'account più volte.
- **0.3.0, password e anno senza ricreare niente.** Se la password cambia, Home Assistant chiede quella
  nuova (riautenticazione). Le opzioni cambiano password e anno di uno studente e le entità mantengono gli
  stessi id.
- **0.4.0, voce automatica nel menu laterale.** Un interruttore nelle opzioni aggiunge la pagina CVV
  Dashboard al menu, senza toccare `configuration.yaml` e senza riavviare. Immagini del brand più leggere.
- **0.4.1, niente più "Errore di configurazione" all'avvio.** La card si registra appena parte Home
  Assistant, prima che l'integrazione scarichi i dati: una pagina aperta in quel momento non perde più le card.
- **0.4.2, bacheca.** Una comunicazione aperta perde l'etichetta "Da leggere" e resta nell'elenco dei
  "solo da leggere" finché non cambi vista, così fai in tempo a leggerla.
- **0.4.3, primo caricamento.** La card non mostra più "Errore di configurazione" se la pagina le passa i dati
  di Home Assistant troppo presto o in parte.
- **0.4.4, agenda.** L'agenda mostra gli eventi da oggi in poi, in ordine di data e di ora. Le date passate sono nascoste.
- **0.4.5, avviso di aggiornamento.** Un "!" giallo accanto al nome dello studente indica un aggiornamento HACS di questa integrazione. Lo vede solo un amministratore.
- **0.4.6, assenze e colloqui.** Schede in sola lettura mostrano assenze, ritardi e uscite. L'ultima scheda mostra slot e colloqui prenotati per oggi e i 27 giorni successivi. I colloqui prenotati mostrano solo lo stato **Prenotato**, senza dettagli; per consultarli, apri il sito o l'app ufficiale ClasseViva. La card riduce lo spazio tra le schede.
- **0.4.7, avviso di aggiornamento.** L'avviso apre la pagina Aggiornamenti di Home Assistant per un utente autorizzato. Home Assistant gestisce l'accesso e l'installazione. L'archivio della release contiene solo l'integrazione.
- **0.4.8, compiti.** La vista Compiti mostra i compiti del portale famiglia, da oggi in poi, in ordine di scadenza. La card si aggiorna quando i compiti cambiano.
- **0.4.9, voti, colloqui e anno.** Gli ultimi voti sono in una colonna con la materia. I colloqui liberi mostrano la materia e aprono la pagina ufficiale. Il filtro Automatico usa lo stesso anno scolastico dei dati. L'agenda segnala un errore del portale.
- **0.4.10, lezioni.** Un nuovo sensore e un nuovo calendario mostrano le lezioni degli ultimi 7 giorni: materia, ora, docente e argomento.
- **0.4.11, colloqui.** La vista Colloqui non dà errore se le righe dei colloqui prenotati hanno una forma sconosciuta. Ogni colloquio prenotato mostra solo lo stato **Prenotato**.
- **0.4.12, colloqui.** Un colloquio prenotato si apre e mostra docente, materia, data, orario, luogo e modalità. Il link della riunione compare solo quando apri la riga. Il conteggio dei prenotati include solo i colloqui dei prossimi 28 giorni.
- **0.4.13, colloqui.** Un colloquio prenotato è una riga completa nella vista Colloqui: data, orario, docente e materia. Lo stato **Prenotato** è in verde, in grassetto, a destra della riga.
- **0.4.14, colloqui.** Una riga di colloquio prenotato mostra i messaggi del docente e del genitore, solo quando la apri. La modalità del colloquio usa una sola regola. Un valore sconosciuto resta sconosciuto.
- **0.4.15, colloqui.** Un colloquio prenotato mostra l'orario del suo slot, non quello della fascia. Ogni slot libero è una riga. Le righe dei colloqui prenotati non vengono mai tagliate dal limite.
- **0.4.16, permessi e bacheca.** Download e servizi controllano il permesso di lettura dell'utente per lo studente scelto. La card distingue esattamente i nomi degli studenti. La lettura di una comunicazione usa il server corrente se l'anno è passato e non segna come letta una comunicazione se la lettura fallisce.
- **0.4.17, colloqui.** Un colloquio prenotato ha un ID proprio e le righe ripetute dello stesso colloquio sono rimosse. Docenti diversi restano distinti anche se manca l'ID del docente. Il conteggio dei prenotati segue le righe mostrate.
- **0.4.18, annotazioni.** Il pulsante **da leggere** scarica una nota non letta e registra la presa visione su ClasseViva. La richiesta usa una rotta non ufficiale, non ancora verificata su un account famiglia reale. Il manifest dichiara la categoria `productivity_information`.
- **0.4.19, server e anno.** Nella configurazione e nelle opzioni puoi scegliere il server `web.spaggiari.eu` o `web.spaggiari.sm`. Il server `.sm` non è ancora verificato con un account reale. Un anno corrente senza voti non mostra più i dati dell'anno precedente. Una risposta di accesso inattesa mostra un errore di connessione o di autenticazione.
- **0.4.20, voti.** L'elenco "Ultimi voti" mostra la data di registrazione dopo il nome della materia, nel formato `[Registrato il: gg/mm/aaaa]`. Se la data manca o non è valida, mostra `[Registrazione precedente]`.
- **0.4.21, voti.** L'elenco "Ultimi voti" mostra la data in cui l'integrazione legge per la prima volta un voto, nel formato `[Voto ricevuto il: gg/mm/aaaa]`. Se la data manca, il testo non compare. Non è la data di ClasseViva.
- **0.4.22, correzioni.** La card mantiene i dati completi quando scegli un sensore e chiede al server l'anno scolastico configurato. Un errore sulle assenze non mostra più un elenco vuoto: la card tiene l'ultimo elenco valido e avvisa. I pulsanti "Carica testi" e "Aggiorna" della bacheca agiscono solo sullo studente e sull'anno scelti. I download delle pagelle usano un riferimento stabile e tipi di contenuto sicuri.
- **0.4.23, Marketplace e dati conservati.** Serve Home Assistant 2026.11.0 o successivo. L'avviso giallo di aggiornamento legge il Marketplace di Home Assistant. Lo stato `conservato` indica dati di una lettura precedente e `errore` indica una lettura non riuscita o incompleta senza dati precedenti (le righe presenti possono essere incomplete): controlla le automazioni che leggono questi stati. La versione corregge anche voti e medie, bacheca, agenda, compiti, colloqui e scelta dell'anno scolastico.
- **0.4.24, avvisi e correzioni.** Con lo stato `conservato` la card mostra un messaggio informativo neutro. Le viste Bacheca, Note, Scrutini e Assenze mostrano l'avviso `errore` con il colore di avviso. Nelle medie un voto numerico conta solo da 0 a 10. La versione corregge anche agenda, compiti, bacheca, colloqui, accesso, riconoscimento dei sensori e aggiornamento della card.
- **0.4.25, agenda e compiti.** L'integrazione legge l'agenda dalla nuova interfaccia del portale ClasseViva. Una lettura riuscita non mostra più l'avviso di dati incompleti. La vista, il sensore e il calendario Agenda mostrano anche i compiti del portale famiglia.
- **0.4.26, studenti, server e card.** Il pannello mostra due studenti con lo stesso nome. Il server `.eu` o `.sm` fa parte dell'identità dell'account: se cambi server in **Configura**, l'integrazione crea nuove entità e uno storico voti separato. L'anno scolastico cambia alla mezzanotte del 1º settembre, nel fuso orario di Home Assistant. La versione corregge anche l'aggiornamento dei dati nella card e rende le schede accessibili da tastiera e lettore di schermo.

Il dettaglio di ogni versione, in inglese, è nel [changelog](CHANGELOG.md).

## Requisiti

> **Requisito di accesso:** CVV Dashboard usa l'accesso standard a ClasseViva con nome utente e password. Funziona solo se l'istituto consente questo metodo e non impone l'accesso tramite SPID o CIE.

- Home Assistant 2026.11.0 o successivo.
- Un account ClasseViva (genitore o studente) con nome utente e password.

Il **Marketplace** integrato in Home Assistant è il metodo di installazione consigliato, ma non
serve per far funzionare l'integrazione: puoi anche installarla a mano.

## Installazione

### Marketplace

CVV Dashboard è nel catalogo standard del Marketplace. Non devi installare HACS come
integrazione separata: la vecchia pagina di configurazione di HACS non è più un passaggio richiesto.

1. Apri **Impostazioni → Marketplace**, leggi l'avvertenza e accettala.
2. Cerca **CVV Dashboard**, installalo e riavvia Home Assistant.
3. *Impostazioni → Dispositivi e servizi → Aggiungi integrazione → CVV Dashboard*.

Se arrivi da HACS, Home Assistant sposta i repository installati nel Marketplace. Crea un
backup prima di aggiornare Home Assistant.

In alternativa, clicca il pulsante per aprire CVV Dashboard nel tuo Marketplace:

[![Apri il repository nel Marketplace su My Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Sythos&repository=Classeviva-Dashboard&category=integration)

La card Lovelace è inclusa nell'integrazione e viene caricata da sola: non serve
registrare nessuna risorsa.

### Manuale (facoltativo)

Copia `custom_components/cvv_dashboard/` in `<config>/custom_components/`, riavvia
Home Assistant e aggiungi l'integrazione come al punto 3.

## Configurazione

| Campo | Descrizione |
|---|---|
| Username | email o codice utente del registro |
| Password | password del registro (salvata solo in Home Assistant) |
| Seleziona Anno | `Ultimo` (impostazione dell'integrazione) usa l'ultimo anno elencato da ClasseViva per l'account e controlla i voti per capire se è iniziato (usa l'anno precedente solo se la richiesta dei voti viene rifiutata, ad esempio errore 422), oppure un anno preciso. È distinto dalla voce `Automatico` della card |
| Server | `web.spaggiari.eu` (predefinito) oppure `web.spaggiari.sm` per una scuola di San Marino. Il server `.sm` non è ancora stato provato con un account reale. Si può cambiare in *Configura* |

Ogni configurazione usa **un solo server**. Non legge insieme i dati dei portali `.eu` e `.sm`.
Il server scelto rende disponibili solo i dati di quel portale, non quelli di un altro server.
La scelta non cambia da sola in base allo studente e i portali non si uniscono.
Se i figli usano portali diversi, aggiungi l'integrazione una volta per ogni portale, con l'account
di quel portale, e scegli il server giusto in ogni configurazione.

L'anno accetta i formati `25/26`, `2025/2026` o `25`, sempre interpretato come anno di
**inizio**. L'anno scolastico va dal 1° settembre al 31 agosto.

Per guardare gli anni passati nella card **non serve** aggiungere l'account più volte: vedi
[Cambiare anno scolastico](#cambiare-anno-scolastico). Aggiungere lo stesso account su un
anno preciso resta utile solo se vuoi sensori e calendari separati per quell'anno (ogni
istanza crea un dispositivo distinto).

### Accesso al registro e token

- L'integrazione fa il login da sola con utente e password salvati e ottiene un **token di accesso**,
  che il registro fa durare circa 90 minuti.
- Quando il token **scade** (o il registro lo rifiuta) l'integrazione lo **rigenera da sola**, rifacendo
  il login: non devi fare niente e non devi mai inserire un token. I dati si aggiornano ogni 30 minuti.
- Il token resta solo in memoria. In Home Assistant si salvano soltanto utente e password.
- Se la password è cambiata sul registro, il login non riesce più: parte la riautenticazione descritta qui sotto.
- A volte il registro risponde 422 al login anche con la password giusta. Durante gli **aggiornamenti dei dati**
  (quello al caricamento dell'istanza, quelli periodici e quelli richiesti con `cvv_dashboard.aggiorna` o con
  il pulsante **Aggiorna** della vista Bacheca) l'integrazione riprova e chiede la password al primo
  aggiornamento in cui il 422 dura da almeno 3 ore.
- Il primo 422 avvia la tolleranza di 3 ore. Finché è attiva, passano almeno 25 minuti tra un 422 e il login
  automatico successivo, anche nei tentativi di avvio di Home Assistant: tanti login ravvicinati possono far
  bloccare l'indirizzo IP.
- Scadute le 3 ore, l'aggiornamento successivo può tentare il login anche prima di 25 minuti dall'ultimo 422.
  Se il registro risponde ancora 422, l'integrazione chiede la password.
- La pausa ferma anche i login dei servizi della bacheca, dei download degli allegati e del portale web: queste
  azioni danno un errore. Scadute le 3 ore, aspettano comunque 25 minuti dopo un 422.
- Le 3 ore **non valgono nei moduli** che controllano l'account (aggiunta dell'integrazione,
  *Riautenticazione* e *Configura* quando cambi password, anno o server): qui un 422 dà subito l'errore
  *Credenziali errate o account bloccato*. Un solo 422 in un modulo non dimostra che la password sia sbagliata.
- Il conteggio delle 3 ore e la pausa di 25 minuti sono separati per ogni istanza configurata e restano solo
  in memoria. Un riavvio di Home Assistant o la ricarica di un'istanza caricata li azzera: il 422 successivo
  li fa ripartire.

### Cambiare password, anno o server

- **Password cambiata sul registro:** quando il registro rifiuta la password salvata, Home Assistant
  mostra una notifica *Riautenticazione*. Inserisci la password nuova: l'integrazione la prova,
  verifica che l'account sia lo stesso studente e la salva, senza ricreare niente.
- **Cambiare password, anno o server di un'istanza esistente:** *Impostazioni → Dispositivi e servizi →
  CVV Dashboard → Configura*. Lascia la password vuota per tenere quella attuale. Cambiando solo l'anno,
  entità e dispositivo mantengono gli stessi id, quindi dashboard e automazioni continuano a funzionare.
- **Cambiando server** l'integrazione crea entità nuove e uno storico separato delle date di prima lettura:
  niente dimostra che i due portali abbiano lo stesso account. Le entità vecchie restano senza dati.
  Eliminale, poi controlla gli id usati da dashboard e automazioni.
- La password viene provata sul server scelto prima di essere salvata. L'integrazione rifiuta un account
  di un altro studente e un anno già usato da un'altra istanza.

Per tutti i passi di installazione e configurazione, leggi la [guida utente](https://sythos.github.io/Classeviva-Dashboard/it/).

## Configurabilità della card

```yaml
type: custom:cvv-dashboard-card
```

Opzioni comuni:

| Opzione | Valori | Default |
|---|---|---|
| `vista` | `medie`, `voti`, `bacheca`, `agenda`, `note`, `scrutini`, `compiti`, `assenze`, `colloqui`, `combo` | `combo` |
| `account` | parte studente dell'entity_id, se hai più studenti; la card usa solo i sensori con esattamente questa parte. Se due studenti hanno lo stesso nome, usa l'ID del dispositivo | — |
| `anno_scolastico` | anno configurato, ad esempio `"26/27"` | `Automatico` (anno di oggi se nel menu, altrimenti il più recente); con `selettore_anno: false`, l'ultimo anno dei sensori Voti |
| `titolo` | testo dell'intestazione (`""` per nasconderla) | nome dello studente |
| `animazioni` | `true` / `false` | `true` |
| `selettore_anno` | `true` / `false`: mostra il menu per cambiare anno | `true` |
| `versione` | `true` mostra la versione della card in fondo | `false` |

### Cambiare anno scolastico

In alto a destra la card mostra un **menu a tendina con l'anno scolastico**:

- Il menu compare quando ha più di un anno.
- Con un solo anno compare solo se `anno_scolastico` imposta un anno diverso e il browser non ha
  una scelta salvata: offre **Automatico**, l'unico anno e l'anno diverso. Altrimenti la card
  scrive solo l'anno dei dati.
- Se ClasseViva non restituisce alcun anno, il menu ha solo gli anni dei sensori Voti. Se anche
  i sensori non hanno un anno, il menu non compare: senza `anno_scolastico` la card mostra i
  dati senza anno, con `anno_scolastico` mostra un messaggio.

- **Automatico** è una scelta del menu della card (distinta da **Ultimo**, che è l'impostazione
  dell'integrazione). Seleziona l'anno scolastico che comprende la data di oggi: il nuovo anno
  parte il **1° settembre**, fino al 31 agosto vale quello iniziato il settembre precedente. Se
  quell'anno non è presente nel menu si usa il più recente. La card non esamina i dati per
  questa scelta, quindi all'inizio di un nuovo anno **Automatico** e **Ultimo** possono mostrare
  anni diversi.
- Gli anni supportati sono quelli che il registro elenca per lo studente, più quello che
  precede il più recente. Il menu, il caricamento al momento, la configurazione e le opzioni
  usano la stessa regola. Il menu mostra anche gli anni delle istanze già configurate.
- La scelta resta nel browser ed è separata per ogni studente, anche nella pagina del menu
  laterale. Se l'anno salvato non è disponibile per lo studente, la card usa **Automatico**,
  anche quando è impostato `anno_scolastico`. Con un solo anno il menu quindi sparisce.
  Il browser conserva il valore salvato e la card lo ricontrolla quando ricarichi la pagina.
- Un anno che non ha un'istanza viene scaricato **al momento**, riusando il login già
  attivo, e tenuto in cache per 30 minuti: non servono altri accessi al registro. Il
  primo caricamento di un anno passato può richiedere qualche secondo. Non serve un sensore Voti
  di quell'anno: la card chiede l'anno all'integrazione tramite la
  connessione WebSocket di Home Assistant e usa un sensore Voti dello studente per riconoscere
  l'account.
- `anno_scolastico` nella configurazione è l'anno di partenza e non disattiva il menu: la
  scelta fatta nel menu, anche **Automatico**, ha la precedenza.
- Con `selettore_anno: false` il menu sparisce, la scelta salvata non conta e vale solo
  `anno_scolastico`. Senza `anno_scolastico` la card usa l'ultimo anno dei sensori Voti, che
  può essere diverso da quello della data di oggi.
- Se la card non può usare l'anno fisso, mostra un messaggio e non i dati di un altro anno.

```yaml
type: custom:cvv-dashboard-card
account: anna
anno_scolastico: "25/26"   # anno di partenza, poi si cambia dal menu
```

Solo per `vista: medie`:

| Opzione | Valori | Default |
|---|---|---|
| `layout` | `auto`, `verticale`, `orizzontale` | `auto` |
| `dimensione` | diametro del cerchio in px | `170` |
| `periodi` | `true` / `false`, linee dei quadrimestri | `true` |

Per `vista: medie` e `vista: voti` (anche dentro `combo`):

| Opzione | Valori | Default |
|---|---|---|
| `massimo` | voto massimo della scala grafica di cerchio e barre | `10` |

`massimo` cambia solo la scala grafica: il cerchio della media, le linee dei periodi in Medie e le
barre delle materie in Voti. Non cambia i voti, le medie calcolate né le soglie dei colori, che
restano sulla scala da 0 a 10. Per esempio, con `massimo: 20` una media di 10 riempie il 50% del
cerchio.

```yaml
type: custom:cvv-dashboard-card
vista: voti
massimo: 20
```

Esempi:

```yaml
type: custom:cvv-dashboard-card
vista: medie
layout: verticale
dimensione: 190
```

```yaml
type: custom:cvv-dashboard-card
vista: compiti
account: anna
anno_scolastico: "26/27"
```

L'editor visuale della card propone gli anni disponibili tra le istanze configurate.

### Voce nel menu laterale

**Modo semplice:** *Impostazioni → Dispositivi e servizi → CVV Dashboard → Configura* e attiva
**Mostra nel menu laterale**. La voce *CVV Dashboard* compare subito, senza riavviare e senza
toccare `configuration.yaml`. Basta attivarla su una sola istanza: vale per tutti gli studenti,
e si toglie disattivando l'opzione. Se hai già una pagina con indirizzo `cvv-dashboard` messa a
mano (vedi sotto), l'integrazione non la tocca e non crea la voce automatica: scegli una delle due.

**A mano**, per personalizzare titolo, icona o le opzioni della pagina, aggiungi a
`configuration.yaml`:

```yaml
panel_custom:
  - name: cvv-dashboard-card-panel
    url_path: cvv-dashboard
    sidebar_title: CVV Dashboard
    sidebar_icon: mdi:school
    module_url: /cvv_dashboard_static/cvv-dashboard-card.js?v=0.4.26
    config:
      vista: combo
      anno_scolastico: "26/27"
      dimensione: 200
```

In cima alla pagina c'è un pulsante per ogni studente configurato; la scelta è ricordata
dal browser. Con `studenti` si decide quali account mostrare e in che ordine; ogni voce
è un account oppure una coppia `account` e `nome` per cambiare il nome mostrato:

```yaml
studenti:
  - anna
  - account: luca
    nome: Lu
```

Due studenti con lo stesso nome compaiono entrambi; il pannello aggiunge un numero al nome
ripetuto. In `account` puoi indicare l'ID del dispositivo, l'ultima parte dell'indirizzo della
pagina del dispositivo (`/config/devices/device/…`).

Senza `studenti` compaiono tutti, in ordine alfabetico. Dopo un aggiornamento cambia il
numero dopo `?v=` e riavvia, altrimenti il browser può usare la versione in cache.

## Uso in Panorama (Lovelace)

Con **Lovelace** la card si può mettere in una vista di tipo **Panorama** (una sola card a
tutta larghezza, `type: panel` in YAML). Per mostrare due studenti affiancati usa uno
stack orizzontale:

```yaml
views:
  - title: Panoramica
    type: panel
    cards:
      - type: horizontal-stack
        cards:
          - type: custom:cvv-dashboard-card
            account: luca
            vista: agenda
          - type: custom:cvv-dashboard-card
            account: giulia
            vista: voti
```

Per allargare la card in una vista a **sezioni** usa:

```yaml
type: custom:cvv-dashboard-card
grid_options:
  columns: 12
```

## Integrazione con il calendario di Home Assistant

L'integrazione crea **cinque calendari per studente**, così nel calendario di Home
Assistant ognuno ha il suo colore:

- **Agenda**: annotazioni dell'Agenda di ClasseViva e compiti, anche quelli del portale famiglia
- **Compiti**: solo i compiti, del portale famiglia e dell'Agenda, con data di oggi o successiva
- **Note dei docenti**: annotazioni, avvisi, aule virtuali
- **Prenotazioni aula**: solo le prenotazioni d'aula
- **Lezioni**: lezioni dell'ultima settimana, in sola lettura

Si attivano dalle caselle a sinistra nella pagina *Calendario* e si possono usare in
qualunque card `calendar`:

```yaml
type: calendar
initial_view: dayGridMonth
entities:
  - entity: calendar.cvv_dashboard_nome_compiti
    color: "#D7D765"
  - entity: calendar.cvv_dashboard_nome_note_dei_docenti
    color: "#A5D7FD"
  - entity: calendar.cvv_dashboard_nome_prenotazioni_aula
    color: "#55f74f"
```

Controlla i nomi esatti delle entità in *Strumenti per sviluppatori → Stati*.

## Sensori e servizi

| Entità | Stato | Attributi principali |
|---|---|---|
| Media | media generale | `per_materia`, `per_periodo`, `anno` |
| Voti | numero di voti | `items`, `insufficienze` |
| Agenda | eventi in agenda | `items` (compiti e annotazioni) |
| Bacheca | comunicazioni non lette | `items` con testo e allegati; `omesse` |
| Note | note e annotazioni | `items`, `da_leggere` |
| Scrutini | documenti pubblicati | `items` con `download_url` |
| File Docenti | file condivisi | `items` per docente, `stato_dati` |
| Colloqui | colloqui prenotati | `items`, `dal`, `al`, `stato_dati` |
| Assenze e ritardi | assenze da giustificare | `items`, `non_confermate` |
| Lezioni | lezioni di oggi | `items` |

Ogni sensore indica quanto sono aggiornati i dati con l'attributo `stato_dati` (`stato` per Lezioni).
Il valore `conservato` indica dati di una lettura precedente, perché l'ultima non è riuscita.
Il valore `errore` indica che l'ultima lettura non è riuscita o è incompleta, senza dati precedenti che la sostituiscono.
Con `errore`, le righe presenti vengono dalla lettura attuale e possono essere incomplete. Senza righe non ci sono dati utilizzabili.

| Servizio | Cosa fa |
|---|---|
| `cvv_dashboard.aggiorna` | forza subito il download dei dati |
| `cvv_dashboard.carica_testi_bacheca` | scarica i testi mancanti e controlla quelli salvati, **senza** segnarli come letti |
| `cvv_dashboard.leggi_comunicazione` | apre una comunicazione e ne restituisce il testo (**la segna come letta**) |

Gli allegati si scaricano da `/api/cvv_dashboard/download` con URL firmate valide 12 ore.
Aprire una pagella da qui **non** registra la presa visione.

## Screenshot

### Vista Panorama con due studenti

![Vista Panorama](https://raw.githubusercontent.com/Sythos/Classeviva-Dashboard/main/docs/screenshots/panoramica.jpeg)

Due card affiancate in una vista Panorama, una per studente, ognuna con le sue schede. Si vedono le
**Medie**: il cerchio con la media generale e la barra del periodo. In alto a destra di ogni card c'è il
menu dell'anno scolastico.

### Voti

![Scheda Voti](https://raw.githubusercontent.com/Sythos/Classeviva-Dashboard/main/docs/screenshots/voti.jpeg)

La scheda **Voti**: media generale, una barra per ogni materia con il numero di voti e gli ultimi voti,
colorati dal rosso al verde in base al valore. In alto la barra degli studenti, a destra il menu
dell'anno con **Automatico (26/27)**.

### Bacheca

![Scheda Bacheca](https://raw.githubusercontent.com/Sythos/Classeviva-Dashboard/main/docs/screenshots/bacheca.jpeg)

La scheda **Bacheca**: le comunicazioni con data, titolo, un'anteprima del testo con *Leggi tutto* e lo
stato "in corso". Sopra l'elenco ci sono *Solo da leggere*, *Carica testi* e *Aggiorna*. Con *Solo da
leggere* attivo, una comunicazione appena aperta resta nell'elenco finché non cambi filtro, vista,
studente o anno scolastico.

### Selettore dell'anno

![Selettore dell'anno scolastico](https://raw.githubusercontent.com/Sythos/Classeviva-Dashboard/main/docs/screenshots/selettore_anno.jpeg)

Il menu a tendina in alto a destra della card cambia l'anno scolastico. **Automatico (26/27)** segue
l'anno in corso; sotto ci sono gli anni disponibili, per esempio **26/27 · in corso** e **25/26**.

### Calendario di Home Assistant

![Calendario di Home Assistant](https://raw.githubusercontent.com/Sythos/Classeviva-Dashboard/main/docs/screenshots/calendario.jpeg)

La pagina *Calendario* di Home Assistant con i calendari di ClasseViva: per ogni studente Agenda,
Compiti, Note dei docenti e Prenotazioni aula, attivabili con le caselle a sinistra. Verifiche, note e
compiti compaiono nella vista mensile, ognuno nel colore del proprio calendario. A sinistra, nel menu,
la voce **CVV Dashboard**.

## Note

- I dati si aggiornano ogni 30 minuti.
- La chiave API in `const.py` è quella dell'app Android ufficiale. Spaggiari la cambia
  periodicamente: se il login dà errore `apikey.3` va ricatturata da una versione recente
  dell'app.
- Troppi tentativi di login sbagliati bloccano l'account per circa 60 minuti.
- Alcune azioni registrano la lettura sul registro. L'integrazione le compie solo se le
  chiedi: con il servizio `leggi_comunicazione` per la bacheca e con il pulsante **da leggere**
  per le annotazioni.
- Nella scheda **Annotazioni**, un clic su **da leggere** scarica la nota e **registra la presa
  visione su ClasseViva**. L'aggiornamento automatico non lo fa mai. Il pulsante compare solo
  se la nota si può identificare. Se l'esito è incerto, la richiesta non viene ripetuta da sola.
  La richiesta usa una rotta REST non ufficiale, non ancora verificata su un account famiglia
  reale.
- Il banner, gli screenshot e la documentazione non fanno parte della release: l'archivio
  installato contiene solo `custom_components/cvv_dashboard`.

## Licenza

[MIT](LICENSE)

## Crediti

Basato sull’idea di [Davitekk](https://github.com/Davitekk) per ClasseViva Card.
