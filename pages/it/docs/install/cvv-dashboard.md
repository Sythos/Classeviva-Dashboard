# Installa CVV Dashboard

Usa HACS per installare CVV Dashboard. L'integrazione installa anche la card Lovelace. Non devi aggiungere una risorsa separata per la card.

## Scarica CVV Dashboard

1. Apri **HACS** in Home Assistant.
2. Cerca **CVV Dashboard**.
3. Apri l'elemento e seleziona **Download**.
4. Riavvia Home Assistant.

Puoi anche usare il [collegamento My Home Assistant](https://my.home-assistant.io/redirect/hacs_repository/?owner=Sythos&repository=Classeviva-Dashboard&category=integration) per aprire CVV Dashboard in HACS.

!!! warning "Requisito di accesso"

    CVV Dashboard usa l'accesso standard a ClasseViva con nome utente e password. Funziona solo se l'istituto consente questo metodo. Non funziona se l'istituto impone l'accesso tramite SPID o CIE.

## Aggiungi l'integrazione

1. Apri **Impostazioni > Dispositivi e servizi**.
2. Seleziona **Aggiungi integrazione**.
3. Cerca **CVV Dashboard**.
4. Inserisci il nome utente e la password di ClasseViva.
5. Lascia l'anno su **Ultimo** per usare l'ultimo anno scolastico che ClasseViva elenca per l'account. L'integrazione controlla i voti per capire se quell'anno è iniziato e può usare l'anno precedente se la richiesta dei voti viene rifiutata. **Ultimo** è un'impostazione dell'integrazione, distinta da **Automatico** nel menu della card (che seleziona l'anno della data di oggi, oppure l'ultimo anno del menu). Vedi [Scegli l'anno scolastico](../guide/school-year.md). Potrai cambiarlo dopo.
6. Lascia il server su **web.spaggiari.eu**. Per una scuola di San Marino, seleziona **web.spaggiari.sm**. Il server `.sm` non è ancora stato provato con un account reale. Potrai cambiare il server dopo.

    Ogni configurazione usa un solo server. Non legge insieme i dati del portale `.eu` e del portale `.sm`. Il server scelto rende disponibili solo i dati di quel portale. La scelta non cambia in base allo studente. I portali non si uniscono.

    Se gli studenti usano portali diversi, aggiungi l'integrazione una volta per ogni portale. Usa l'account di quel portale e scegli il server giusto in ogni configurazione.

7. Invia il modulo e attendi che Home Assistant verifichi l'account.

Home Assistant salva nome utente e password. CVV Dashboard conserva il token di accesso in memoria e lo rinnova quando scade. I dati si aggiornano ogni 30 minuti.

## Mostra il pannello dello studente

Per aggiungere **CVV Dashboard** al menu laterale di Home Assistant:

1. Apri **Impostazioni > Dispositivi e servizi**.
2. Seleziona **CVV Dashboard**.
3. Apri **Configura**.
4. Attiva **Mostra nel menu laterale**.

Attiva questa opzione su una sola istanza. Il pannello può mostrare tutti gli studenti configurati.

## Aggiorna l'integrazione

Apri HACS, seleziona **CVV Dashboard** e installa l'aggiornamento disponibile. Riavvia Home Assistant quando HACS te lo chiede.

In una versione che supporta questa funzione, un **!** giallo può comparire prima del nome dello studente. Significa che HACS segnala un aggiornamento di CVV Dashboard. Seleziona il simbolo per aprire la pagina Aggiornamenti di Home Assistant in **Impostazioni > Aggiornamenti** (`/config/updates`). Il simbolo non installa l'aggiornamento. Il simbolo compare solo se HACS è installato, se HACS segnala un aggiornamento e se l'utente Home Assistant ha i diritti di amministratore.
