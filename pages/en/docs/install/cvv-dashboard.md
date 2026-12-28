# Install CVV Dashboard

Use the Home Assistant Marketplace to install CVV Dashboard. The integration also installs the Lovelace card. You do not need to add a separate card resource.

## Download CVV Dashboard

1. Open **Settings > Marketplace**.
2. Find **CVV Dashboard**.
3. Open the item and select **Install**.
4. Restart Home Assistant.

You can also use the [My Home Assistant link](https://my.home-assistant.io/redirect/hacs_repository/?owner=Sythos&repository=Classeviva-Dashboard&category=integration) to open CVV Dashboard in the Marketplace.

!!! warning "Login requirement"

    CVV Dashboard uses the standard ClasseViva user name and password. It works only if your school allows this login method. It does not work if your school requires SPID or CIE.

## Add the integration

1. Open **Settings > Devices & services**.
2. Select **Add integration**.
3. Search for **CVV Dashboard**.
4. Enter the ClasseViva user name and password.
5. Keep the year set to **Ultimo** to use the latest school year that ClasseViva lists. The integration reads the grades to find if that year has started. If ClasseViva rejects this request, the integration can use the previous year. **Ultimo** is an integration setting. It is different from **Automatico** in the card menu. **Automatico** selects the year of today's date, or the latest year in the menu. See [Choose a school year](../guide/school-year.md). You can change the year later.
6. Keep the server set to **web.spaggiari.eu**. For a school in San Marino, select **web.spaggiari.sm**. No test with a real account confirms the `.sm` server. You can change the server later.

    If you change the server, the integration creates new entities and a separate grade history. The old entities stay without data. Delete them. Then check the entity IDs in your dashboards and automations.

    Each configuration uses only one server. It does not read the data of the `.eu` portal and the `.sm` portal together. The selected server gives the data of that portal only. The selection does not change with the student. The portals do not merge.

    If the students use different portals, add the integration one time for each portal. Use the account of that portal and select the correct server in each configuration.

7. Submit the form and wait for Home Assistant to check the account.

Home Assistant stores the user name and password. CVV Dashboard keeps the access token in memory. It renews the token when it expires. Data refreshes every 30 minutes.

## Show the student panel

To add **CVV Dashboard** to the Home Assistant sidebar:

1. Open **Settings > Devices & services**.
2. Select **CVV Dashboard**.
3. Open **Configure**.
4. Enable **Show in the sidebar**.

Enable this option for one instance only. The panel can show all configured students.

## Update the integration

Open **Settings > Updates**, select **CVV Dashboard**, and install the offered update. Restart Home Assistant when it asks you to do so.

A yellow **!** can appear before a student name. It means the Marketplace reports an update for CVV Dashboard. Select the symbol to open **Settings > Updates** (`/config/updates`). The symbol does not install the update. The symbol appears only when the Marketplace reports an update and the Home Assistant user has administrator access.
