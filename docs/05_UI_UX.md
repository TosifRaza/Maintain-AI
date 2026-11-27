# UI/UX specification
Design: Industrial SaaS dashboard; desktop-first responsive, navy sidebar #101C30, workspace #F1F5F9, white cards #FFFFFF, text #0F172A, teal #0F766E, amber #92400E, red #B91C1C. Font system sans-serif, 8px spacing grid, 12px card radius, visible focus ring. Verify accessible contrast; use labels and icons as well as colour. No decorative fake metrics. Side navigation collapses on small screens; tables scroll; forms become one column.

| Route | Content | States |
|---|---|---|
| / | dataset records, failure records, 3 candidates, selected model F1, recent prediction table | metrics unavailable, empty history, API error |
| /predict | six fields with units, sample input, reset, assess, output class, score, band, version, warnings, generic advice | idle, validating, loading, success, field error, 503 |
| /analytics | source attribution, quality stats, class distribution, training feature plots and correlation | no dataset, loading, chart empty |
| /models | baseline table, five fold scores, tuned params, final test metrics, confusion matrix, AP and importance | no artifacts, loading, metrics ready |
| /history | timestamp, type, input details, score, class, model version, filter, pagination, export | empty, no matches, loading, error |
| /about | problem, objectives, diagrams, methodology, limitations and references | static |
| /monitoring (optional) | dataset replay start/pause/reset, sensor series, predicted class, source SIMULATED | paused, replaying, model unavailable |

## Core wireframes
```
+----------------+----------------------------------------------+
| MAINTAIN AI    | Operations overview        [New assessment] |
| Overview       | [Records] [Failures] [Models] [Test F1]     |
| Predict        | [Historical measurement chart] [Last score] |
| Analytics      | Recent predictions                          |
| Model Lab      | Time | Type | Score | Class | Model         |
| History        | Empty until actual predictions              |
| About          | Educational prototype / source: AI4I       |
+----------------+----------------------------------------------+

+----------------+----------------------------------------------+
| Navigation     | Machine assessment                         |
|                | Type [L/M/H]      Air temp [K]               |
|                | Process temp [K]  Speed [rpm]                |
|                | Torque [Nm]       Tool wear [min]           |
|                | [Reset]       [Assess machine]              |
|                | Result: awaiting input / actual API response|
|                | Class | Estimated score | Band | Warnings   |
|                | Model version + inspection guidance          |
+----------------+----------------------------------------------+
```
## Interaction rules
User enters measurements; inline and server validation; button disabled during request; render server result only; refresh history on success. Reset clears result and fields or restores labeled sample. History filters do not change actual dataset counts. Show class label explicitly (Failure / No failure predicted); even low score is not a safety guarantee. Simulated monitoring must never masquerade as live sensor data. Use placeholders such as em dash for unavailable metrics, not 0 or made-up values.
