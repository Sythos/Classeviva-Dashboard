# Risoluzione dei problemi

## CVV Dashboard non appare nel Marketplace

Apri **Impostazioni > Marketplace** e cerca **CVV Dashboard**. Poi segui [Installa CVV Dashboard](../install/cvv-dashboard.md).

## L'integrazione non si carica

1. Verifica che Home Assistant abbia la versione 2026.11.0 o successiva.
2. Apri **Impostazioni > Sistema > Registri** e cerca un errore di CVV Dashboard.
3. Verifica che il Marketplace abbia completato l'installazione.
4. Riavvia Home Assistant dopo l'installazione o un aggiornamento.
5. Apri **Impostazioni > Dispositivi e servizi** e controlla la voce dell'integrazione.

## Il login non riesce

- Verifica nome utente e password nell'app o nel sito ClasseViva.
- Controlla il server selezionato. Usa **web.spaggiari.sm** solo per una scuola di San Marino, altrimenti **web.spaggiari.eu**. Puoi cambiarlo in **Configura**.
- Se la password è cambiata, apri la richiesta di riautenticazione di Home Assistant e inserisci quella nuova.
- ClasseViva può rispondere 422 al login anche se la password è corretta.
- Durante gli aggiornamenti dei dati l'integrazione riprova. Gli aggiornamenti avvengono al caricamento dell'istanza, a intervalli regolari e quando richiedi nuovi dati. Leggi [Una vista della card è vuota](#una-vista-della-card-e-vuota).
- L'integrazione chiede la password al primo aggiornamento dei dati dopo 3 ore di errore 422.
- La prima risposta 422 avvia la tolleranza di 3 ore. Finché è attiva, l'integrazione aspetta almeno 25 minuti dopo una risposta 422 prima del login automatico successivo. Vale anche per i tentativi durante l'avvio di Home Assistant. Molti login in poco tempo possono far bloccare l'indirizzo IP.
- Scadute le 3 ore, l'aggiornamento successivo dei dati può tentare il login, anche prima di 25 minuti dall'ultima risposta 422. Se la risposta è ancora 422, l'integrazione chiede la password.
- La pausa ferma anche i login dei servizi della bacheca, dei download degli allegati e del portale web. Queste azioni mostrano un errore. Scadute le 3 ore, aspettano comunque 25 minuti dopo una risposta 422.
- Le 3 ore non valgono nei moduli che controllano l'account. Questi moduli aggiungono l'integrazione, eseguono la riautenticazione o cambiano password, anno o server in **Configura**.
- Un modulo mostra subito un errore dopo una risposta 422. Il messaggio dice che le credenziali sono errate o l'account è bloccato. Un solo risultato di questo tipo non dimostra che la password sia sbagliata.
- Ogni istanza configurata ha il proprio timer di 3 ore e la propria pausa di 25 minuti. Home Assistant li tiene solo in memoria. Un riavvio di Home Assistant o la ricarica di un'istanza caricata li azzera. La risposta 422 successiva li fa ripartire.
- Non ripetere molti login errati. L'account può bloccarsi per circa 60 minuti.
- Un errore di connessione o della chiave API può richiedere una versione più recente di CVV Dashboard. Controlla gli aggiornamenti in **Impostazioni > Aggiornamenti**.

## La card mostra un errore di configurazione

Aggiorna CVV Dashboard all'ultima versione offerta dal Marketplace e ricarica la pagina del browser. La versione 0.4.3 ha aggiunto una correzione per i dati di Home Assistant incompleti o ricevuti troppo presto al primo caricamento.

Se usi una voce manuale `panel_custom`, aggiorna il valore della versione in `module_url` e ricarica Home Assistant. La vecchia voce `panel_custom` può entrare in conflitto con l'opzione automatica del menu laterale se usa lo stesso percorso.

## Una vista della card è vuota

- Verifica che lo studente selezionato abbia dati per l'anno scelto.
- All'inizio di un anno scolastico, seleziona l'anno precedente nel menu. Leggi [Anno scolastico](school-year.md).
- Imposta il valore corretto di `account` se hai configurato più studenti.
- Richiedi nuovi dati:
    - Nella vista Bacheca, seleziona **Aggiorna**. Anche una card combinata ha questa vista.
    - Nelle altre viste, o senza questo pulsante, esegui l'azione `cvv_dashboard.aggiorna`. Leggi [Servizi](calendars-services.md#servizi).
    - Per aggiornare una sola voce, indica il suo `entry_id`. Senza `entry_id`, l'azione aggiorna tutte le voci che puoi leggere.
    - Per un anno diverso dall'anno della voce, indica `entry_id` e `anno`. Poi ricarica la pagina del browser.
    - Leggi [I campi `entry_id` e `anno`](calendars-services.md#i-campi-entry_id-e-anno).
- Alcuni dati appaiono solo dopo che la scuola li pubblica.

## Controlla il pulsante di lettura di una nota

La richiesta di lettura usa una rotta non ufficiale. Usa questa procedura per controllarla con il tuo account.

**Attenzione:** un clic su **da leggere** registra la presa visione su ClasseViva.

1. Aggiungi queste righe a `configuration.yaml`:

    ```yaml
    logger:
      logs:
        custom_components.cvv_dashboard: debug
    ```

2. Riavvia Home Assistant.
3. Seleziona **da leggere** su una nota non letta.
4. Verifica che il sito ClasseViva mostri la stessa nota come letta.
5. Se un anno scolastico passato ha una nota non letta, seleziona quell'anno e ripeti i passi 3 e 4.
6. Apri il registro di Home Assistant e cerca la riga `Lettura nota:`.

La riga mostra il server, il tipo di nota, lo stato HTTP e i nomi dei campi della risposta. Non mostra il testo della nota né identificatori. Le altre righe di debug possono contenere dati personali. Dopo il controllo rimuovi le nuove righe da `configuration.yaml`.

## Non compare l'avviso giallo di aggiornamento

L'avviso richiede Home Assistant 2026.11.0 o successivo, un account amministratore e un aggiornamento di CVV Dashboard nel Marketplace. CVV Dashboard 0.4.22 e le versioni precedenti non leggono il Marketplace. Per queste versioni controlla **Impostazioni > Aggiornamenti**.

## Chiedi assistenza

Leggi i [registri di Home Assistant](https://www.home-assistant.io/docs/configuration/troubleshooting/) e crea una [issue GitHub](https://github.com/Sythos/Classeviva-Dashboard/issues) se il problema continua. Rimuovi nomi utente, password, token, nomi degli studenti e dati scolastici da registri e schermate prima di condividerli.
