# app-look Specification

## Purpose
TBD - created by archiving change ui-v2-time-spine. Update Purpose after archive.

## Requirements

### Requirement: One palette in one place

The system SHALL define the interface colours as CSS custom properties in `web/shared/shared.css` (a purple accent family, an orange signal colour for live and now, status colours, four speaker colours), SHALL use no gradient, blur or glow, and SHALL keep every text colour at least 4.5:1 against the surface it sits on.

#### Scenario: Contrast is computed

- **GIVEN** the text and surface tokens of the dark and the light theme
- **WHEN** the contrast test reads them from the CSS
- **THEN** every text/surface pair is at least 4.5:1

#### Scenario: Wordmark

- **GIVEN** any page
- **WHEN** the top bar is shown
- **THEN** "det" is in the text colour and "AI" in the signal colour, flat

### Requirement: Timeline strip with pins on Analyse

The system SHALL show on the Analyse page, for the picked transcript run, a timeline strip with one lane per speaker of the newest finished speaker run, a tick per chapter, and one pin per found quote at its time, and SHALL give each write-up line with a found quote its pin shape and mm:ss.

#### Scenario: Pin for a found quote

- **GIVEN** a write-up decision whose quote was found at 12:05
- **WHEN** the page is shown
- **THEN** the line shows 12:05, the strip has a filled pin at 12:05, and clicking either plays from 12:05

#### Scenario: Quote not found

- **GIVEN** a write-up line whose quote was not found
- **WHEN** the page is shown
- **THEN** its pin is hollow, has no time, and does not play

#### Scenario: No speaker run

- **GIVEN** a recording without a finished speaker run
- **WHEN** the page is shown
- **THEN** the strip shows one neutral lane, chapters and pins

### Requirement: Library fingerprint

The system SHALL show on each Library row a bar whose length follows the recording length and whose segments follow each speaker's talk share, or a grey bar with words when there is no finished speaker run.

#### Scenario: Two speakers

- **GIVEN** a recording with speaker shares 70 and 30
- **WHEN** the Library lists it
- **THEN** its bar has two segments of 70% and 30% of the bar and the names or numbers are readable as text
