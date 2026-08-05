# Validation report

275 entries read from `data\raw\Matrix_Slg_V2.xlsx`.

- errors: **0**
- warnings: 4
- normalisation findings: 5 (each covers several cells — see the log)

## Findings by code

| level | code | count |
|---|---|---|
| FIX | mark-case | 1 |
| FIX | normalised | 4 |
| WARN | no-context | 2 |
| WARN | no-url | 1 |
| WARN | retired-id | 1 |

Every individual finding is in `reports/build.log`; what needs
fixing in the spreadsheet is in `reports/spreadsheet_todo.md`.

