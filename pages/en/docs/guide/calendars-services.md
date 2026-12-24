# Calendars, sensors, and services

CVV Dashboard adds sensors and five calendars for each configured student.

## Calendars

| Calendar | Contents |
|---|---|
| Agenda | Homework and notes from the ClasseViva Agenda, except room bookings. It also shows the homework of the family portal. |
| Compiti | Homework from the family portal and from the ClasseViva Agenda, dated today or later. |
| Note dei docenti | Teacher notes, notices, and virtual classroom events. |
| Prenotazioni aula | Room bookings. |
| Lezioni | Lessons of the last week. The calendar is read-only. |

Enable calendars in **Calendar** in Home Assistant. You can also use their entity IDs in a Lovelace Calendar card. Find the exact IDs in **Developer tools > States**.

<figure markdown>
  ![Home Assistant Calendar with events from the selected CVV Dashboard student calendars.](../assets/images/calendario.jpeg)
  <figcaption>Example 1. Home Assistant Calendar can show events from the CVV Dashboard calendars that you enable.</figcaption>
</figure>

## Sensors

| Sensor | Data |
|---|---|
| Media | General average, subject averages, term averages, and year. |
| Voti | Mark count, marks, and the number of insufficient marks. |
| Agenda | Events, homework, and notes from the ClasseViva Agenda, and homework of the family portal. |
| Bacheca | Unread notices, notice text, attachments, and skipped items. |
| Note | Teacher comments and disciplinary notes. |
| Scrutini | Published report cards and download links. |
| File Docenti | Files that teachers shared. |
| Colloqui | Teacher meeting slots and booked talks. The state is the number of booked talks. |
| Assenze e ritardi | Absences, late arrivals, and early exits. The state is the number that need justification. The attribute `non_confermate` counts the records without a clear state. |
| Lezioni | Lessons of the last week. The state is the number of lessons today. |

Attributes can include personal school data. Do not post them in a public issue.

## Services

| Service | Action |
|---|---|
| `cvv_dashboard.aggiorna` | Request a data refresh now. |
| `cvv_dashboard.carica_testi_bacheca` | Load missing notice text. It does not mark notices as read. |
| `cvv_dashboard.leggi_comunicazione` | Load a full notice and mark it as read on the ClasseViva register. |

### The `entry_id` and `anno` fields

All three services accept `entry_id` and `anno`. `leggi_comunicazione` also requires `pub_id`, which is in the attributes of the Bacheca sensor.

`entry_id` is the ID of one configured CVV Dashboard entry. To find it:

1. Open **Developer tools > Actions**.
2. Select a CVV Dashboard action.
3. Select the entry in the **Account** field.
4. Change to YAML mode.
5. Copy the value of `entry_id`.

Do not use an entity ID, a student name, or an internal cache key such as `<entry_id>:2025`.

| Field | Rule |
|---|---|
| `entry_id` | Optional without `anno`. Required with `anno`, also when you have only one entry. |
| `anno` | Optional. A whole number from 2000 to 2099: the year in which the school year starts. |

For the school year `25/26`, use `anno: 2025`. The services do not accept `25/26` or `2025/2026`.

If you omit `anno`, the service uses the school year of the configured entry. If you omit `entry_id`:

- `aggiorna` and `carica_testi_bacheca` use all the entries that you can read.
- `leggi_comunicazione` stops with an error if you can read more than one entry.

A year that is different from the year of the entry must be available for that account.

Before `leggi_comunicazione` marks a notice as read, it must find exactly one notice with the `pub_id`:

- With `anno`, it uses only notices with a date from 1 September of that year to 31 August of the next year.
- With `anno`, it does not use a notice without a valid publication date.
- Without `anno`, it does not filter by date.

The data load and the read confirmation are two separate steps:

1. If `anno` is different from the year of the entry, the service can first load that year from ClasseViva. This data load does not mark unread notices as read.
2. The service then searches for the notice. It sends the read confirmation only if it finds exactly one valid notice.

If it finds no notice or more than one notice, it sends no read confirmation. The read state does not change.

### Errors

The error messages are in Italian.

| Cause | Result |
|---|---|
| `anno` without `entry_id` | `Indica entry_id insieme all'anno.` |
| Unknown ID, ID of a different integration, cache key, or entry that is not loaded | `Nessuna configurazione CVV Dashboard trovata.` |
| You do not have the permission to read the entry | Home Assistant refuses the action as unauthorized. |
| The year is not available for the account | `Anno scolastico non disponibile per questo account.` |
| `leggi_comunicazione` without `entry_id`, with more than one entry | `Indica entry_id: ci sono più configurazioni CVV Dashboard.` |
| No notice of the selected entry has this `pub_id` | `Comunicazione <pub_id> non trovata in bacheca.` |
| With `anno`, the notice date is missing, not valid, or outside the school year | `Comunicazione <pub_id>: data assente, non valida o fuori dall'anno scolastico richiesto.` |
| More than one notice matches | `Comunicazione <pub_id>: più voci con lo stesso ID in bacheca.` |

Home Assistant also rejects an `anno` value that is not a whole number in the permitted range.

### Examples

Replace `01ARZ3NDEKTSV4RRFFQ69G5FAV` with the `entry_id` of your entry.
Refresh the data of one entry for the school year `25/26`:

```yaml
action: cvv_dashboard.aggiorna
data:
  entry_id: "01ARZ3NDEKTSV4RRFFQ69G5FAV"
  anno: 2025
```

Load the missing notice text for the same entry and year:

```yaml
action: cvv_dashboard.carica_testi_bacheca
data:
  entry_id: "01ARZ3NDEKTSV4RRFFQ69G5FAV"
  anno: 2025
```

**Warning:** The next action marks the notice as read on the ClasseViva register.

Load one notice. Replace `12345678` with the `pub_id` of the notice:

```yaml
action: cvv_dashboard.leggi_comunicazione
data:
  pub_id: "12345678"
  entry_id: "01ARZ3NDEKTSV4RRFFQ69G5FAV"
  anno: 2025
```

## Attachments and report cards

CVV Dashboard provides signed download links for notice attachments. A link stays valid for 12 hours. Opening a report card from the card does not record that you viewed it.

In the card, **Carica testi** loads missing text without changing the read state. **Leggi tutto** only expands text in the card. It does not mark a notice as read. To mark a notice as read on the ClasseViva register, select **Segna come letta** or **Apri (la segna come letta)**.
