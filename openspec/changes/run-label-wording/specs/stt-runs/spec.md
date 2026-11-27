## ADDED Requirements

### Requirement: Readable run timing in labels

The system SHALL end the label of a done run with `took <wall time> · <rtf>× real time`, and the label of a done analysis with `took <wall time>`.

#### Scenario: Done run

- **GIVEN** a done Auto run of Whisper large-v3 turbo, run number 3, that took 132 s on 920 s of audio
- **WHEN** the runs list is requested
- **THEN** its label is `#3 · Whisper large-v3 turbo · Auto · took 2:12 · 7.0× real time`
