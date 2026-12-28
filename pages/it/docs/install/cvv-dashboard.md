# Installa CVV Dashboard

Usa il Marketplace di Home Assistant per installare CVV Dashboard. L'integrazione installa anche la card Lovelace. Non devi aggiungere una risorsa separata per la card.

## Scarica CVV Dashboard

1. Apri **Impostazioni > Marketplace**.
2. Cerca **CVV Dashboard**.
3. Apri l'elemento e seleziona **Installa**.
4. Riavvia Home Assistant.

Puoi anche usare il [collegamento My Home Assistant](https://my.home-assistant.io/redirect/hacs_repository/?owner=Sythos&repository=Classeviva-Dashboard&category=integration) per aprire CVV Dashboard nel Marketplace.

!!! warning "Requisito di accesso"

    CVV Dashboard usa l'accesso standard a ClasseViva con nome utente e password. Funziona solo se l'istituto consente questo metodo. Non funziona se l'istituto impone l'accesso tramite SPID o CIE.

## Aggiungi l'integrazione

1. Apri **Impostazioni > Dispositivi e servizi**.
2. Seleziona **Aggiungi integrazione**.
3. Cerca **CVV Dashboard**.
4. Inserisci il nome utente e la password di ClasseViva.
5. Lascia l'anno su **Ultimo** per usare l'ultimo anno scolastico che ClasseViva elenca. L'integrazione legge i voti per capire se quell'anno è iniziato. Se ClasseViva rifiuta questa richiesta, l'integrazione può usare l'anno precedente. **Ultimo** è un'impostazione dell'integrazione. È diversa da **Automatico** nel menu della card. **Automatico** seleziona l'anno della data di oggi, oppure l'ultimo anno del menu. Vedi [Scegli l'anno scolastico](../guide/school-year.md). Potrai cambiare l'anno dopo.
6. Lascia il server su **web.spaggiari.eu**. Per una scuola di San Marino, seleziona **web.spaggiari.sm**. Il server `.sm` non è ancora stato provato con un account reale. Potrai cambiare il server dopo.

    Se cambi il server, l'integrazione crea entità nuove e uno storico separato dei voti. Le entità vecchie restano senza dati. Eliminale. Poi controlla gli ID delle entità nelle dashboard e nelle automazioni.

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

Apri **Impostazioni > Aggiornamenti**, seleziona **CVV Dashboard** e installa l'aggiornamento disponibile. Riavvia Home Assistant quando te lo chiede.

Un **!** giallo può comparire prima del nome dello studente. Significa che il Marketplace segnala un aggiornamento di CVV Dashboard. Seleziona il simbolo per aprire **Impostazioni > Aggiornamenti** (`/config/updates`). Il simbolo non installa l'aggiornamento. Il simbolo compare solo se il Marketplace segnala un aggiornamento e l'utente Home Assistant ha i diritti di amministratore.
