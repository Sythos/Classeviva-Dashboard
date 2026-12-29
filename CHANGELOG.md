# Changelog

All important changes to this project are in this file.
Each section has the version number and the date of the release.

## 0.4.26 - 2026-12-28

### Changed

- Each tab of the card now has a clear name for screen readers at every width.
- The tabs now show the selected view to assistive technology.
- The arrow keys, Home, and End now move between the tabs. The focus stays on the selected tab.

### Fixed

- The card now reads a school year without a local sensor again when the server cache expires.
  If this read fails, the card keeps the data and shows that the data is not current.
- An open card now shows the new date in Agenda and Compiti after local midnight.
  A sensor update is not necessary.
- The student panel now shows two students with the same first name.
  The card uses the device to keep the data of each account apart.
- The `account` option of the card also accepts a device ID.
- The school year now changes at midnight of 1 September in the Home Assistant time zone.
  The time zone of the host process has no effect on the setup list or on the Agenda dates.
- When the card data command is not available, the card now uses only sensors of the selected account and year.
  A section without the year attribute, such as Bacheca or Colloqui, shows as not available.
- Agenda and Compiti now show a warning when the integration removes an invalid row.
  The valid rows stay visible.
- The release workflow now publishes the archive only after all validation checks pass for the tag commit.
- After a version tag, the Pages deploy now builds the guides from the immutable tag commit SHA.
  The site records this SHA in `source.txt`.
  The workflow does not let an older source replace a newer site.
- The guides now state that the **Aggiorna** button is only in the Bacheca view.
  For other views, they explain the `cvv_dashboard.aggiorna` action.
- On a narrow card, the tab row now scrolls to the selected tab.
  New data does not move the tab row.
- The portal server is now part of the account identity and of the grade history.
  Equal student numbers on the `.eu` and `.sm` servers no longer collide.
- An existing `.sm` configuration moves to the new identity one time. It keeps its entities and first-read dates.
- A server change in **Configure** now creates new entities and a separate grade history.
  The old entities stay, but they get no data.

## 0.4.25 - 2026-12-24

### Changed

- The Agenda view, the Agenda sensor, and the Agenda calendar now show the homework of the family portal.
  Each homework appears one time.
- A failed homework read now also marks the Agenda data as not complete or not current.

### Fixed

- The integration now reads the Agenda from the new ClasseViva portal interface.
  A good read no longer shows a warning about incomplete data.

## 0.4.24 - 2026-12-24

### Changed

- For retained data (`conservato`), the card now shows a neutral information message.
  The message does not use the warning colour.
- The Bacheca, Note, Scrutini, and Assenze views now show the `errore` warning in the warning colour.
- The help of the services is now in English. Home Assistant shows the Italian text to Italian users.
- The English guides use simpler sentences. The Italian guides agree with them.
- The English guides now use the label **Show in the sidebar** of the English options form.
- The README now has only Italian text.
- New tests compare the English guides, the Italian guides, and the help of the services.
- The guides now explain the received date of a grade and its limits.
- The Agenda sensor has the new attribute `agenda_revisione`. It changes when the Agenda data of the card changes.
- The Voti, Bacheca, Note, Scrutini, Colloqui, and Assenze sensors have a new revision attribute.
  The attribute changes when the card data of the sensor changes.

### Fixed

- The guides now give the exact meaning of the state `errore`.
  The last read failed or is incomplete, and no earlier data replaces it.
  Current rows can be incomplete. Without rows, no usable data is available.
- The Agenda and homework views now show a warning about incomplete data for such rows.
- The Agenda no longer reports `ok` when the current year read fails and REST rows remain.
- A data update can no longer change a notice that you read back to unread.
  The read action and the data update now run one after the other.
- The read action of a notice now tries a second server only after the first server refuses the request.
  It does not send the request again after an uncertain result.
- The card now ignores the late answer or error of an old data request.
  It also requests the data again after a sensor is temporarily missing.
- The card now finds each sensor by the exact end of its ID.
  A student name that contains `voti`, `media`, or `note` does not change the sensor type.
  If you use a custom sensor ID, set it in the card configuration.
- The card now updates all these sections after a change outside the limits of the sensors.
- The Agenda card now updates after a change outside the 50 events of the sensor.
  It also updates after a change at the end of a long note.
- The help of the card editor now agrees with the year selection of the card.
- The README and the guides now give the correct rule for a year menu with one year.
  They also explain an unavailable saved year and a year without its own sensor.
