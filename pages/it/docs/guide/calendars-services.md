# Calendari, sensori e servizi

CVV Dashboard aggiunge sensori e cinque calendari per ogni studente configurato.

## Calendari

| Calendario | Contenuti |
|---|---|
| Agenda | Compiti e note dell'Agenda di ClasseViva, escluse le prenotazioni delle aule. Mostra anche i compiti del portale famiglia. |
| Compiti | Compiti del portale famiglia e dell'Agenda di ClasseViva, con data di oggi o successiva. |
| Note dei docenti | Note dei docenti, comunicazioni ed eventi delle aule virtuali. |
| Prenotazioni aula | Prenotazioni delle aule. |
| Lezioni | Lezioni dell'ultima settimana. Il calendario è in sola lettura. |

Attiva i calendari in **Calendario** in Home Assistant. Puoi usare i loro ID anche in una card Calendario Lovelace. Trova gli ID esatti in **Strumenti per sviluppatori > Stati**.

<figure markdown>
  ![Calendario Home Assistant con gli eventi dei calendari CVV Dashboard selezionati.](../assets/images/calendario.jpeg)
  <figcaption>Esempio 1. Calendario Home Assistant può mostrare gli eventi dei calendari CVV Dashboard che attivi.</figcaption>
</figure>

## Sensori

| Sensore | Dati |
|---|---|
| Media | Media generale, media per materia, media dei periodi e anno. |
| Voti | Numero di voti, voti e numero di insufficienze. |
| Agenda | Eventi, compiti e note dell'Agenda di ClasseViva, e compiti del portale famiglia. |
| Bacheca | Comunicazioni non lette, testi, allegati e comunicazioni omesse. |
| Note | Annotazioni dei docenti e note disciplinari. |
| Scrutini | Pagelle pubblicate e link di download. |
| File Docenti | File condivisi dai docenti. |
| Colloqui | Slot di ricevimento dei docenti e colloqui prenotati. Lo stato è il numero di colloqui prenotati. |
| Assenze e ritardi | Assenze, ritardi e uscite. Lo stato è il numero di quelle da giustificare. L'attributo `non_confermate` conta le voci senza uno stato chiaro. |
| Lezioni | Lezioni dell'ultima settimana. Lo stato è il numero di lezioni di oggi. |

Gli attributi possono contenere dati scolastici personali. Non pubblicarli in una issue.

## Servizi

| Servizio | Azione |
|---|---|
| `cvv_dashboard.aggiorna` | Richiede subito un aggiornamento dei dati. |
| `cvv_dashboard.carica_testi_bacheca` | Carica i testi mancanti. Non segna le comunicazioni come lette. |
| `cvv_dashboard.leggi_comunicazione` | Carica il testo completo e segna la comunicazione come letta nel registro ClasseViva. |

### I campi `entry_id` e `anno`

Tutti e tre i servizi accettano `entry_id` e `anno`. `leggi_comunicazione` richiede anche `pub_id`, che trovi negli attributi del sensore Bacheca.

`entry_id` è l'ID di una voce CVV Dashboard configurata. Per trovarlo:

1. Apri **Strumenti per sviluppatori > Azioni**.
2. Seleziona un'azione CVV Dashboard.
3. Seleziona la voce nel campo **Account**.
4. Passa alla modalità YAML.
5. Copia il valore di `entry_id`.

Non usare un ID entità, il nome di uno studente o una chiave interna di cache come `<entry_id>:2025`.

| Campo | Regola |
|---|---|
| `entry_id` | Facoltativo senza `anno`. Obbligatorio con `anno`, anche se hai una sola voce. |
| `anno` | Facoltativo. Un numero intero da 2000 a 2099: l'anno in cui inizia l'anno scolastico. |

Per l'anno scolastico `25/26`, usa `anno: 2025`. I servizi non accettano `25/26` o `2025/2026`.

Se ometti `anno`, il servizio usa l'anno scolastico della voce configurata. Se ometti `entry_id`:

