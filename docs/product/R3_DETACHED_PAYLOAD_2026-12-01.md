# R3 detached recorder payload check — 2026-12-01

Scope: **⑨-3a/recorder/1/payload only**, following the
[lifecycle recorder](R3_DETACHED_RECORDER_2026-11-14.md) and the
[outage writer](R3_DETACHED_OUTAGE_2026-11-14.md). Roadmap row
(`docs/nautilus_bridge/REMAINING_WORK_2026-11-24.md`, section 2.6): "실행 레지스트리
기록기: 기록 내용의 의미 점검(화면 없음). 판정과 원장은 바꾸지 않음". The next row,
⑨-3a/trial-counts/1 (trial classification and counting), is not part of this unit.
The recorder parent and R3 remain incomplete. Nothing is connected to Strategy Lab
or either UI.

## What it adds

`core/quant/run_registry_payload.py` is a pure check of what the recorder writes.
The codec already checks syntax: the envelope, the allowed top-level fields and the
JSON domain. This module checks meaning: the required fields of each recorder
phase, their types and formats, and whether the fields of one event and of one run
agree with each other and with references the caller supplies. It returns a list of
named problems. A problem in a payload never raises.

| Name | What it is |
| --- | --- |
| `check_event(event, *, prior=(), evidence=None, holdout_start=None)` | Problems of one event, given the same run's earlier events in chain order. This is the callable a recorder adapter injects. |
| `check_run(events, *, outages=(), evidence=None, holdout_start=None)` | Problems of one run's events and of the outage records that name its run ID. |
| `PayloadProblem` | Frozen: `code`, `pointer` (RFC 6901 pointer into the event or outage record), `message`, `event_index`, `outage_index`. |
| `PROBLEM_CODES` | The 26 names below. Every one is produced by a test. |
| `Evidence` | Optional references: `panel` (dates, symbols, closes), `series` (the stored array), `fn_source` (source text), `files` (Q12 path → bytes), `key_rule` (rule ID, pairs flag). |
| `PayloadCheckError` | Raised only for an unusable argument of the check itself: prior events the codec cannot read, outage records that are not objects, evidence outside the hash helpers' domains, a holdout start that is not an ISO date. |

Each event is first passed through the codec (encode, then decode), so the check
reads the recorded form: chain fields are ignored and not verified (the fold
verifies the chain), and a NaN becomes `null` with a `nonfinite` marker exactly as
the store would write it. The caller's dicts and arrays are never modified.

## Wiring into the recorder

`DetachedRecorder` takes one new keyword, `payload_check=None`.

- **Default (None): nothing changes.** The recorder records exactly as before;
  the existing 47 recorder tests run unchanged.
- **With a check** (for example `functools.partial(check_event, evidence=...,
  holdout_start=...)`): before each append of a caller-supplied event (STARTED,
  PNL_COMPUTED PROGRESS, closing PROGRESS, FINGERPRINT, SHADOW), the recorder
  passes deep copies of the recorded form of that event and of this run's earlier
  appended events. An empty result appends the same bytes as without the check
  (a test compares the two files byte for byte and folds both). A nonempty result
  refuses that append through the recorder's existing contained-failure path: the
  hook returns False, the recorder is disabled for the run, the outage sink gets
  one record whose message names the codes (`Payload check: DATA_MISMATCH,
  SPAN_INCONSISTENT`), and the problems are kept in `payload_problems`.
- The two events `finish` builds itself (a missing closing PROGRESS and FINISHED)
  are not checked, so a check can never stop the terminal event. `check_run`
  covers them afterwards.
- A check that raises is contained like any other hook error. A collision retry
  of STARTED is checked for each candidate ID.
- The check runs inside the hook's lock-acquisition budget window (2 s in the
  run, 10 s after it), so a slow check can exhaust that budget. Hashing a large
  series belongs after the display, where the budget is 10 s.

What a refusal means for counting depends on which event is refused. The
existing fold and outage rules are unchanged; tests pin the first two rows.

| Refused event | What is left | How the fold counts it (after six hours) |
| --- | --- | --- |
| STARTED | no registry event at all; one outage record with `run_id` null and stage REQUESTED | **Not counted: fail open for counting.** Counts never read the outage file (design 5.2), and a null run ID names no run. The run is missing from TOTAL and N_raw although `run_family` still ran it. Only the outage file and report section G (design 7.2) show the gap, as for any run made while the registry was unavailable (design 3.12). |
| PNL_COMPUTED PROGRESS | STARTED, and an outage record naming the run | FAILED_AFTER_STATS with flag STAGE_UNKNOWN and the planned keys (fail closed) |
| closing PROGRESS, FINGERPRINT or SHADOW | STARTED, the PNL_COMPUTED PROGRESS (and the closing PROGRESS when it was written), and an outage record naming the run | FAILED_AFTER_STATS with the registered keys, also for a run the page displayed (fail closed) |