- The Colloqui view now shows one row when the two portal sources contain the same booked talk.
- The two rows merge only with the same talk ID, date, start time, and end time.
- The noticeboard services and the attachment downloads now obey the login pause after a 422 answer.
- A web grade with a date that does not exist, for example 31/02, now causes a warning.
  The integration keeps the previous grades. Without previous grades, it shows the valid grades.
  It saves no received date from such a page.
- The web portal login now needs a 2xx HTTP status and the boolean value `true`.
- Account data that is not valid does not cause an error after the web portal login.
  The web portal login obeys the same pause.
- Concurrent requests of one account now make only one login.
- Setup, options, and reauthentication now show the connection error after a login timeout.
  The same applies to a timeout of the school-year portfolio.
- A 422 answer now removes the token of each school year of the account.
  A historical year cannot restore an old token.
- A new login try inside a request now obeys the login pause.
- A card view no longer shows an empty list for a missing or unavailable sensor.
  The view shows that the data are unavailable or possibly old.
- The Bacheca card now shows **Carica testi** when a valid notice has only a saved text.
- The button does not count archived notices or repeated titles. The portal cannot give their text.
- A numeric grade now counts only from 0 to 10, for web grades and REST grades.
  The averages do not use a value that is not finite or not in this range.
  The grade stays in the list with its text. For example, `10+` and `0-` do not count.
- Colloqui and Bacheca rows with the same ID now open and close independently.

## 0.4.23 - 2026-12-23

### Changed

- CVV Dashboard now requires Home Assistant 2026.11.0 or later.
- The yellow update alert now reads the Home Assistant Marketplace. It no longer reads HACS.
- The guides now describe installation and updates with the Marketplace.
- The guides now state that `massimo` changes the display scale in the Medie view and in the Voti view.
- All sensors and card views now use the state `conservato` for data from an earlier read.
  The state `errore` now shows a failed or incomplete read without earlier data.
  Rows of the current read can be incomplete. Check your automations that read these states.
- The guides now describe the data load and the read confirmation of `leggi_comunicazione` as separate steps.

### Fixed

- The Bacheca, Assenze, and Colloqui views now mark old data after a failed update.
- A read of a note or a notice no longer makes old data look current in a sensor.
- One invalid notice row from the portal no longer stops the load of the other notice texts.
  The card now shows when the load is partial or fails.
  The action `carica_testi_bacheca` then also returns `scartate` or `errori`.
- The Colloqui view now labels a talk time when the other time is unknown.
  It shows `Inizio` for a start time and `Fine` for an end time.
- A valid grade of the current school year now keeps that year after a later error 422 for the grades.
  The grade needs a date in that year and a numeric value or a label.
- A notice preview now uses the text of the current answer before the saved text.
  The integration uses a saved text only for a notice with the same code, ID, date, and title.
- The command that loads the notice texts can now replace a saved text with the portal text.
- The command that loads the notice texts now uses the school year that the card shows.
  In the Automatic mode, it can now use the server of the previous year.
- Homework rows with linked IDs now show as one task. The order of the rows does not change the result.
- A homework ID with a wrong type or format no longer joins two different tasks.
- The card now shows an average of zero as a valid value. An invalid average stays unavailable.
- The integration now saves the first-read dates again after a failed save. The first date of each grade does not change.
- The Agenda card and the calendars now show an event on the same local day and time.
  A time with an offset changes to the Home Assistant time zone. All-day events keep the written day.
- The Agenda and homework views now find today in the Home Assistant time zone, not in the browser time zone.
- The Automatic school year now uses the same Home Assistant date as the Agenda view.
- The sensors `Media` and `Voti` have the new attribute `stato_dati`.
  The value `conservato` shows grades from an earlier read. The value `errore` shows that no grades are available.
- The Medie view and the Voti view now show a warning for grades from an earlier read.
- A failed first read of the grades no longer shows as a year without grades.
- Grades of a different school year no longer make a failed web read look successful.
  The status now uses only the REST grades of the selected school year.
- A failed update stays visible after you read a note or a notice.
  The sensors `Media` and `Voti` and the card keep the status until the next successful update.
- The card now forgets an opened notice when you change the view, the student, or the school year.
  A read notice does not stay in the unread-only list after you return.
- A late answer for an opened notice does not change a different view.
- An invalid homework publication date no longer stops the drawing of the card. The card hides only that date.
- An invalid end date in a REST Agenda row no longer removes the row.
- One homework task from the portal and from the Agenda now shows one time.
  The two sources now use the same ID rule.
