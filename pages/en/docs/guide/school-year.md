# Choose a school year

The school year starts on 1 September and ends on 31 August.

## Automatic year

Two settings select a year automatically. **Automatico** is a choice in the card menu. **Ultimo** is the year setting of an integration entry.

### Automatico in the card

**Automatico** selects the school year that contains today's date. If the year menu does not have this year, the card selects the latest year in the menu. The card does not examine the data to make this selection.

### Ultimo in the integration

**Ultimo** uses the latest school year that ClasseViva lists for the account. The integration reads the grades to find if this year has started.

| Answer of ClasseViva | Result |
|---|---|
| A valid answer, also with an empty list | The year has started. An empty list does not cause a change to the previous year. |
| A rejection of the grade request, for example error 422 | The year has not started. The integration can use the previous year. |
| A temporary error: no answer, error 408, 420, 429, or 5xx | This is not proof. The integration does not change its last decision. |
| Error 401 or 403 | This is not proof. The login or the access has a problem. |

If the current year already gave data, the card stays on the current year. A later rejection of the grade request does not change this.

At the start of a school year, **Automatico** and **Ultimo** can show different years. **Automatico** can open the new year before ClasseViva starts it. The integration does not replace a selected year with a different year. Select the previous year in the menu to see its data.

## Supported years

The card menu, the on-demand load, the setup, and the options use these years:

- the years that ClasseViva lists for the account;
- the year before the latest listed year.

The setup and the options reject all other years. An existing entry keeps its year, and the card can show the data of that entry.

## Select another year

The year menu appears when the card can use more than one year. Select an available year, such as `25/26`. The selection stays in the browser.

<figure markdown>
  ![The school year menu with the automatic option and available school years.](../assets/images/selettore_anno.jpeg)
  <figcaption>Example 1. Select Automatico to follow the current school year, or select an available year.</figcaption>
</figure>

The card can load another year when you select it. It uses the existing login and keeps the data in cache for 30 minutes. The first load of an old year can take a few seconds.

If a refresh of that year fails, the card keeps the saved data and shows a warning. The integration waits five minutes before the next attempt. A successful refresh removes the warning.

Use one of these formats in configuration:

- `25/26`
- `2025/2026`
- `25` for a school year that starts in 2025

## Set a fixed year on one card

Set `anno_scolastico` to the year that the card must use. Set `selettore_anno` to `false` to hide the year menu:

~~~yaml
type: custom:cvv-dashboard-card
account: student_one
anno_scolastico: "25/26"
selettore_anno: false
~~~

Keep the selector enabled if you want to change the year in the card.

## Multiple students

The browser keeps a separate year selection for each student, also in the full-screen student panel. If the saved year is not available for a student, the card uses **Automatico**. Add a separate integration entry for an account and year only when you need its sensors and calendars to stay separate.
