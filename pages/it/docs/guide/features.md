# Viste e simboli

CVV Dashboard usa etichette in italiano, come nella card. I simboli restano accanto alle etichette. Le schede cambiano con la larghezza della card, non della finestra:

- Sopra 460 pixel ogni scheda mostra il simbolo e l'etichetta.
- Da 301 a 460 pixel ogni scheda mostra il simbolo. Solo la scheda attiva mostra anche l'etichetta.
- A 300 pixel e meno ogni scheda mostra solo il simbolo.

## Viste della card

| Simbolo | Etichetta | Dati |
|---|---|---|
| ◎ | Medie | Media generale e risultati dei periodi. |
| ▤ | Voti | Media generale, risultati per materia e voti recenti. Seleziona una materia per vedere i suoi voti. |
| ✉ | Bacheca | Comunicazioni scolastiche, testo e allegati. Usa il filtro per mostrare le comunicazioni non lette. |
| ▦ | Agenda | Eventi, compiti e note per data, in ordine crescente di data e ora. L'[intervallo di date](#date-di-agenda-e-compiti) dipende dall'anno scolastico. |
| ✎ | Annotazioni | Annotazioni dei docenti e note disciplinari. |
| ★ | Scrutini | Pagelle e pagellini pubblicati. Puoi scaricarli dalla card. |
| 📝 | Compiti | Compiti assegnati, per data, [da oggi in poi](#date-di-agenda-e-compiti). |
| ⏱ | Assenze e Ritardi | Assenze, ritardi e uscite dell'anno, dalla più recente. Verde indica giustificata, rosso indica da giustificare. **Stato non confermato** indica che il registro non dà uno stato chiaro. La vista è in sola lettura. |
| ☎ | Colloqui | Slot di ricevimento dei docenti per oggi e i 27 giorni dopo. La vista è in sola lettura e per gli account genitore. Un colloquio prenotato mostra lo stato **Prenotato**. Apri la riga per vedere i dettagli che il registro restituisce, come docente, materia, data, orario, luogo e modalità. Un link di riunione e i messaggi compaiono solo se il registro li restituisce. Se la lettura non riesce, le righe salvate restano visibili con un messaggio e sono segnate come non aggiornate. |

Se un aggiornamento non riesce, la vista tiene i dati di una lettura precedente e mostra un messaggio informativo neutro.
L'attributo `stato_dati` del sensore (`stato` per Lezioni) ha allora il valore `conservato`.
Il valore `errore` indica che l'ultima lettura non è riuscita o è incompleta, senza dati precedenti che la sostituiscono.
Con `errore`, le righe vengono dalla lettura attuale e possono essere incomplete. Senza righe non ci sono dati utilizzabili.

Per esempio, la lettura dell'Agenda dal portale web può non riuscire mentre l'API di ClasseViva fornisce righe.
L'Agenda mostra allora queste righe con un avviso sui dati incompleti.
Una lettura non riuscita dei compiti ha lo stesso effetto sull'Agenda.

## Date di Agenda e Compiti

Le date dell'Agenda dipendono dall'anno scolastico che la card mostra. Un anno scolastico è concluso dopo il 31 agosto.

| Anno scolastico | Agenda |
|---|---|
| In corso | Mostra le date da oggi in poi. Nasconde le date precedenti. |
| Concluso | Mostra tutte le date disponibili di quell'anno, anche quelle prima di oggi. |

Compiti ha una regola separata. Per ogni anno scolastico mostra solo i compiti con data di oggi o successiva. Per un anno concluso, Compiti mostra quindi **Nessun compito con scadenza da oggi in poi.**

Agenda mostra gli eventi dell'Agenda di ClasseViva e i compiti del portale famiglia. Ogni compito compare una sola volta. Per un anno concluso, Agenda mostra anche i compiti precedenti che l'integrazione riesce a leggere.

Una card aperta mostra la nuova data dopo la mezzanotte nel fuso orario di Home Assistant. Può servire un minuto. Non è necessario un aggiornamento dei sensori.

La card Agenda e i calendari di Home Assistant usano la stessa data e ora locale:

- Un orario con un offset di fuso orario passa al fuso orario di Home Assistant.
- Un orario senza offset è già un orario locale. Non cambia.
- Una data e un evento di tutto il giorno mantengono il giorno scritto.

## Voti con una data non valida

Un voto del portale web può avere una data mancante o inesistente. L'integrazione considera allora la pagina incompleta:

- Se ci sono voti precedenti, la vista Voti li conserva.
- Se non ci sono voti precedenti, la vista mostra i voti con una data valida.
- In entrambi i casi, la vista mostra un messaggio sui dati.
- L'integrazione non salva date di ricezione da questa pagina.

## Data di ricezione di un voto

L'elenco **Ultimi voti** della vista Voti può mostrare `[Voto ricevuto il: gg/mm/aaaa]` dopo il nome della materia.

Questa data è il giorno della prima lettura riuscita di un nuovo voto da parte dell'integrazione. Non è il giorno in cui il docente ha inserito il voto in ClasseViva. ClasseViva non fornisce questa data.

La prima lettura completa del portale web è il riferimento iniziale. È separata per ogni studente e anno scolastico. I voti presenti in questa lettura non ricevono una data. Un voto che compare in una successiva lettura riuscita riceve una data. Se la prima lettura completa non ha voti, il riferimento iniziale è vuoto.

Un voto può non avere una data per questi motivi:

- Il voto fa parte del riferimento iniziale.
- L'integrazione non può identificare il voto con certezza, per esempio quando due voti hanno lo stesso identificativo.
- L'integrazione non riesce a leggere le date salvate.
- La riga proviene dal ripiego REST. Questo ripiego non fornisce una data locale.

Se le date salvate vanno perse, la lettura completa successiva crea un nuovo riferimento iniziale.

L'elenco mostra al massimo 14 voti. Li ordina per data del voto, non per data di ricezione. Un docente può inserire in ritardo un voto meno recente. Questo voto può quindi restare fuori dall'elenco, anche se l'integrazione ha la sua data di ricezione.

## Esempi

La vista Voti mostra la media generale, i risultati per materia e i voti recenti.

<figure markdown>
  ![Esempio della vista Voti con la media generale, i risultati per materia e i voti recenti.](../assets/images/voti.jpeg)
  <figcaption>Esempio 1. La vista Voti mostra la media generale, i risultati per materia e i voti recenti.</figcaption>
</figure>

La vista Bacheca mostra le comunicazioni scolastiche. Usa **Solo da leggere** per filtrare le comunicazioni non lette. Usa **Carica testi** per caricare i testi senza cambiarne lo stato di lettura.

<figure markdown>
  ![Esempio della vista Bacheca con le comunicazioni scolastiche e i relativi comandi.](../assets/images/bacheca.jpeg)
  <figcaption>Esempio 2. La vista Bacheca mostra le comunicazioni scolastiche e i comandi per filtrare o caricare i testi.</figcaption>
</figure>

Il valore `vista` `combo` mostra tutte le viste disponibili. Il valore `note` apre **Annotazioni**. Questa vista ha due sottoviste:

- **Annotazioni**: commenti dei docenti.
- **Note disciplinari**: note disciplinari.

## Comandi

| Etichetta | Funzione |
|---|---|
| **Solo da leggere** | Mostra le comunicazioni non lette nella Bacheca. |
| **Carica testi** | Carica i testi mancanti delle comunicazioni e controlla quelli salvati. Non le segna come lette. |
| **Aggiorna** | Richiede l'aggiornamento dei dati. Questo pulsante è solo nella vista Bacheca. Per le altre viste, leggi [Una vista della card è vuota](troubleshooting.md#una-vista-della-card-e-vuota). |
| **Automatico** | Seleziona l'anno scolastico della data di oggi. Se il menu dell'anno non lo ha, seleziona l'ultimo anno del menu. |
| **Mostra nel menu laterale** | Aggiunge il pannello CVV Dashboard al menu laterale di Home Assistant. |

Il selettore dell'anno segue queste regole:

- Compare quando il menu ha più di un anno.
- Con un solo anno, compare solo se `anno_scolastico` imposta un anno diverso e il browser non ha una scelta salvata.
- Senza alcun anno, non compare.
- `anno_scolastico` imposta l'anno di partenza e non disattiva il selettore.
- `selettore_anno: false` nasconde il selettore.
- Un anno salvato non disponibile diventa **Automatico**.
- Un anno supportato senza un proprio sensore Voti viene caricato quando lo selezioni.

La scelta resta nel browser. Ogni studente ha una scelta separata. Leggi [Anno scolastico](school-year.md#quando-la-card-mostra-il-menu-dellanno) per tutte le condizioni.

## Avviso di aggiornamento

Un **!** giallo può comparire prima del nome dello studente sulla card o nel pannello. Significa che il Marketplace segnala un aggiornamento di CVV Dashboard.

Seleziona il simbolo per aprire **Impostazioni > Aggiornamenti**. Installa l'aggiornamento da lì. Il simbolo non installa l'aggiornamento. Il simbolo compare solo se il Marketplace segnala un aggiornamento e l'utente Home Assistant ha i diritti di amministratore.

## Opzioni della card

| Opzione | Valori | Predefinito |
|---|---|---|
| `vista` | `medie`, `voti`, `bacheca`, `agenda`, `note`, `scrutini`, `compiti`, `assenze`, `colloqui`, `combo` | `combo` |
| `account` | Parte studente nell'ID dell'entità. La card usa solo i sensori con esattamente questa parte studente. | Account rilevato |
| `anno_scolastico` | Un anno, per esempio `25/26` | Automatico. Se `selettore_anno` è `false`, l'ultimo anno dei sensori Voti. |
| `titolo` | Testo dell'intestazione; un valore vuoto la nasconde | Nome dello studente |
| `animazioni` | `true` o `false` | `true` |
| `selettore_anno` | `true` o `false` | `true` |
| `versione` | `true` o `false`; mostra la versione della card | `false` |

Opzioni per `vista: medie`:

| Opzione | Valori | Predefinito |
|---|---|---|
| `layout` | `auto`, `verticale`, `orizzontale` | `auto` |
| `dimensione` | Dimensione del cerchio in pixel | `170` |
| `periodi` | `true` o `false`; mostra le linee dei periodi | `true` |

Opzioni per `vista: medie` e `vista: voti`, anche in `combo`:

| Opzione | Valori | Predefinito |
|---|---|---|
| `massimo` | Massimo della scala grafica del cerchio e delle barre | `10` |

L'opzione `massimo` cambia solo la scala grafica:

- il cerchio della media in Medie e Voti;
- le linee dei periodi in Medie;
- le barre delle materie in Voti.

Non cambia i voti, le medie calcolate né le soglie dei colori. Le soglie dei colori restano sulla scala da 0 a 10. Per esempio, con `massimo: 20` una media di 10 riempie il 50% del cerchio.

~~~yaml
type: custom:cvv-dashboard-card
vista: voti
massimo: 20
~~~

Esempio per `vista: medie`:

~~~yaml
type: custom:cvv-dashboard-card
vista: medie
layout: verticale
dimensione: 190
periodi: true
massimo: 10
~~~

## Voti e comunicazioni

I voti usano una scala di colore dal rosso al verde. La card formatta il testo della Bacheca. I link si aprono in una nuova scheda del browser. Una comunicazione breve mostra subito i link attivi. In una comunicazione lunga, selezionare **Leggi tutto** per usare i link. La card non esegue script contenuti in una comunicazione.

La vista Bacheca ha tre azioni distinte per il testo delle comunicazioni:

- **Carica testi** carica i testi mancanti. Non segna le comunicazioni come lette.
- **Leggi tutto** espande un testo lungo nella card. Non cambia lo stato di lettura.
- **Segna come letta** o **Apri (la segna come letta)** segna la comunicazione come letta nel registro ClasseViva.

Una comunicazione non letta ha uno di questi due pulsanti di lettura. La card mostra **Segna come letta** quando ha il testo. Mostra **Apri (la segna come letta)** quando non ha il testo. Questo pulsante chiede anche il testo a ClasseViva.

Aprire una pagella da questa card non registra la presa visione.

## Annotazioni da leggere

Attenzione: un clic su **da leggere** in **Annotazioni** registra la presa visione della nota nel registro ClasseViva.

- Il pulsante compare solo se l'integrazione può identificare la nota non letta.
- La card mostra il testo dopo la conferma del portale.
- L'aggiornamento automatico non segna mai le note come lette.
- Se l'esito è incerto, l'integrazione non ripete la richiesta da sola. Prima di una nuova richiesta controlla l'elenco delle note.
- La richiesta usa una rotta non ufficiale. Nessuna prova con un account famiglia reale la conferma.
