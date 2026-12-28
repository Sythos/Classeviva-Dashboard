# Views and symbols

CVV Dashboard uses Italian labels because these are the labels in the card. The symbols stay next to the labels. The tabs change with the card width, not the window width:

- Above 460 pixels, each tab shows the symbol and the label.
- From 301 to 460 pixels, each tab shows the symbol. Only the active tab also shows the label.
- At 300 pixels and below, each tab shows only the symbol.

## Card views

| Symbol | Label | Data |
|---|---|---|
| ◎ | Medie | General average and term results. |
| ▤ | Voti | General average, subject results, and recent marks. Select a subject to see its marks. |
| ✉ | Bacheca | School notices, text, and attachments. Use the unread filter to show unread notices. |
| ▦ | Agenda | Events, homework, and notes by date, in ascending date and time order. The [date range](#agenda-and-compiti-dates) depends on the school year. |
| ✎ | Annotazioni | Teacher comments and disciplinary notes. |
| ★ | Scrutini | Published report cards. Download a report card from the card. |
| 📝 | Compiti | Homework by date, [from today](#agenda-and-compiti-dates). |
| ⏱ | Assenze e Ritardi | Absences, late arrivals, and early exits of the school year, newest first. Green means justified. Red means it needs justification. **Stato non confermato** means that the register gives no clear state. The view is read-only. |
| ☎ | Colloqui | Teacher meeting slots for today and the next 27 days. The view is read-only and is for parent accounts. A booked talk shows the **Prenotato** status. Open the row to see the details that the register returns, such as teacher, subject, date, time, place, and mode. A meeting link and messages appear only when the register returns them. If a read fails, the saved rows stay visible with a message. The view marks them as not up to date. |

If an update fails, a view keeps the data of an earlier read and shows a neutral information message.
The sensor attribute `stato_dati` (`stato` for Lezioni) then has the value `conservato`.
The value `errore` shows that the last read failed or is incomplete, and no earlier data replaces it.
With `errore`, the rows come from the current read and can be incomplete. Without rows, no usable data is available.

For example, the web portal read of the Agenda can fail while the ClasseViva API gives rows.
The Agenda then shows these rows with a warning about incomplete data.
A failed read of the homework has the same effect on the Agenda.

## Agenda and Compiti dates

The Agenda dates depend on the school year that the card shows. A school year is complete after 31 August.

| School year | Agenda |
|---|---|
| Active | Shows the dates from today. It hides earlier dates. |
| Completed | Shows all available dates of that year, also the dates before today. |

Compiti has a separate rule. For each school year, it shows only the homework dated today or later. For a completed year, Compiti thus shows **Nessun compito con scadenza da oggi in poi.**

Agenda shows the events from the ClasseViva Agenda and the homework of the family portal. Each homework appears one time. For a completed year, Agenda also shows the earlier homework that the integration can read.

An open card shows the new date after midnight in the time zone of Home Assistant. This can take one minute. A sensor update is not necessary.

The Agenda card and the Home Assistant calendars use the same local date and time:

- A time with a time zone offset changes to the time zone of Home Assistant.
- A time without an offset is already local time. It does not change.
- A date and an all-day event keep the written day.

## Grades with an invalid date

A grade on the web portal can have a missing date or a date that does not exist. The integration then handles the page as incomplete:

- If previous grades are available, the Voti view keeps them.
- If no previous grades are available, the view shows the grades with a valid date.
- In the two cases, the view shows a message about the data.
- The integration saves no received date from this page.

## Received date of a grade

The list **Ultimi voti** in the Voti view can show `[Voto ricevuto il: gg/mm/aaaa]` after the subject name.

This date is the day of the first successful read of a new grade by the integration. It is not the day when the teacher entered the grade in ClasseViva. ClasseViva does not give this date.

The first complete read of the web portal is the baseline. It is separate for each student and school year. Grades that are present in this read get no date. A grade that appears in a later successful read gets a date. If the first complete read has no grades, the baseline is empty.

A grade can have no date for these reasons:

- The grade is part of the baseline.
- The integration cannot identify the grade with certainty, for example when two grades have the same identifier.
- The integration cannot read its saved dates.
- The row comes from the REST fallback. This fallback does not give a local date.

If the saved dates are lost, the next complete read makes a new baseline.

The list shows a maximum of 14 grades. It sorts them by grade date, not by received date. A teacher can add an older grade late. This grade can then be outside the list, although the integration has its received date.

## Examples

The Grades view shows the general average, subject results, and recent marks.

<figure markdown>
  ![Example of the Grades view with the general average, subject results, and recent marks.](../assets/images/voti.jpeg)
  <figcaption>Example 1. The Grades view shows the general average, subject results, and recent marks.</figcaption>
</figure>

The Bacheca view shows school notices. Use **Solo da leggere** to filter unread notices. Use **Carica testi** to load notice text without changing its read state.

<figure markdown>
  ![Example of the Bacheca view with school notices and its controls.](../assets/images/bacheca.jpeg)
  <figcaption>Example 2. The Bacheca view shows school notices and the controls to filter or load their text.</figcaption>
</figure>

The `vista` value `combo` shows all available views. The value `note` opens **Annotazioni**. This view has two subviews:

- **Annotazioni**: comments from teachers.
- **Note disciplinari**: disciplinary notes.

## Controls

| Label | Purpose |
|---|---|
| **Solo da leggere** | Show unread notices in Bacheca. |
| **Carica testi** | Load missing notice text and check saved text. This does not mark the notices as read. |
| **Aggiorna** | Request a data refresh. This button is only in the Bacheca view. For other views, read [A card view is empty](troubleshooting.md#a-card-view-is-empty). |
| **Automatico** | Select the school year of today's date. If the year menu does not have it, select the latest year in the menu. |
| **Show in the sidebar** | Add the CVV Dashboard panel to the Home Assistant sidebar. |

The year selector follows these rules:

- It appears when the menu has more than one year.
- With one year, it appears only if `anno_scolastico` sets a different year and the browser has no saved selection.
- With no year, it does not appear.
- `anno_scolastico` sets the start year and does not disable the selector.
- `selettore_anno: false` hides the selector.
- An unavailable saved year changes to **Automatico**.
- A supported year without its own Voti sensor loads when you select it.

The selection stays in the browser. Each student has a separate selection. Read [School year](school-year.md#when-the-card-shows-the-year-menu) for all conditions.

## Update alert

A yellow **!** can appear before the student name on a card or in the student panel. It means the Marketplace reports an update for CVV Dashboard.

Select the symbol to open **Settings > Updates**. Install the update there. The symbol does not install the update. The symbol appears only when the Marketplace reports an update and the Home Assistant user has administrator access.

## Card options

| Option | Values | Default |
|---|---|---|
| `vista` | `medie`, `voti`, `bacheca`, `agenda`, `note`, `scrutini`, `compiti`, `assenze`, `colloqui`, `combo` | `combo` |
| `account` | Student part of the entity ID. The card uses only the sensors with exactly this student part. | Detected account |
| `anno_scolastico` | A year, for example `25/26` | Automatic. If `selettore_anno` is `false`, the latest year of the Voti sensors. |
| `titolo` | Heading text; an empty value hides the heading | Student name |
| `animazioni` | `true` or `false` | `true` |
| `selettore_anno` | `true` or `false` | `true` |
| `versione` | `true` or `false`; show the card version | `false` |

Options for `vista: medie`:

| Option | Values | Default |
|---|---|---|
| `layout` | `auto`, `verticale`, `orizzontale` | `auto` |
| `dimensione` | Circle size in pixels | `170` |
| `periodi` | `true` or `false`; show term lines | `true` |

Options for `vista: medie` and `vista: voti`, also in `combo`:

| Option | Values | Default |
|---|---|---|
| `massimo` | Maximum of the display scale for the circle and the bars | `10` |

The `massimo` option changes only the display scale:

- the average circle in Medie and Voti;
- the term lines in Medie;
- the subject bars in Voti.

It does not change the grade values, the calculated averages, or the colour thresholds. The colour thresholds stay on the scale from 0 to 10. For example, with `massimo: 20`, an average of 10 fills 50 percent of the circle.

~~~yaml
type: custom:cvv-dashboard-card
vista: voti
massimo: 20
~~~

Example for `vista: medie`:

~~~yaml
type: custom:cvv-dashboard-card
vista: medie
layout: verticale
dimensione: 190
periodi: true
massimo: 10
~~~

## Grades and messages

Grades use a colour scale from red to green. The card formats the Bacheca text. Links open in a new browser tab. A short notice shows active links immediately. For a long notice, select **Leggi tutto** to use the links. The card does not run scripts from a notice.

The Bacheca view has three separate actions for notice text:

- **Carica testi** loads missing notice text. It does not mark a notice as read.
- **Leggi tutto** expands long text in the card. It does not change the read state.
- **Segna come letta** or **Apri (la segna come letta)** marks the notice as read on the ClasseViva register.

An unread notice has one of these two read buttons. The card shows **Segna come letta** when it has the text. It shows **Apri (la segna come letta)** when it does not have the text. This button also asks ClasseViva for the text.

Opening a report card from this card does not record that you viewed it.

## Unread notes

Warning: a click on **da leggere** in **Annotazioni** records the note as read on the ClasseViva register.

- The button appears only if the integration can identify the unread note.
- The card shows the text after the portal confirms the read.
- The automatic update never records a note as read.
- If the result is uncertain, the integration does not repeat the request automatically. It checks the note list before a new request.
- The request uses an unofficial route. No test with a real family account confirms this route.