- The Agenda, the homework list, and the calendars now use one rule for all-day events.
  A text flag such as `"false"` no longer makes an event all-day.
  A missing flag keeps the time of the event.
- An expanded notice or booked talk now stays open only in its view, student, account, and school year.
  A row without an ID keeps its state when the order of the rows changes.
- The card no longer asks for a meeting link for a row that you did not open in the current view.
- A late answer for a meeting link or a note does not change the data of a different student or year.
  An all-day event no longer shows the time `00:00` in the card.
- The read service now always sends a request to the portal. A cached notice text does not mark a notice as read.
- The read service now gives a clear error for a failed login or a timeout. The notice state does not change.
- The card now sends the displayed school year when you open a notice of a configured year.
  Two school years with the same publication ID no longer cause an error.
- The averages of the REST grades now use only the grades of the selected school year.
- The grade sensors now use only the grades of the selected school year for counts, averages and lists.
- The REST grades now also give the subject averages, the period averages, and the low grade count.
- A REST grade below 6 counts as a low grade.
- The integration now ignores a REST grade row with an unsafe number, for example a boolean or `NaN`.
- A very large number in a REST grade no longer stops the update.
- The help of the Account field now says that a school year always needs an account.
- Absences and lessons with the same hour are now sorted by the minutes.
- A lesson with an impossible or absent date is now ignored. The valid lessons stay.
- A lesson row with an unreadable field no longer makes the full answer invalid.
- A lesson list with only invalid rows is now an error. The last good list stays.
- The unread counter, the notice list, and the automatic text read now use the same read status.
- A calendar event that ends at the current time is no longer the current event.
- The integration reads a notice text automatically only if the notice is certainly read.
- A notice with an absent or unknown read status does not count as unread. You can still open it.
- The string value `false` no longer counts as read.
- A notice text that is not a string makes the noticeboard read invalid. The card still loads.
- A teacher name that is not text no longer stops the homework calendar.
- A passive check now confirms a note read only with the row that has the same event code and ID.
- A different note or the length of the list cannot confirm a read.
- The result is uncertain if that row is missing or if the rows with that ID disagree.
- An invalid REST grades answer no longer shows that the new school year has started.
- The integration then keeps the data of the previous year and continues to read it.
- A temporary failure to load a school year now has its own error code.
- The card then asks for the year again after the server pause.
- An unsupported year or a refused password starts no automatic request.
- An absence record without a valid date is now ignored. The valid records stay.
- An absence list with only invalid records is now an error. The last good list stays.
- Only the values `true` and `false` of the register give a confirmed justification state.
- All other values show as `Stato non confermato`. The text `false` no longer shows as justified.
- The absence counter does not include these records. The new attribute `non_confermate` counts them.
- In Automatic mode, the card now selects the year again after it gets the list of years.
- The card requests a newer year before it shows data. The year menu and the data show the same year.
- A valid empty notes page or report page now removes the old rows of that school year.
- A failed request or an unknown page keeps the old rows. The sensors `Note` and `Scrutini` show `stato_dati: errore`.
- The card shows a warning for such rows. It does not show an empty list after a failed read.
- A notes page or a report page with an HTTP error status is now a failed read.
- An invalid homework row from the portal no longer hides the valid Agenda copy.
- A homework row must have a real date and a subject or a text.
- A homework answer without a usable row shows as a data error. The saved rows stay.
- The Colloqui view no longer reads the values `false` and `0` as a booking.
- A free slot no longer gets the booking flag of its frame. Only a flag of that slot marks it as booked.
- An empty first grade page of the web portal now saves an empty first-read baseline.
- A grade that appears later gets the date of its first read.
- A grade page with an HTTP error status is now a failed read.
- The card editor now shows the configured year when no sensor has that year.
- The editor marks this year as configured and not confirmed. You can then select `Automatico`.
- The service `leggi_comunicazione` with `anno` now uses only the notices of that school year.
- It does not mark a notice as read if the date is missing, not valid, or outside that year.
- It also stops if more than one notice has the same ID.
- The cache of notice texts now uses the event code and the ID.
- The integration now checks each level of the teaching material answer.
- It skips an invalid teacher, folder, or item and keeps the valid ones.
- The sensor `File Docenti` has the new attribute `stato_dati`. The value `errore` shows a failed or invalid read.
- After such a read, the sensor keeps the previous list of the same year.
- A valid empty answer now removes the old list.
- A malformed note row in the REST answer no longer stops the notes sensor or the card.
- The integration skips that row and keeps the valid rows. It writes a warning in the log.
- A note answer without a usable row shows as a data error, not as an empty list.
- A failed refresh of a school year on demand now starts a pause of five minutes, also with saved data.
- The card keeps the saved data and shows a warning with the time of the last successful refresh.
- After the pause, the card asks for the data again. A successful refresh removes the warning.
- The service `aggiorna` now reads a school year on demand only one time for each action.
- For such a year, the service also obeys the pause of five minutes after a failed refresh.
- The setup and the options now accept only the school years that the card can request.
- These years are the portfolio years and the year before the latest one. Existing entries keep their year.
- A card without an account filter requests a listed year for the account that gave the list.
- The guides now describe the Agenda dates of a completed school year and the separate rule for homework.
- The guides now explain that Agenda does not contain every homework item of the family portal.
- The Validation badge in the README now shows the daily validation run of the `main` branch.
- The pull request checks no longer read the live badge service. The optional workflow `Badge` does this check.
- The guides and the README now give the correct sources of the Agenda and Compiti calendars.
- The Lovelace installation guides now list `assenze` as a value of `vista`.
- The grade rows and all average values now come from the same read.
- A new grade list without a grade for the average no longer shows an old average.
- After a failed grade read, the integration keeps the full previous grade data.
- A valid empty grade page now removes the old grades of the same year.
- The first login answer 422 starts a tolerance of three hours.
- While the tolerance is active, the integration waits at least 25 minutes after a 422 before an automatic login.
- After the tolerance, the next data update can try the login before the 25 minutes end.
- If the answer is still 422, the integration asks for the password.
- The Agenda and homework views show a warning when saved rows remain after a failed refresh.
- A change of only the Agenda status now redraws the card.
- A malformed row in the REST answer for the grades or the agenda does not stop the update.
- The integration skips that row and keeps the valid rows. It writes a warning in the log.
- The integration also writes a warning when it cannot use the full answer.
- The grades of the previous school year no longer stay in the data of the current year. Select the previous year to see them.
- The card sends the selected school year with each data request.
- The card keeps a separate school year for each student, also in the side menu page.
- The card checks a saved year before it uses the year. If the year is not available, the card uses Automatic.
- The year menu stays visible when the card cannot show the selected year.
- Select the year again in the side menu page. The card does not use the old shared selection.
- A short notice keeps its links active. You do not need to expand the notice.
- The card opens a notice of a school year that is loaded on demand. It sends the entry and the year separately.
- The service `leggi_comunicazione` accepts the optional field `anno`. It needs `entry_id`.
- A school year that you open in the card can now start the password request after three hours of 422 answers.
- A failed request for that year does not restart the three-hour wait.
- A fixed school year no longer reads the current server when the portfolio does not confirm the year.
- The update of a fixed year fails and keeps the previous data if the portfolio is empty or not available.
- The setup and the options reject a school year that the portfolio does not confirm.
- A note read is uncertain when the portal answer does not contain the ID of the note.
- A note stays unread when the answer has no text and the new list shows the note as unread.
- Errors of the web login and of the previous-year sign-on do not contain remote text or addresses.
- These errors keep the HTTP status and the type of the exception for diagnosis.
- A malformed item in the noticeboard answer does not stop the update of the other data.
- The sensor then keeps the last good noticeboard list and sets `obsoleto` to true.
- A lesson answer with an error object or a wrong type is a failed read. It is not an empty list.
- After a failed read, the integration keeps the last good lesson list of the same school year.
- The lesson sensor and the lesson calendar show the school year and the status of the list.
- An HTTP error or an invalid answer of the web agenda is a failed read. It is not an empty agenda.
- After a failed read, the integration keeps the last good agenda if REST gives no events.
- The card shows that the noticeboard is not available after a failed first read.
- The card shows a warning above an old noticeboard list.
- The update button stays available when the noticeboard list is empty.
- A noticeboard list request without an answer stops after 10 seconds. The other data stays available.
- The Colloqui view shows a warning when a read fails and saved rows remain.
- The view then does not show a saved free slot as available.
- An unread notice keeps its read button after the card loads its text.
- The guides now describe the automatic school-year selection correctly.
- The guides and the README now describe the label of the active tab on narrow cards.
- The Agenda does not accept an event with a date that is impossible or has a wrong format.
- The Agenda keeps the valid events when other events in the same answer have an invalid date.
- A malformed or slow notice text answer no longer stops the update. The notice stays in the list without its text.
- The guides now explain the service fields `entry_id` and `anno`. They give an example for each service.
- A failed read of the first-read store no longer replaces the saved grade dates with a new baseline.
- The grades then show no received date. The next update reads the store again.
- The Colloqui view does not accept an impossible time, for example `29:70`.
- The integration does not read the day and the month of a date as a time.
- A free slot does not get the start time or the end time of its frame.
- A booked talk with an unknown start time or end time shows as partial data.
- The changelog no longer contains a second copy of the versions 0.4.15 to 0.1.0.
- The validation and the release notes command now fail if a version has more than one heading.