- `aggiorna` e `carica_testi_bacheca` usano tutte le voci che puoi leggere.
- `leggi_comunicazione` si ferma con un errore se puoi leggere più di una voce.

Un anno diverso da quello della voce deve essere disponibile per quell'account.

Prima di segnare una comunicazione come letta, `leggi_comunicazione` deve trovarne esattamente una con il `pub_id`:

- Con `anno`, usa solo le comunicazioni con data dal 1 settembre di quell'anno al 31 agosto dell'anno dopo.
- Con `anno`, non usa una comunicazione senza una data di pubblicazione valida.
- Senza `anno`, non filtra per data.

Il caricamento dei dati e la conferma di lettura sono due passi separati:

1. Se `anno` è diverso dall'anno della voce, il servizio può prima caricare quell'anno da ClasseViva. Questo caricamento non segna come lette le comunicazioni non lette.
2. Il servizio poi cerca la comunicazione. Invia la conferma di lettura solo se trova esattamente una comunicazione valida.

Se non trova nessuna comunicazione o ne trova più di una, non invia alcuna conferma di lettura. Lo stato di lettura non cambia.

### Errori

| Causa | Risultato |
|---|---|
| `anno` senza `entry_id` | `Indica entry_id insieme all'anno.` |
| ID sconosciuto, ID di un'altra integrazione, chiave di cache o voce non caricata | `Nessuna configurazione CVV Dashboard trovata.` |
| Non hai il permesso di leggere la voce | Home Assistant rifiuta l'azione come non autorizzata. |
| L'anno non è disponibile per l'account | `Anno scolastico non disponibile per questo account.` |
| `leggi_comunicazione` senza `entry_id`, con più di una voce | `Indica entry_id: ci sono più configurazioni CVV Dashboard.` |
| Nessuna comunicazione della voce selezionata ha questo `pub_id` | `Comunicazione <pub_id> non trovata in bacheca.` |
| Con `anno`, la data della comunicazione manca, non è valida o è fuori dall'anno scolastico | `Comunicazione <pub_id>: data assente, non valida o fuori dall'anno scolastico richiesto.` |
| Più di una comunicazione corrisponde | `Comunicazione <pub_id>: più voci con lo stesso ID in bacheca.` |

Home Assistant rifiuta anche un valore di `anno` che non è un numero intero nell'intervallo permesso.

### Esempi

Sostituisci `01ARZ3NDEKTSV4RRFFQ69G5FAV` con l'`entry_id` della tua voce.
Aggiorna i dati di una voce per l'anno scolastico `25/26`:

```yaml
action: cvv_dashboard.aggiorna
data:
  entry_id: "01ARZ3NDEKTSV4RRFFQ69G5FAV"
  anno: 2025
```

Carica i testi mancanti per la stessa voce e lo stesso anno:

```yaml
action: cvv_dashboard.carica_testi_bacheca
data:
  entry_id: "01ARZ3NDEKTSV4RRFFQ69G5FAV"
  anno: 2025
```

**Attenzione:** l'azione successiva segna la comunicazione come letta nel registro ClasseViva.

Carica una comunicazione. Sostituisci `12345678` con il `pub_id` della comunicazione:

```yaml
action: cvv_dashboard.leggi_comunicazione
data:
  pub_id: "12345678"
  entry_id: "01ARZ3NDEKTSV4RRFFQ69G5FAV"
  anno: 2025
```

## Allegati e pagelle

CVV Dashboard fornisce link firmati per scaricare gli allegati delle comunicazioni. Ogni link resta valido 12 ore. Aprire una pagella dalla card non registra la presa visione.

Nella card, **Carica testi** carica i testi mancanti senza cambiare lo stato di lettura. **Leggi tutto** espande soltanto il testo nella card. Non segna la comunicazione come letta. Per segnare una comunicazione come letta nel registro ClasseViva, seleziona **Segna come letta** o **Apri (la segna come letta)**.
