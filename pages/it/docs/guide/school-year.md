# Scegli l'anno scolastico

L'anno scolastico inizia il 1° settembre e termina il 31 agosto.

## Anno automatico

Due impostazioni scelgono l'anno in modo automatico. **Automatico** è una voce del menu della card. **Ultimo** è l'impostazione dell'anno di una voce di integrazione.

### Automatico nella card

**Automatico** seleziona l'anno scolastico che comprende la data di oggi. Se il menu dell'anno non ha quest'anno, la card seleziona l'ultimo anno del menu. La card non esamina i dati per questa scelta.

### Ultimo nell'integrazione

**Ultimo** usa l'ultimo anno scolastico che ClasseViva elenca per l'account. L'integrazione legge i voti per capire se quest'anno è iniziato.

| Risposta di ClasseViva | Risultato |
|---|---|
| Una risposta valida, anche con un elenco vuoto | L'anno è iniziato. Un elenco vuoto non provoca il passaggio all'anno precedente. |
| Un rifiuto della richiesta dei voti, per esempio errore 422 | L'anno non è iniziato. L'integrazione può usare l'anno precedente. |
| Un errore temporaneo: nessuna risposta, errore 408, 420, 429 o 5xx | Non è una prova. L'integrazione non cambia la sua ultima decisione. |
| Errore 401 o 403 | Non è una prova. Il login o l'accesso ha un problema. |

Se l'anno corrente ha già fornito dati, la card resta sull'anno corrente. Un successivo rifiuto della richiesta dei voti non cambia questo.

All'inizio di un anno scolastico, **Automatico** e **Ultimo** possono mostrare anni diversi. **Automatico** può aprire il nuovo anno prima che ClasseViva lo avvii. L'integrazione non sostituisce un anno selezionato con un anno diverso. Seleziona l'anno precedente nel menu per vederne i dati.

## Anni supportati

Il menu della card, il caricamento al momento, la configurazione e le opzioni usano questi anni:

- gli anni che ClasseViva elenca per l'account;
- l'anno che precede il più recente elencato.

La configurazione e le opzioni rifiutano tutti gli altri anni. Una voce già esistente mantiene il suo anno e la card può mostrarne i dati.

## Seleziona un altro anno

Il menu dell'anno compare quando la card può usare più di un anno. Seleziona un anno disponibile, per esempio `25/26`. La scelta resta nel browser.

<figure markdown>
  ![Il menu dell'anno scolastico con l'opzione automatica e gli anni disponibili.](../assets/images/selettore_anno.jpeg)
  <figcaption>Esempio 1. Seleziona Automatico per seguire l'anno scolastico in corso oppure scegli un anno disponibile.</figcaption>
</figure>

Quando selezioni un altro anno, la card può caricarne i dati. Usa il login già attivo e mantiene i dati in cache per 30 minuti. Il primo caricamento di un anno passato può richiedere alcuni secondi.

Se l'aggiornamento di quell'anno non riesce, la card tiene i dati salvati e mostra un avviso. L'integrazione aspetta cinque minuti prima di riprovare. Un aggiornamento riuscito toglie l'avviso.

Puoi usare uno di questi formati nella configurazione:

- `25/26`
- `2025/2026`
- `25` per un anno scolastico che inizia nel 2025

## Imposta un anno fisso su una card

Imposta `anno_scolastico` sull'anno che la card deve usare. Imposta `selettore_anno` su `false` per nascondere il menu dell'anno:

~~~yaml
type: custom:cvv-dashboard-card
account: student_one
anno_scolastico: "25/26"
selettore_anno: false
~~~

Lascia il selettore attivo se vuoi cambiare anno dalla card.

## Più studenti

Il browser conserva una scelta dell'anno separata per ogni studente, anche nel pannello a tutto schermo. Se l'anno salvato non è disponibile per uno studente, la card usa **Automatico**. Aggiungi una voce di integrazione separata per un account e un anno solo se vuoi sensori e calendari distinti.