So turning the check on moves a run with a bad STARTED payload out of the counts,
which a STARTED written without the check would have kept in them. This is
owner question 1. No verdict, gate, card, ledger or owner ruling is read or
changed. The hook's boolean stays diagnostic.

## Problem codes

| Code | Raised when |
| --- | --- |
| ENVELOPE_INVALID | the codec refuses the event (the check then stops for that event) |
| EVENT_UNSUPPORTED | a human event or SEGMENT_START: the recorder writes neither |
| ORDER_INVALID | an event before STARTED, a second STARTED, PNL or closing PROGRESS, any event after FINISHED, FINGERPRINT/SHADOW/FINISHED before the closing PROGRESS, a displayed result without PNL, a decreasing stage |
| RUN_ID_MISMATCH | a run ID that differs from STARTED's; STARTED `family_id` not equal to the run ID's family segment; the run ID's time not equal to STARTED `recorded_utc` cut to seconds |
| TIME_ORDER | `recorded_utc` earlier than an earlier event of the run (the codec already requires the aware `...Z` form) |
| FIELD_MISSING / FIELD_INVALID / FIELD_UNEXPECTED | a required field is absent; a field has the wrong type, format or enum value; a PROGRESS carries a field of the other phase |
| NONFINITE_VALUE | a nonfinite `cost_bps_requested` or `cost/floor_bp`, where `null` has its own meaning (table rate; no cost row). Other nonfinite values, such as `bench_p`, stay legitimate |
| KEYS_INCONSISTENT | keys not one per grid position in grid order; `keys_changed_by_symbol_resolution` not equal to "planned differs from registered"; `planned` null with a typed cost or with the table basis; a ledger row, per-config entry, fingerprint or shadow class naming a key the run did not register |
| KEYS_REBUILD_MISMATCH | with `key_rule` evidence: `registered` (resolved symbols, applied cost) or `planned` (typed symbols, typed cost) differs from `run_registry_keys.lab_config_ids` on the recorded inputs |
| SPAN_INCONSISTENT | span first after last; more sessions than calendar days; one session exactly when the span is one day; a symbol's own dates or sessions that do not contain the aligned panel (`align_panel` intersects) |
| SYMBOLS_INCONSISTENT | `per_symbol` not listing `symbols_resolved` in order |
| FLAG_INCONSISTENT | `synthetic` not "any source SYNTHETIC"; `holdout_touched` not "span ends on or after the supplied holdout start"; `skipped=synthetic` without a synthetic panel; a synthetic run with appended ledger rows |
| COST_INCONSISTENT | the cost basis disagrees with the floor, the applied cost, the typed cost or `withheld`, by the rules of `run_family` (table: typed null, cost = floor, not withheld; typed at or above: cost = typed ≥ floor, not withheld; below: cost = typed < floor, withheld; no cost row: floor null, typed cost, withheld) |
| COUNTS_INCONSISTENT | `T_oos` > `T_full`, or `T_full` > panel sessions |
| STAGE_INCONSISTENT | the in-run PROGRESS at a stage other than PNL_COMPUTED (owner ruling 9); `stats` not null below SCORED; `per_config`, `oos_moments` or `series_ref` below PNL_COMPUTED; `displayed=true` without stage DISPLAYED or the reverse |
| DATA_MISMATCH | with `panel` evidence: `data_md5`, span, sessions or resolved symbols differ from the supplied panel, or its dates do not increase strictly |
| SERIES_INCONSISTENT | `series_ref` and `series_error` both set; shape columns ≠ registered configs + 1 (column 0 is the day number); columns not the registered config IDs in grid order; more rows than panel sessions |
| SERIES_MISMATCH | with `series` evidence: SHA-256 or shape differ from the supplied array; its column 0 is not whole day numbers, not strictly increasing, or outside the recorded span |
| SOURCE_HASH_MISMATCH | with `fn_source` or `files` evidence: an LF or raw digest differs from the supplied text or bytes |
| LEDGER_LINK_INCONSISTENT | bytes or rows shrink; an unchanged byte prefix with changed rows or hash; without interleaving, new rows ≠ distinct appended config IDs; a skipped registration with appended rows |
| EXISTING_INCONSISTENT | `n_trials` ≠ len(grid); `displayed_as` not the decision (or `WITHHELD` when withheld); `existing.withheld`, read as a flag (a bool, or a string that is empty when not withheld), ≠ the PNL cost block's `withheld` |
| FINISHED_INCONSISTENT | `stage_reached` ≠ the last PROGRESS stage; `displayed` ≠ the closing PROGRESS; COMPLETED without display at DISPLAYED and no error; FAILED_BEFORE_STATS at PNL_COMPUTED or later; FAILED_AFTER_STATS below it; a FAILED status for a displayed run without error; `duration_s` ≠ FINISHED minus STARTED time (1 µs tolerance) |
| OUTAGE_OUTSIDE_RUN | an outage record naming the run, timed before STARTED or after FINISHED (both ends included in the window) |
| OUTAGE_INCONSISTENT | its time is not an aware UTC `...Z` instant; family or typed symbols differ from STARTED; its stage is unknown or below the run's last PROGRESS stage; a second record for the run (the recorder writes at most one) |