## 0.4.22 - 2026-12-21

### Changed

- The card keeps the complete data of the integration when a sensor is selected in the card configuration.
- The card requests the configured school year from the server at startup when no local sensor has that year.
- This also works when `selettore_anno` is `false`. The server still validates the year.
- An absence answer that is text or has an unsupported shape is an error. It is not an empty list.
- After a failed read, the card keeps the last good absence list of the same school year and shows a warning.
- The absence sensor shows the data status and the year of the absence list.

### Fixed

- The integration adds portal text to a notice only when the title identifies one notice in the REST list and one in the portal list.
- Two entries of the same student and school year share one first-read tracker. A grade keeps its first-read date.
- Report downloads use safe content types, response headers, and file names.
- The noticeboard buttons "Carica testi" and "Aggiorna" act only on the selected student and school year.
- The services `carica_testi_bacheca` and `aggiorna` accept the optional field `anno`. It needs `entry_id`.
- The card shows the new data after "Carica testi" or "Aggiorna" on a year that is loaded on demand.
- "Carica testi" reads the notice texts from the server of the selected school year.
- A valid empty noticeboard answer clears the old notices and the unread count.
- After a failed or invalid noticeboard answer, the sensor keeps the last good list and sets `obsoleto` to true.
- Report download links use a stable reference of the report. A list change does not select another report.
- A duplicate booked talk row can add a missing message or meeting link to the first row.
- The newest school year is the greatest valid year of the portfolio, in any order.
- A portfolio year outside 2000 to 2099 is ignored.
- An empty or failed portfolio answer clears the year and the historical server together.
- The calendar excludes events that only touch the start or the end of the requested range.
- The calendar returns events in order of start time.

