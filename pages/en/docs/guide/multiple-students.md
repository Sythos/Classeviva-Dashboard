# Use CVV Dashboard for two or more students

Add one integration entry for each student. Each entry has its own sensors and calendars. The card can then show one student or a group.

## Find the account value

The `account` option uses the student part of a CVV Dashboard entity ID. The card selects only the sensors with exactly this student part. A part of the name does not match. To find it:

1. Open **Developer tools > States**.
2. Find a sensor that starts with `sensor.cvv_dashboard_`.
3. Use the student part shown in that entity ID as the `account` value.

### Students with the same first name

Home Assistant adds a suffix such as `_2` to the entity IDs of the second student. Do not use this suffix as the `account` value. Use the device ID:

1. Open **Settings > Devices & services > Devices**.
2. Open the device of the student.
3. Copy the last part of the page address after `/config/devices/device/`.
4. Use this device ID as the `account` value.

The device ID selects all school years of that student. The name alone selects only one of the two students.

The visual card editor can offer school years from configured Voti sensors. It does not select the account. Set the account value in YAML.

## Show students on a Lovelace dashboard

Use a Grid card and add one CVV Dashboard card for each student. Add more cards for larger groups.

~~~yaml
type: grid
columns: 2
square: false
cards:
  - type: custom:cvv-dashboard-card
    account: student_one
    vista: combo
  - type: custom:cvv-dashboard-card
    account: student_two
    vista: combo
~~~

This example shows two student cards on the same dashboard:

<figure markdown>
  ![Two CVV Dashboard cards on one Home Assistant dashboard, one for each student.](../assets/images/panoramica.jpeg)
  <figcaption>Example 1. Each card shows the data for one student. You can place cards for more students in the same dashboard.</figcaption>
</figure>

You can set a different `vista` on each card. For example, show `agenda` for one student and `voti` for another.

## Use the full-screen student panel

Enable **Show in the sidebar** in one integration entry. The panel shows all configured students. Select a student name to open that student's data. Home Assistant remembers the selected student in the browser.

To choose the student order or set display names, add a `studenti` list to a manual `panel_custom` entry:

~~~yaml
panel_custom:
  - name: cvv-dashboard-card-panel
    url_path: cvv-dashboard
    sidebar_title: CVV Dashboard
    sidebar_icon: mdi:school
    module_url: /cvv_dashboard_static/cvv-dashboard-card.js?v=0.4.26
    config:
      vista: combo
      studenti:
        - account: student_one
          nome: Student One
        - account: student_two
          nome: Student Two
~~~

Replace the account values with the values from your entity IDs or with device IDs.

The panel shows each student with the same first name. It adds a number to a name that occurs again, for example **Luca 2**. To set a different label, use `nome` or rename the device of the second student. Change `v=0.4.26` to the installed version after an update so the browser loads the current card file.

If you omit `studenti`, the panel shows all configured accounts in alphabetical order. Do not use both the automatic sidebar option and a manual panel with the same path.

## Update alert

A yellow **!** can appear before the student name on each card and in the student selector. Select it to open **Settings > Updates**. The Marketplace must report an update, and the Home Assistant user must have administrator access.

## Separate academic years

You do not need a second integration entry only to look at another year. Use the year selector. Add another entry for the same account only when you need separate sensors and calendars for a specific year.