Required fields. STARTED: all 21 (the recorder already requires them). PNL_COMPUTED
PROGRESS: all ten of design 5.4, with the nine `per_symbol` and seven `cost`
fields. Closing PROGRESS: `stage` and `displayed`, plus `existing` when displayed;
every other closing field is checked only when present and not null. FINISHED: all
seven. FINGERPRINT and SHADOW: none (their content belongs to later units); only
types and key membership are checked.

## Deliberately not checked

- The values of `grid_sha256`, `results_sha256`, `per_symbol[].close_md5` and
  `canonical_panel.sha256`: the design names them but does not fix their byte
  recipe (or, for the panel, whether the file or the array is hashed). Only the
  hex format is checked. See question 3.
- `planned` keys are rebuilt only when STARTED has a typed cost; with a null typed
  cost the table rate is not in STARTED.
- `source_requested` against the design's list of sources, `stress_multiplier`
  against `GATE["cost_stress"]`, `ledger_stage` against `"after_walk_forward"`,
  and `intent` against `declaration_id`: the first may grow, the next two are
  gate or design constants this unit does not hold, and the last is
  classification (row 11), which belongs to ⑨-3a/trial-counts/1.
- The holdout boundary is not a constant of the module: the caller passes it
  (`holdout_start`), or `holdout_touched` is checked for type only. The module's
  source contains no date of the holdout.
- Registry segments: the recorder never writes SEGMENT_START.
- Chain integrity, lifecycle folding, trial classes and counts, and ledger
  contents. These stay with the fold, the store and later units.

## Interpretations recorded

- "Fold/segment counts consistent" is read as: the per-run event counts and order
  the fold relies on (one STARTED, at most one PNL_COMPUTED and one closing
  PROGRESS, at most one FINISHED, FINISHED agreeing with the PROGRESS events), and
  the count fields inside the payloads (keys per grid position, `n_trials`,
  `per_config`, series columns and rows, `T_oos`/`T_full`, ledger row deltas).
- "Outage records inside the run window": an outage record with a null run ID is
  not associated with any run and is not checked; records for other runs are
  ignored. A record for the run with a null time cannot be placed in the run
  window, so only its window check is skipped: its family, typed symbols, stage
  and the one-record-per-run rule are still checked.
- Series layout: design 5.7 calls the stored array "the T×G matrix" but puts the
  day number in column 0 and the grid's configurations in columns 1 to G. This
  unit reads it as T × (G+1): `series_ref.shape[1]` must equal the number of
  registered configurations plus one. An adapter that stores a literal T × G
  array (no day column) is refused with SERIES_INCONSISTENT.
- `existing.withheld`: design 5.4 gives it no type, while the cost block's
  `withheld` is a bool. `run_family` sets it to `""` or to a sentence
  (`core/research/strategy_workflow.py`, read only). A bool or a string is
  accepted; its truthiness is the flag compared with `displayed_as` and the cost
  block. Any other type is FIELD_INVALID.
- The PROGRESS without `displayed` is the in-run PNL_COMPUTED PROGRESS; the one
  with `displayed` is the closing PROGRESS. The recorder writes them that way.
- Cost-basis rules are read from `run_family` (`core/research/strategy_workflow.py`,
  read only, not imported): the table rate when the typed cost is null, the typed
  cost otherwise, withheld below the table or without a cost row.

## Questions for the owner

1. **Refuse or annotate.** When the Lab adapter turns the check on, a named
   problem currently refuses that append and writes an outage record, as any
   other recorder contract violation does. For a later event the fold still
   counts the run (fail closed). For STARTED it does not: no registry event is
   written, the outage record's run ID is null, and the run is missing from
   TOTAL and N_raw (fail open for counting; see the table above). The
   alternative is to record the event with its problems attached, which needs a
   new event field and a codec change and keeps every run in the counts. Which
   one, or refusal for later events only? The default is off, so nothing changes
   until this is decided.