## 0.4.21 - 2026-12-18

### Changed

- The list "Ultimi voti" shows the date of the first read of a grade, not a registration date.
- The text is `[Voto ricevuto il: gg/mm/aaaa]`. If the integration has no date, the card shows no text.
- The integration records the date when a new grade first appears in a complete web update.
- The first complete update of a student and school year is a baseline. Its grades get no date.
- The date is not a date of ClasseViva. The date is not the time when the teacher saved the grade.
- The integration saves only opaque keys and dates in a Home Assistant store. It saves no grade.
- A grade without a unique identity gets no date. A REST grade gets no date.
- The integration writes one log record for each new grade. The record has no name, subject or grade value.
- The parser does not read the `data_registrazione` attribute any more.

## 0.4.20 - 2026-12-18

### Added

- The list "Ultimi voti" shows the registration date after the subject name.
- The text is `[Registrato il: gg/mm/aaaa]`. If the date is missing or not valid, the text is `[Registrazione precedente]`.
- The grade badge keeps the date of the grade, and the order does not change.
- The known portal page does not show a registration date. The date appears only when the portal gives it.

## 0.4.19 - 2026-12-11

### Added

- The setup and the options have a server setting. The default value is `web.spaggiari.eu`.
- The second value is `web.spaggiari.sm` for a school in San Marino.
- The login, the data requests, the web portal and the card use the selected server.
- A configuration from an earlier version continues to use `web.spaggiari.eu`.
- No test with a real account confirms that the `.sm` server works.
- The documentation states that each configuration uses only one server.
- The documentation describes a family with students on different portals.

### Fixed

- An unexpected login answer now shows a connection error or an authentication error, not "Unknown error".
- The login error messages do not contain the response body.
- The automatic year setting uses only the current school year after the register starts that year.
- A current year with no grade no longer shows the data of the previous year.
- A request that fails no longer reads the previous year. The integration keeps the last good data.
- The integration uses the previous year only when the register refuses the new year.
- A year that already gave data stays the current year when the register refuses it later.
- The card shows the year of the data when the year menu shows another year.

