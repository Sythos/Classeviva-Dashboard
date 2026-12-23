# Choose a school year

The school year starts on 1 September and ends on 31 August.

## Automatic year

Two settings select a year automatically. **Automatico** is a choice in the card menu. **Ultimo** is the year setting of an integration entry.

### Automatico in the card

**Automatico** selects the school year that contains today's date. The card gets this date from the Home Assistant time zone. The Agenda view uses the same date. If Home Assistant gives no valid time zone, the card uses the date of the browser.

If the year menu does not have this year, the card selects the latest year in the menu. The card does not examine the data to make this selection.

### Ultimo in the integration

**Ultimo** uses the latest school year that ClasseViva lists for the account. The integration reads the grades to find if this year has started.

| Answer of ClasseViva | Result |
|---|---|
| A valid answer, also with an empty list | The year has started. An empty list does not cause a change to the previous year. |
| A rejection of the grade request, for example error 422 | The year has not started. The integration can use the previous year. |
| A temporary error: no answer, error 408, 420, 429, or 5xx | This is not proof. The integration does not change its last decision. |
| Error 401 or 403 | This is not proof. The login or the access has a problem. |

If the current year already gave data, the card stays on the current year. A later rejection of the grade request does not change this.

A grade from the ClasseViva data service counts as data of the current year only if it has:

- a date from 1 September to 31 August of that year;
- a numeric value or a text label.

At the start of a school year, **Automatico** and **Ultimo** can show different years. **Automatico** can open the new year before ClasseViva starts it. The integration does not replace a selected year with a different year. Select the previous year in the menu to see its data.

## Supported years

The card menu, the on-demand load, the setup, and the options use these years:

- the years that ClasseViva lists for the account;
- the year before the latest listed year.

The setup and the options reject all other years. An existing entry keeps its year, and the card can show the data of that entry.

## Select another year

Select an available year in the year menu, such as `25/26`. The selection stays in the browser.

<figure markdown>
  ![The school year menu with the automatic option and available school years.](../assets/images/selettore_anno.jpeg)
  <figcaption>Example 1. Select Automatico to follow the current school year, or select an available year.</figcaption>
</figure>

The card can load another year when you select it. It uses the existing login and keeps the data in cache for 30 minutes. The first load of an old year can take a few seconds.

A supported year does not need its own Voti sensor or a second integration entry. The card requests the year from the integration through the Home Assistant WebSocket connection. A Voti sensor of the student identifies the account.

If a refresh of that year fails, the card keeps the saved data and shows a warning. The integration waits five minutes before the next attempt. A successful refresh removes the warning.

Use one of these formats in configuration:

- `25/26`
- `2025/2026`
- `25` for a school year that starts in 2025

## When the card shows the year menu

The menu has the years of the Voti sensors of the student and the supported years from ClasseViva. **Automatico** shows the year that it selects, for example `Automatico (26/27)`.

| Condition | Year menu |
|---|---|
| The menu has more than one year. | The card shows the menu. |
| The menu has one year, and the card uses that year. | The card hides the menu. It shows the year of the data next to the title. |
| The menu has one year, `anno_scolastico` sets a different year, and the browser has no saved selection. | The card shows **Automatico**, the one year, and the different year. Use the menu to leave that year. |
| `selettore_anno` is `false`. | The card hides the menu. |

### Saved year that is not confirmed

A saved year can have no Voti sensor. The card then reads the list of years from ClasseViva before it uses that year.

If the list does not have the saved year, the card uses **Automatico**, also when you set `anno_scolastico`. With one year, the card then hides the menu.

The browser keeps the saved value. The card checks it again when you reload the page.

### ClasseViva returns no year

If ClasseViva returns no year, the menu has only the years of the Voti sensors. The card does not add other years. The rules in the table apply to these years.

If the Voti sensors also have no school year, the card shows no year menu:

- Without `anno_scolastico`, the card shows the data of the sensors without a school year.
- With `anno_scolastico`, the card shows a message. The message says that the year selection needs a Voti sensor with a school year.

If you set a year that has no Voti sensor, ClasseViva cannot confirm it. The card shows a message and no data for that year.

## Set a fixed year on one card

Set `anno_scolastico` to the year that the card must use at the start. This option does not disable the year menu. A selection in the menu, also **Automatico**, has priority over this option. The browser keeps the selection.

Set `selettore_anno` to `false` to hide the year menu. The card then uses only `anno_scolastico` and ignores a saved selection:

~~~yaml
type: custom:cvv-dashboard-card
account: student_one
anno_scolastico: "25/26"
selettore_anno: false
~~~

Keep the selector enabled if you want to change the year in the card.

If `selettore_anno` is `false` and you do not set `anno_scolastico`, the card uses the latest year of the Voti sensors. This year can be different from the year of today's date.

If the card cannot use the fixed year, it shows a message. It does not show the data of a different year.

## Multiple students

The browser keeps a separate year selection for each student, also in the full-screen student panel. If the saved year is not available for a student, the card uses **Automatico**, also when you set `anno_scolastico`. Add a separate entry for an account and year only if you need separate sensors and calendars.
