# Install CVV Dashboard

Use HACS to install CVV Dashboard. The integration also installs the Lovelace card. You do not need to add a separate card resource.

## Download CVV Dashboard

1. Open **HACS** in Home Assistant.
2. Search for **CVV Dashboard**.
3. Open the item and select **Download**.
4. Restart Home Assistant.

You can also use the [My Home Assistant link](https://my.home-assistant.io/redirect/hacs_repository/?owner=Sythos&repository=Classeviva-Dashboard&category=integration) to open CVV Dashboard in HACS.

!!! warning "Login requirement"

    CVV Dashboard uses the standard ClasseViva user name and password. It works only if your school allows this login method. It does not work if your school requires SPID or CIE.

## Add the integration

1. Open **Settings > Devices & services**.
2. Select **Add integration**.
3. Search for **CVV Dashboard**.
4. Enter the ClasseViva user name and password.
5. Keep the year set to **Ultimo** to use the latest school year that ClasseViva lists for the account. The integration checks the grades to see if that year has started and can use the previous year if the grade request is rejected. **Ultimo** is an integration setting, separate from **Automatico** in the card menu (which selects the year containing today's date, or the latest year in the menu). See [Choose a school year](../guide/school-year.md). You can change it later.
6. Keep the server set to **web.spaggiari.eu**. For a school in San Marino, select **web.spaggiari.sm**. No test with a real account confirms the `.sm` server. You can change the server later.

    Each configuration uses only one server. It does not read the data of the `.eu` portal and the `.sm` portal together. The selected server gives the data of that portal only. The selection does not change with the student. The portals do not merge.

    If the students use different portals, add the integration one time for each portal. Use the account of that portal and select the correct server in each configuration.

7. Submit the form and wait for Home Assistant to check the account.

Home Assistant stores the user name and password. CVV Dashboard keeps the access token in memory. It renews the token when it expires. Data refreshes every 30 minutes.

## Show the student panel

To add **CVV Dashboard** to the Home Assistant sidebar:

1. Open **Settings > Devices & services**.
2. Select **CVV Dashboard**.
3. Open **Configure**.
4. Turn on **Mostra nel menu laterale**.

Turn this option on for one instance only. The panel can show all configured students.

## Update the integration

Open HACS, select **CVV Dashboard**, and install the offered update. Restart Home Assistant when HACS asks you to do so.

On a version that supports this function, a yellow **!** can appear before a student name. It means HACS reports an update for CVV Dashboard. Select the symbol to open the Home Assistant Updates page at **Settings > Updates** (`/config/updates`). The symbol does not install the update. The symbol appears only when HACS is installed, HACS reports an update, and the Home Assistant user has administrator access.