### Tests

- New tests use made-up responses for the server setting, the requests and the card.
- New tests use made-up unexpected login answers.
- New tests use made-up responses for the school year of the data.

## 0.4.18 - 2026-12-03

### Added

- The Annotazioni view shows a `da leggere` button for an unread note that the integration can identify.
- Warning: a click on the button records the note as read on ClasseViva.
- The card shows the text and updates the unread count after the portal confirms the read.
- The automatic update never records a note as read.
- The integration checks the note list before each request. It never repeats a request automatically.
- The new WebSocket command needs the read permission for the Notes sensor of the student.
- The request uses an unofficial REST `w1` route. No test with a real family account confirms this route.
- Only an HTTP 200 response with the note event confirms a read.
- The debug log shows the server, the note type, the HTTP status and the response field names of a note read.
- This log line contains no note text and no identifier. The troubleshooting page gives the check procedure.
- The integration manifest declares the category `productivity_information`.

### Tests

- New tests use made-up pages and responses for success, rejection, timeout, double click, year selection and permissions.
- A new test checks the category and the key order of the integration manifest.

## 0.4.17 - 2026-11-18

### Fixed

- A booked talk uses its `talkId` as the row ID. The `frameId` is a separate field `frame_id`. Several talks of one frame no longer share an ID.
- The service removes repeated booked records. The key is the `talkId`. Without a `talkId`, the key is the teacher ID or teacher name, the date, start time, end time and slot position.
- A record without a `talkId` and without a teacher ID or name is never removed.
- A record without a `talkId` and without a date and time is never removed.
- The booked-talk count matches the rows after the removal.

### Tests

- New tests use made-up records for repeated and distinct booked talks, and for the open state of one card row.

## 0.4.16 - 2026-11-17

### Fixed

- The read of a noticeboard item tries the current server when a past school year is fixed. The noticeboard is global and lives on the current server.
- A failed read does not mark the item as read. The service returns an error.
- The card compares the student name in a sensor ID for equality. The account `anna` no longer selects the sensors of `giovanna`.
- Year discovery, year selection, remote-year lookup and entity lookup use the same exact match.
- The card sends the entry ID of the selected student when it opens a notice. The Bacheca attributes have a new entry_id value.
- The service leggi_comunicazione reads only the selected entry. It returns an error if the notice is not in that entry.
- The service returns an error when two or more entries exist and the call has no entry_id.

### Security

- The download view checks the read permission of the user for the sensors of the selected student. It returns an error 403 when the user has no permission.
- The services `leggi_comunicazione`, `carica_testi_bacheca` and `aggiorna` check the same permission. Without an `entry_id`, they act only on the students that the user can read.
- A call without a user, for example from an automation, is not filtered. Administrators keep full access.

### Tests

- New tests cover a fixed past year, a historical 404, a response from the current server, and the cache path.
- New tests cover allowed and denied access with two students.
- New tests use the accounts `anna` and `giovanna` in both sensor orders. Each panel shows only the data of the selected student.
- New tests run the download view and the three services with made-up users. They check that a denied user gets no file and no message text.

## 0.4.15 - 2026-11-16

### Tests

- The tests of the Colloqui view cover all frame ranges of the school day, with frames of 4 and 5 slots.
- A new test checks that every time in a row exists in the response. The code never computes or rounds a time.

### Fixed

- A booked talk in the Colloqui view shows the time of its slot. It no longer shows the time of the frame.
- A booked talk without a valid slot time has an empty time and the status partial data. It does not show the frame time.
- The Colloqui view reads each free slot of the form pos and time. It shows one row for each free slot.
- A frame with an empty list of free slots gives no row. A frame without a list of free slots still gives one row.
- The limit of rows in the entity attributes applies to the free rows only. A booked row is never cut.

## 0.4.14 - 2026-11-12

### Added

- A booked row in the Colloqui view shows the message of the teacher and the message of the parent. Each message has a sender label.
- A message shows as plain text. A valid http or https address in a message is a link. It opens in a new tab after the user selects it.
- The card gets the messages from the existing authenticated command, only when the user opens the row. The messages are not in the entity attributes and not in the Recorder.
- The integration reads only the fields `teacherMsg` and `myMsg` of a booked talk. It still does not read the field `message`.