2. **Required closing fields.** Design 5.4 lists the closing PROGRESS fields
   without a "Req." column. This unit requires only `stage`, `displayed` and, when
   displayed, `existing`; FINGERPRINT and SHADOW have no required fields. Should a
   displayed run also require the ledger link, `stats`, `per_config` and
   `series_ref` or `series_error`?
3. **Hash recipes.** Fix the byte recipe of `grid_sha256`, `results_sha256` and
   `close_md5`, and say whether `canonical_panel.sha256` hashes the `.npy` file or
   the array. The values can then be checked, not only their format.
4. **Holdout start.** Where should the adapter take the holdout start
   (design 4.2 row 16: 2027-01-01) from? This module deliberately holds no copy.
5. **Readings above.** Confirm (a) the "fold/segment counts" reading; (b) that
   `existing.withheld` and the PNL cost block's `withheld` are the same flag, and
   that `existing.withheld` may be the Lab's text (a bool or a string, read by
   its truthiness) rather than only a bool; (c) that a null `planned` with a
   table-basis cost is a problem; (d) the T × (G+1) series layout.

## Validation

Local Linux, Python 3.13, synthetic data only, temporary stores only:

```text
python -B -m unittest tests.run_registry_payload_acceptance
python -B -m unittest tests.run_registry_payload_acceptance tests.run_registry_outage_acceptance tests.run_registry_recorder_acceptance tests.run_registry_fold_acceptance tests.run_registry_series_files_acceptance tests.run_registry_series_format_acceptance tests.run_registry_series_hash_acceptance tests.run_registry_source_hash_acceptance tests.run_registry_data_hash_acceptance tests.run_registry_keys_acceptance tests.run_registry_store_acceptance tests.run_registry_codec_acceptance
```

- `tests.run_registry_payload_acceptance`: **53 tests PASS**. They record one
  complete valid run through the real recorder and store (no problem with all
  evidence, and none without), then change one thing at a time so that each of the
  26 codes appears alone (a static scan also ties every reported name to
  `PROBLEM_CODES`); name each missing required field; test the cost bases,
  keys, spans, series day column, ledger link, existing verdict record (including
  the Lab's text `withheld`), FINISHED rules and outage window; assert the exact
  finding of each event-order rule, the decreasing stage, both FAILED status
  rules, shrinking ledger rows, the `planned` key rebuild, both source digests,
  the seven Q12 paths, the series shape against the supplied array and the
  `series_error` shape; check
  that inputs and evidence are unchanged, that unusable arguments raise and
  unreadable payloads do not, that the constants equal the recorder's and the
  codec's; record the same run with and without the check and compare the bytes
  and folds; pin that a refused PNL_COMPUTED PROGRESS is counted and a refused
  STARTED is not; and run the check with `open`, `os.open`, `os.getenv` and
  `socket.connect` patched to fail.
- Combined with the eleven other R3 suites, the same set as the Runtime
  workflow's R3 command (outage, recorder, fold, series files, series format,
  series hash, source hash, data hash, keys, store, codec): **352 tests PASS**,
  the recorder's 47 unchanged among them. The totals overlap and must not be added
  to earlier units' totals.
- Mutation run on scratch copies: **51 of 51 mutants killed** (46 in the check, 5 in
  the recorder wiring). The first run left 8 alive; a test was added for each.
  Those 51 were the builder's own choice. An independent review then ran 33 more
  single-rule mutants, and 16 survived: the rules in the previous item, which
  fired correctly but had no test. A test was added for each rule. Mutants of
  those rules, plus 3 for the review fixes (the `withheld` type, its comparison
  with the cost block, and the null-time outage record), were then applied in
  memory: **18 of 18 killed**. One more review survivor, dropping the recorder's
  copy of an appended event, is equivalent: the store neither keeps nor changes
  the event it appends, and the check always gets its own deep copies.
- The new module, the changed recorder and the test compile on Python 3.11, 3.12
  and 3.13, and `ast.parse(feature_version=(3, 10))` accepts them. NumPy is not
  installed for 3.11/3.12 here, so the tests ran on 3.13 only. Windows was not run
  locally. The compile and parse checks were repeated after the review fixes.

The Runtime workflow adds the new source and test paths and runs the new suite
first in the existing R3 unittest command; every earlier entry and its order are
kept. No real ledger, protected cache, provider API, frozen study, owner PC or
network was used. Step 10, F, publication readiness (BLOCKED), legal and licensing
evidence are separate and unchanged.
