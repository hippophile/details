## MODIFIED Requirements

### Requirement: List and search recordings
`GET /api/recordings` SHALL return non-trashed recordings newest first with `id, title, started_at, duration_ms, size_bytes, runs_count, deleted_at`, SHALL filter, when `q` is given, by substring of the title or of the transcript of the newest done run, ignoring case, Greek accents and final sigma (treating `%` and `_` literally), returning the first matching line and its time, and SHALL return `runs_count` 0 until stt-runs exists. With `trash=1` it SHALL return only trashed recordings.

#### Scenario: Newest first
- **GIVEN** recordings started at 10:00 and 11:00
- **WHEN** the list is requested
- **THEN** the 11:00 recording comes first

#### Scenario: Search
- **GIVEN** titles "Standup 3 Nov" and "BPMN review"
- **WHEN** `q=standup` is requested
- **THEN** only "Standup 3 Nov" is returned

#### Scenario: Wildcard literal
- **GIVEN** titles "100% done" and "plain"
- **WHEN** `q=%` is requested
- **THEN** only "100% done" is returned

#### Scenario: Trash hidden
- **GIVEN** one trashed recording
- **WHEN** the list is requested without `trash`
- **THEN** it is absent, and present with `trash=1`

#### Scenario: Greek without accents
- **GIVEN** a recording titled "Αναδρομική"
- **WHEN** `q=αναδρομικη` is requested
- **THEN** the recording is returned

#### Scenario: Words said in the meeting
- **GIVEN** a done run with a segment "Κλείνουμε το backlog" at 754 s
- **WHEN** `q=κλεινουμε` is requested
- **THEN** the recording is returned with that line and 754000 ms

### Requirement: Library page
The page `web/library/` SHALL list each recording as a row with its title linking to `/analyse?rec=<id>`, its date, length, series and status, a search box, play, rename, delete, a Trash toggle and an import control with progress text, without sideways scrolling at 400 px; it SHALL use only native controls and keep the current look.

#### Scenario: Columns
- **GIVEN** a recording "Standup 3 Nov" of 92 s with no brief
- **WHEN** the Library loads
- **THEN** the row shows the title, local date and time, "01:32" and a "Transcribe + Brief" button
- **AND** it shows no size or runs count

#### Scenario: Analyse link
- **GIVEN** a recording with id X
- **WHEN** the row renders
- **THEN** its title links to `/analyse?rec=X`

#### Scenario: Empty state
- **GIVEN** no recordings
- **WHEN** the Library loads
- **THEN** a message with a link to Record is shown instead of an empty table

#### Scenario: Import feedback
- **GIVEN** the user chooses a file
- **WHEN** the upload and conversion run
- **THEN** a status line says "Importing..." and, on success, the new recording appears at the top
- **AND** on failure the server's error message is shown

#### Scenario: Phone width
- **GIVEN** a viewport of 390 px
- **WHEN** the page renders
- **THEN** rows appear as cards and there is no horizontal scroll

#### Scenario: Brief ready
- **GIVEN** a recording with a finished brief
- **WHEN** the row renders
- **THEN** the status says the brief is ready and there is no "Transcribe + Brief" button

#### Scenario: Search hit
- **GIVEN** a search that matched the transcript
- **WHEN** the row renders
- **THEN** it shows the matching line with a link that opens the meeting at that time
