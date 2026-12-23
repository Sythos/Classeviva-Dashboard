# Scegli l'anno scolastico

L'anno scolastico inizia il 1° settembre e termina il 31 agosto.

## Anno automatico

Due impostazioni scelgono l'anno in modo automatico. **Automatico** è una voce del menu della card. **Ultimo** è l'impostazione dell'anno di una voce di integrazione.

### Automatico nella card

**Automatico** seleziona l'anno scolastico che comprende la data di oggi. La card ricava questa data dal fuso orario di Home Assistant. La vista Agenda usa la stessa data. Se Home Assistant non fornisce un fuso orario valido, la card usa la data del browser.

Se il menu dell'anno non ha quest'anno, la card seleziona l'ultimo anno del menu. La card non esamina i dati per questa scelta.

### Ultimo nell'integrazione

**Ultimo** usa l'ultimo anno scolastico che ClasseViva elenca per l'account. L'integrazione legge i voti per capire se quest'anno è iniziato.

| Risposta di ClasseViva | Risultato |
|---|---|
| Una risposta valida, anche con un elenco vuoto | L'anno è iniziato. Un elenco vuoto non provoca il passaggio all'anno precedente. |
| Un rifiuto della richiesta dei voti, per esempio errore 422 | L'anno non è iniziato. L'integrazione può usare l'anno precedente. |
| Un errore temporaneo: nessuna risposta, errore 408, 420, 429 o 5xx | Non è una prova. L'integrazione non cambia la sua ultima decisione. |
| Errore 401 o 403 | Non è una prova. Il login o l'accesso ha un problema. |

Se l'anno corrente ha già fornito dati, la card resta sull'anno corrente. Un successivo rifiuto della richiesta dei voti non cambia questo.

Un voto del servizio dati di ClasseViva vale come dato dell'anno corrente solo se ha:

- una data dal 1° settembre al 31 agosto di quell'anno;
- un valore numerico o un'etichetta di testo.

All'inizio di un anno scolastico, **Automatico** e **Ultimo** possono mostrare anni diversi. **Automatico** può aprire il nuovo anno prima che ClasseViva lo avvii. L'integrazione non sostituisce un anno selezionato con un anno diverso. Seleziona l'anno precedente nel menu per vederne i dati.

## Anni supportati

Il menu della card, il caricamento al momento, la configurazione e le opzioni usano questi anni:

- gli anni che ClasseViva elenca per l'account;
- l'anno che precede il più recente elencato.

La configurazione e le opzioni rifiutano tutti gli altri anni. Una voce già esistente mantiene il suo anno e la card può mostrarne i dati.

## Seleziona un altro anno

Seleziona un anno disponibile nel menu dell'anno, per esempio `25/26`. La scelta resta nel browser.

<figure markdown>
  ![Il menu dell'anno scolastico con l'opzione automatica e gli anni disponibili.](../assets/images/selettore_anno.jpeg)
  <figcaption>Esempio 1. Seleziona Automatico per seguire l'anno scolastico in corso oppure scegli un anno disponibile.</figcaption>
</figure>

Quando selezioni un altro anno, la card può caricarne i dati. Usa il login già attivo e mantiene i dati in cache per 30 minuti. Il primo caricamento di un anno passato può richiedere alcuni secondi.

Un anno supportato non richiede un proprio sensore Voti né una seconda voce di integrazione. La card chiede l'anno all'integrazione tramite la connessione WebSocket di Home Assistant. Un sensore Voti dello studente identifica l'account.

Se l'aggiornamento di quell'anno non riesce, la card tiene i dati salvati e mostra un avviso. L'integrazione aspetta cinque minuti prima di riprovare. Un aggiornamento riuscito toglie l'avviso.

Puoi usare uno di questi formati nella configurazione:

- `25/26`
- `2025/2026`
- `25` per un anno scolastico che inizia nel 2025

## Quando la card mostra il menu dell'anno

Il menu ha gli anni dei sensori Voti dello studente e gli anni supportati che arrivano da ClasseViva. **Automatico** mostra l'anno che seleziona, per esempio `Automatico (26/27)`.

| Condizione | Menu dell'anno |
|---|---|
| Il menu ha più di un anno. | La card mostra il menu. |
| Il menu ha un solo anno e la card usa quell'anno. | La card nasconde il menu. Mostra l'anno dei dati accanto al titolo. |
| Il menu ha un solo anno, `anno_scolastico` imposta un anno diverso e il browser non ha una scelta salvata. | La card mostra **Automatico**, l'unico anno e l'anno diverso. Usa il menu per lasciare quell'anno. |
| `selettore_anno` è `false`. | La card nasconde il menu. |

### Anno salvato non confermato

Un anno salvato può non avere un sensore Voti. La card legge allora l'elenco degli anni da ClasseViva prima di usare quell'anno.

Se l'elenco non ha l'anno salvato, la card usa **Automatico**, anche quando hai impostato `anno_scolastico`. Con un solo anno, la card nasconde poi il menu.

Il browser conserva il valore salvato. La card lo controlla di nuovo quando ricarichi la pagina.

### ClasseViva non restituisce alcun anno

Se ClasseViva non restituisce alcun anno, il menu ha solo gli anni dei sensori Voti. La card non aggiunge altri anni. A questi anni si applicano le regole della tabella.

Se anche i sensori Voti non hanno un anno scolastico, la card non mostra il menu dell'anno:

- Senza `anno_scolastico`, la card mostra i dati dei sensori senza un anno scolastico.
- Con `anno_scolastico`, la card mostra un messaggio. Il messaggio dice che la selezione dell'anno richiede un sensore Voti con l'anno scolastico.

Se imposti un anno che non ha un sensore Voti, ClasseViva non può confermarlo. La card mostra un messaggio e nessun dato per quell'anno.

## Imposta un anno fisso su una card

Imposta `anno_scolastico` sull'anno che la card deve usare all'avvio. Questa opzione non disattiva il menu dell'anno. Una scelta nel menu, anche **Automatico**, ha la precedenza su questa opzione. Il browser conserva la scelta.

Imposta `selettore_anno` su `false` per nascondere il menu dell'anno. La card usa allora solo `anno_scolastico` e ignora una scelta salvata:

~~~yaml
type: custom:cvv-dashboard-card
account: student_one
anno_scolastico: "25/26"
selettore_anno: false
~~~

Lascia il selettore attivo se vuoi cambiare anno dalla card.

Se `selettore_anno` è `false` e non imposti `anno_scolastico`, la card usa l'ultimo anno dei sensori Voti. Questo anno può essere diverso dall'anno della data di oggi.

Se la card non può usare l'anno fisso, mostra un messaggio. Non mostra i dati di un anno diverso.

## Più studenti

Il browser conserva una scelta dell'anno separata per ogni studente, anche nel pannello a tutto schermo. Se l'anno salvato non è disponibile per uno studente, la card usa **Automatico**, anche quando hai impostato `anno_scolastico`. Aggiungi una voce di integrazione separata per un account e un anno solo se vuoi sensori e calendari distinti.