### Fixed

- A message link keeps a closing parenthesis or a query character that is part of the address.
- The Colloqui view reads the mode of a talk with one rule for available slots and booked talks.
- The field flagByDist has priority over the generic fields. The generic field type is the last one.
- A mode value that the parser does not know stays unknown. It does not become in presenza.
- The confirmed structure of a booked talk has only the field flagByDist, a boolean. The value true means a distanza. The parser also reads the text values true and false of this field. The parser does not accept numbers for the mode.
- The debug log shows the name and the type of each mode field. It never shows a value.
- A comparison with the same booked talk in ClasseViva and Home Assistant is still pending. It needs a real account.

## 0.4.13 - 2026-11-12

### Fixed

- A booked talk is one complete row in the Colloqui view. The row shows the date, the booked time range, the teacher, and the subject.
- The status Prenotato is bold green and at the far right of the row. It does not use a separate line.
- A booked row keeps the known fields when the parser cannot read the date. The row shows the status Prenotato (dati parziali).

## 0.4.12 - 2026-11-11

### Added

- A booked talk row in the Colloqui view opens its details. The details show the teacher, the subject, the date, the time range, the place, and the mode.
- The card shows the meeting link of a booked talk only when the user opens the row. The card gets the link from a new authenticated command. The link is not in the entity attributes and not in the Recorder.

### Fixed

- The meeting link stays visible in an open booked row after the card draws the view again.
- The card gets the meeting link from the school year that the view shows.

### Changed

- The booked count includes only talks with a valid date in the next 28 days.
- A booked row with data that the parser cannot read shows the status Prenotato (dati parziali). Other rows stay visible.
- The integration does not read the field `message` of a free slot.

## 0.4.11 - 2026-11-06

### Fixed

- The Colloqui view does not fail when the booked talk rows have an unknown shape.

### Changed

- Each booked talk row shows only the status Prenotato. Open the official ClasseViva website or app to see the details.
- The debug log shows the row count, the field names, and the field types of each talks response. It does not show values.

## 0.4.10 - 2026-10-31

### Added

- A new sensor shows the lessons of the last 7 days: subject, hour, teacher, and topic.
- A new calendar shows the same lessons. The response shape of the lessons endpoint is not confirmed on a real register.

## 0.4.9 - 2026-10-29

### Changed

- The recent grades list shows one column. The newest grade is first. Each row shows the grade, the date, and the subject.
- The Colloqui view reads free talk slots from the nested portal data. It shows the subject.
- A free talk slot opens the official ClasseViva page in the external browser.
- The card uses the same school year for the menu label and for the data.
- The Agenda shows an error when the family portal fails. It does not show an empty list.
- A failed Agenda request keeps the events of the current year.

## 0.4.8 - 2026-10-28

### Changed

- The Compiti view shows the homework from the family portal session.
- The list starts from today. It uses ascending due-date order.
- Each task shows the due time, description, subject, teacher, and assignment date.
- The Agenda view does not change.
- A failed request keeps the last valid list.
- The Agenda sensor has a revision hash of the homework list. The card reloads its data when the homework changes.

## 0.4.7 - 2026-10-28

### Changed

- The HACS update alert opens the Home Assistant Updates page, `/config/updates`, on the active Home Assistant origin.
- The alert does not start an update. Home Assistant controls the access and the installation.
- The alert is still visible only to a signed-in user who can manage the update.
- The integration uses `asyncio.timeout` in place of `async_timeout`.
- The release workflow deploys the Pages only from `main`. The release archive holds only the integration folder.

## 0.4.6 - 2026-10-21

### Added

- The card has a new tab, Assenze e Ritardi, after Compiti. It shows absences, late arrivals, and early exits.
- The list shows the newest record first. Green text means justified. Red text means the record needs justification.
- Each record has a text status and an icon. The tab shows the number of records that need justification.
- The view is read-only. It has no control to justify, edit, or delete a record.
- A new sensor, Assenze e ritardi, holds the number of records that need justification.
- The integration reads the records with the route `absences/details`. This route is not yet confirmed on a live register.
- A failed request keeps the last good list.
- The card has a new last tab, Colloqui. It shows the teacher meeting slots for today and the next 27 days.
- The view is read-only. It has no control to book, cancel, or change a meeting.
- The slots use ascending date and time order. A booked slot is bold and green and has the text status Prenotato.
- Select a booked slot to open or close its details: room, mode, meeting link, and notes.
- A new sensor, Colloqui, holds the number of booked meetings.
- The sensor does not send a request for a student account.
- The routes and the field names of the register are not confirmed on a live account. Check them before a release.

