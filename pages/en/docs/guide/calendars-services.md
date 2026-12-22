# Calendars, sensors, and services

CVV Dashboard adds sensors and five calendars for each configured student.

## Calendars

| Calendar | Contents |
|---|---|
| Agenda | Homework and notes, except room bookings. |
| Compiti | Assigned homework. |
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
| Agenda | Events, homework, and notes. |
| Bacheca | Unread notices, notice text, attachments, and skipped items. |
| Note | Teacher comments and disciplinary notes. |
| Scrutini | Published report cards and download links. |
| File Docenti | Files that teachers shared. |
| Colloqui | Teacher meeting slots and booked talks. The state is the number of booked talks. |
| Assenze e ritardi | Absences, late arrivals, and early exits. The state is the number that need justification. |
| Lezioni | Lessons of the last week. The state is the number of lessons today. |

Attributes can include personal school data. Do not post them in a public issue.

## Services

| Service | Action |
|---|---|
| `cvv_dashboard.aggiorna` | Request a data refresh now. |
| `cvv_dashboard.carica_testi_bacheca` | Load missing notice text. It does not mark notices as read. |
| `cvv_dashboard.leggi_comunicazione` | Load a full notice and mark it as read on the ClasseViva register. |

For more than one configured student or year, choose the correct account when the service asks for one.

## Attachments and report cards

CVV Dashboard provides signed download links for notice attachments. A link stays valid for 12 hours. Opening a report card from the card does not record that you viewed it.

In the card, **Carica testi** loads missing text without changing the read state. **Leggi tutto** only expands text in the card. It does not mark a notice as read. To mark a notice as read on the ClasseViva register, select **Segna come letta** or **Apri (la segna come letta)**.
