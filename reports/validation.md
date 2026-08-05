# Validation report

276 entries read from `data\raw\Matrix_Slg_V2.xlsx`.

- errors: **0**
- warnings: 10
- normalisation findings: 6 (each covers several cells — see the log)

## Findings by code

| level | code | count |
|---|---|---|
| FIX | ignored-sheet | 1 |
| FIX | mark-case | 1 |
| FIX | normalised | 4 |
| WARN | duplicate-label | 1 |
| WARN | duplicate-url | 1 |
| WARN | header-drift | 3 |
| WARN | missing-definition | 1 |
| WARN | no-context | 2 |
| WARN | url-scheme | 1 |
| WARN | url-space | 1 |

Every individual finding is in `reports/build.log`; what needs
fixing in the spreadsheet is in `reports/spreadsheet_todo.md`.

