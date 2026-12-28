# Troubleshooting

## CVV Dashboard is not in the Marketplace

Open **Settings > Marketplace** and search for **CVV Dashboard**. Then follow [Install CVV Dashboard](../install/cvv-dashboard.md).

## The integration does not load

1. Confirm that Home Assistant runs version 2026.11.0 or later.
2. Open **Settings > System > Logs** and look for a CVV Dashboard error.
3. Confirm that the Marketplace completed the installation.
4. Restart Home Assistant after installation or an update.
5. Open **Settings > Devices & services** and check the integration entry.

## Login fails

- Check the user name and password in the ClasseViva app or website.
- Check the selected server. Use **web.spaggiari.sm** only for a school in San Marino. For all other schools, use **web.spaggiari.eu**. You can change the server in **Configure**.
- If the password changed, open the Home Assistant re-authentication prompt and enter the new password.
- ClasseViva can answer a login with error 422 although the password is correct.
- During data updates, the integration tries again. Data updates occur when an entry loads, at regular intervals and when you request new data. Read [A card view is empty](#a-card-view-is-empty).
- The integration asks for the password at the first data update after 3 hours of error 422.
- The first 422 answer starts the 3-hour tolerance. While it is active, the integration waits at least 25 minutes after a 422 answer before the next automatic login. This also applies to the retries during the start of Home Assistant. Many logins in a short time can block the IP address.
- After the 3 hours, the next data update can try the login, also less than 25 minutes after the last 422 answer. If the answer is still 422, the integration asks for the password.
- The pause also stops the logins of the noticeboard services, the attachment downloads and the web portal. These actions show an error. After the 3 hours, they still wait 25 minutes after a 422 answer.
- The 3 hours do not apply to the account forms. These forms add the integration, re-authenticate, or change the password, year or server in **Configure**.
- An account form shows an error immediately after a 422 answer. The message says that the credentials are wrong or the account is locked. One such result does not prove that the password is wrong.
- Each configured entry has its own 3-hour timer and 25-minute pause. Home Assistant keeps them only in memory. A restart of Home Assistant or a reload of a loaded entry clears them. The next 422 answer starts them again.
- Do not repeat failed logins. Many failed attempts can block the account for about 60 minutes.
- A connection or API key error can require a newer CVV Dashboard release. Check **Settings > Updates** for an update.

## The card shows a configuration error

Update CVV Dashboard to the latest version that the Marketplace offers, then reload the browser page. Version 0.4.3 added a fix for early or partial Home Assistant data during the first page load.

If you use a manual `panel_custom` entry, update the version value in `module_url` and reload Home Assistant. The old `panel_custom` entry can conflict with the automatic sidebar option when both use the same path.

## A card view is empty

- Confirm that the selected student has data for the selected year.
- At the start of a school year, select the previous year in the menu. Read [School year](school-year.md).
- Set the correct `account` value when you configure more than one student.
- Request new data:
    - In the Bacheca view, select **Aggiorna**. A combined card also has this view.
    - In other views, or without this button, run the `cvv_dashboard.aggiorna` action. Read [Services](calendars-services.md#services).
    - To refresh only one entry, give its `entry_id`. Without `entry_id`, the action refreshes all the entries that you can read.
    - For a year that differs from the year of the entry, give `entry_id` and `anno`. Then reload the browser page.
    - Read [The `entry_id` and `anno` fields](calendars-services.md#the-entry_id-and-anno-fields).
- Some data appears only after the school publishes it.

## Check the read button of a note

The read request uses an unofficial route. Use this procedure to check it with your account.

**Warning:** a click on **da leggere** records the note as read on ClasseViva.

1. Add these lines to `configuration.yaml`:

    ```yaml
    logger:
      logs:
        custom_components.cvv_dashboard: debug
    ```

2. Restart Home Assistant.
3. Select **da leggere** on one unread note.
4. Make sure that the ClasseViva website shows the same note as read.
5. If a past school year has an unread note, select that year and do steps 3 and 4 again.
6. Open the Home Assistant log and find the line `Lettura nota:`.

The line shows the server, the note type, the HTTP status and the field names of the response. It shows no note text and no identifier. Other debug lines can contain personal data. Remove the new lines from `configuration.yaml` after the check.

## No yellow update alert appears

The alert needs Home Assistant 2026.11.0 or later, an administrator account, and an update for CVV Dashboard in the Marketplace. CVV Dashboard 0.4.22 and earlier versions do not read the Marketplace. Check **Settings > Updates** for those versions.

## Get more help

Read the [Home Assistant logs](https://www.home-assistant.io/docs/configuration/troubleshooting/) and create a [GitHub issue](https://github.com/Sythos/Classeviva-Dashboard/issues) if the problem remains. Remove user names, passwords, tokens, student names, and school data before you share logs or screenshots.