### Changed

- The spacing between the tabs of the card becomes smaller before the tab row uses a scroll bar.
- The student bar of the sidebar page uses the same rule.

## 0.4.5 - 2026-10-18

### Added

- The card and the menu panel show a yellow "!" before the student name when HACS reports an update for this repository.
- The "!" is visible only to a Home Assistant administrator.
- A click on the "!" opens the HACS page of this repository. The "!" does not install the update.
- The "!" changes when the state of a HACS update entity changes. The card does not poll HACS.

## 0.4.4 - 2026-10-18

### Changed

- The Agenda shows all events from today, then the events of the future dates, in ascending date order. It hides the earlier dates.
- The Agenda calculates the date again when the data refreshes.
- The Agenda sorts the events of one day by time.
- The Agenda of a past school year stays complete.

## 0.4.3 - 2026-10-18

### Fixed

- The card no longer shows "Errore di configurazione" when the page gives the Home Assistant data to the card early or in part. This can happen on the first direct load of a dashboard.
- The card keeps the Home Assistant data that arrives before the configuration. It uses the data again after the configuration is set.
- The card handles a data request that fails at once, when the connection is not ready. It shows the normal error and tries again.

## 0.4.2 - 2026-10-16

### Fixed

- A notice that you open in the notice board loses the "Da Leggere" label. Before this fix, the label stayed after the register marked the notice as read.
- The card keeps the opened notice in the "only unread" list until you change the view. You can read the text before the notice leaves the list.

## 0.4.1 - 2026-10-16

### Fixed

- The card, the data command, and the download view are now registered when Home Assistant starts, before the integration loads data from the register. Before this fix, a page that the browser loaded during the start could show "Errore di configurazione" in place of the cards. A reload of the page cleared the error.

## 0.4.0 - 2026-10-15

### Added

- The options of the integration have a new switch: "Show in the sidebar".
- When you turn it on, the integration adds the CVV Dashboard page to the Home Assistant sidebar. It shows every student. You do not need to edit `configuration.yaml` and you do not need to restart.
- The switch is valid for all instances. The sidebar entry stays while at least one instance has the switch on.
- If a page with the path `cvv-dashboard` already exists, for example from `configuration.yaml`, the integration does not change it and does not add its own entry.

### Changed

- The integration depends on the Home Assistant component `panel_custom`.
- The brand images are smaller. The four files go from 965 KB to 262 KB.

## 0.3.0 - 2026-10-15

### Added

- Home Assistant asks for a new password when the register rejects the saved password. You do not need to delete the integration.
- The options of the integration change the password and the school year of one student.
- When you change the school year, the entities and the device keep their ids. Dashboards and automations keep working.
- The integration tests the new password before it saves the password. It refuses the login of a different student.

## 0.2.3 - 2026-10-15

### Changed

- The repository has a new name: Classeviva-Dashboard. HACS does not accept "HACS" in the name of a repository.
- The links in the integration manifest and in the README use the new name. GitHub redirects the old links.

## 0.2.2 - 2026-10-15

### Changed

- The HACS manifest lists Italy as the country of the project.
- The validation workflow runs every day.

## 0.2.1 - 2026-10-15

### Fixed

- The year menu shows when the card loads for the first time. Before this fix, the menu showed only after a change of tab.

## 0.2.0 - 2026-10-15

### Added

- The card has a menu to change the school year.
- The automatic choice follows the current school year. A school year starts on 1 September.
- The browser remembers the choice. In the side menu page, the choice is the same for all students.
- The integration downloads a past school year when you ask for it. It uses the login that is already active, so no new login is necessary.
- The new option `selettore_anno` shows or hides the menu.

### Changed

- The version badge and the license badge in the README use new addresses, to show the correct values.

## 0.1.0 - 2026-10-15

### Added

- First release.
- The integration shows grades, averages, noticeboard, agenda, notes, report documents, and homework from the ClasseViva register.
- Home Assistant has four calendars for each student: agenda, homework, teacher notes, and room bookings.
- The Lovelace card has seven tabs. The integration loads the card automatically.
- A full-screen page for the side menu shows one student at a time.
- Services refresh the data and read a notice.
- Signed links download the attachments.
- The repository has a security policy and private vulnerability reporting.
