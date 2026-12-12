# Lessons learned

Things that cost time to find out, kept in one place so that nobody has to find them out twice.
Each row says what was learned and where the code, a test or a document now holds it. The detail
is in the places pointed to; this file is an index.

Written 2026-11-13. Versions: qiskit 2.4.1, qiskit-aer 0.17.2, qiskit-ibm-runtime 0.49.1, the noise
engine at `667972c`, the calibration archive at `00c9a1c`. Every number is exploratory (`PROTOCOL.md`
section 3). Rows marked "pilot" were learned before this date and were not written down in the
repository until now.

## Calibration data

| Lesson | Held in |
| --- | --- |
| The `measure` gate's `gate_error` is a readout quantity, not a gate error (pilot). | Excluded from the gate-error family in `archive.py`; `test_compact_shapes_and_roundtrip` |
| 1,119 of the 2,926 archived snapshots carry no device configuration, in 483 scattered runs from August 2026 on. Aer's `from_backend` cannot be replayed on them. | `standard.backend_from_snapshot` raises; `scripts/validate_model.py` moves to the nearest snapshot that has one and reports how many it moved |
| The raw configuration states the sample time `dt` in nanoseconds; IBM's parser converts it. | `models.sample_time`; `test_a_delay_in_sample_times_uses_the_dt_of_the_snapshot` |
| The properties list gates that the device's target does not contain (`rx`, `rzz`, at times `xslow`). They double the two-qubit channels of a whole-device model. | `results/stage4/README.md`, channel counts beside the timings |
| A qubit's T2 can exceed 2 T1 in one snapshot and not in the next. Under the engine's rule this switches the qubit's whole error off for that snapshot: gates, delays and readout. It affects one of the pilot's 24 evaluation files (2026-09-04, chain qubit 2). | `PROTOCOL.md` section 7; `results/stage5/README.md`; `test_delays_stay_noiseless_on_skipped_and_out_of_scope_qubits` |

## Aer's device model

| Lesson | Held in |
| --- | --- |
| The reported gate error is the infidelity of a depolarizing error followed by thermal relaxation. The order matters, because relaxation is not unital (pilot). | `models._depolarizing_part`; `test_composed_channel_has_the_reported_infidelity` |
| A gate error of 1 is capped twice by Aer, so the composed infidelity is only approximately `d / (d + 1)`. Compare the channels, not the infidelities. | `test_depolarizing_parameter_gives_the_reported_infidelity` |
| Aer applies a model's readout errors only to sampled measurements. Exact distributions need readout applied analytically (pilot). | `outcome.apply_readout`, `outcome.model_assignment`; `test_exact_distribution_matches_aer_sampling_with_readout_error` |
| `from_backend` adds relaxation on delays through a transpiler pass kept in a private list, and `NoiseModel.__eq__` does not look at it. Two models that differ only there compare equal. | `models.delay_times`; the delay tests in `tests/test_models.py` |
| That pass indexes T1 and T2 by the circuit's qubit index, so its arrays must be as long as the device. | `models._delay_pass` |
| On an IBM target, `from_backend` uses the single `readout_error` for both directions, because IBM's converter stores only that number for `measure`. `build_model` uses the two assignment probabilities. The difference moves outputs by a median of 0.013 to 0.025. | `test_the_two_models_read_different_readout_fields`; `results/stage4/README.md` |
| `readout_error` is usually the mean of the two assignment probabilities and not always. The three fields carry their own timestamps: 105 of 3,744 readings checked differ, by up to 0.026 on a qubit used, and in all 105 the three were calibrated at least 35 minutes apart (median 13 hours, against 8 seconds in the rest). | `results/readout-convention/README.md`; the script prints the largest gap |
| Which readout convention is used changes the size of the staleness distance on GHZ circuits (14% to 36% smaller with the single error, over 2 to 10 qubits) and not which family carries it (same best single refresh in 25 of 26 circuits). | `results/readout-convention/README.md` |
| "What a refresh removes" has two natural statistics, one minus a ratio of medians and a median of per-file fractions. They differ by up to 19 points on one circuit, more than the two readout conventions differ on H3's circuits. A pass rule has to say which it means. | `scripts/readout_convention.py` prints both; `PROTOCOL.md` section 7 |
| Aer's other constructor, `from_backend_properties`, raises on these snapshots, because no qubit reports a frequency. | `results/stage4/model_validation.txt` |
| For unusable T1/T2, Aer truncates T2 to 2 T1 and assumes 2 T1 when it is missing; the engine gives the qubit no error at all. | `standard.compare_models`, reason `skipped_qubit`; `test_delays_are_treated_alike_except_on_a_skipped_qubit` |
| Aer adds relaxation to `reset` and to the device's extra measurement instructions; the engine does not. | `standard.compare_models`, reason `non_unitary` |
| The engine's `build_reference` and `build_reference_report` each run its whole builder. Calling both built every channel twice (pilot; resolved). | `models._engine_build` |
| T1 and T2 look nearly redundant on circuits of gates, because the reported gate error fixes each gate's total infidelity. On delays they carry most of the loss (pilot gap; resolved by modelling delays). | `results/stage5/README.md` |
| Aer has no public accessor for a model's errors or passes. | Confined to `gate_channels`, `readout_channels`, `delay_times` and one append in `models.py` |

## Circuits and transpilation

| Lesson | Held in |
| --- | --- |
| The transpiler removes identity gates above optimization level 0 (pilot). | `circuits.idle` is placed at level 0; `test_idle_gates_survive_placement` |
| The transpiler cancels a circuit against its own inverse. Mirror circuits are placed at level 0; a delay between the two halves also prevents it. | `circuits.mirror`, `circuits.ghz_hold`; `test_sweep_circuits_have_the_stated_ideal_outputs` |
| Delays survive transpilation, with their unit converted to seconds. | Checked by hand at optimization levels 0 to 3; `test_a_delay_circuit_is_moved_by_t1t2_and_hardly_by_the_other_families` covers level 1 |
| `circuits.place` needs at least two qubits; a one-qubit chain gives an empty coupling map and an error. | One-qubit test circuits are written directly at device width |
| The QFT of the uniform superposition is the all-zeros string. The pilot's "QFT" circuit has a single correct answer. | `circuits.qft` docstring; `test_qft_of_the_uniform_superposition_is_all_zeros` |
| A uniform output distribution is unchanged by readout error, so a random circuit confounds depth with readout sensitivity. Mirror circuits keep the output a single bitstring. | `docs/implementations/2026-11-13-stage5-sweep-and-shift-bound.md` |
| A GHZ state measured directly does not show loss of coherence. Undoing the preparation after the wait does. | `circuits.ghz_hold` |

## The simulation-free bound

| Lesson | Held in |
| --- | --- |
| The bound is rigorous and loose. An excited qubit carries no coherence, so a change in T2 adds to the bound and not to that circuit's distance. | `test_the_bound_is_not_vacuous_where_one_place_dominates` |
| A qubit the engine skips fits the same formulas at `p = 0`, `a = b = 1` and no readout error, so a qubit that becomes unusable is covered. | `test_the_bound_holds_for_every_family_and_for_all_of_them` |
| The key step, that errors add at most linearly in the diamond norm, is Lemmas 11 to 13 of Aharonov, Kitaev and Nisan, arXiv:quant-ph/9806029. | `docs/implementations/2026-11-13-stage5-sweep-and-shift-bound.md` |

## The public calibration dataset

| Lesson | Held in |
| --- | --- |
| It is a table of events, not of device states. A state is the latest event per key at or before a moment. | `public.state_at`, `public.document_at` |
| The device and the time limit are given to the parquet scan as its filter, so no other row is returned. Whether the parquet library decodes neighbouring rows while filtering was not examined. | `public.read_events` |
| Three properties found by the SuperconducTED team: T1/T2 in seconds under the label `us`, fields the device stopped publishing, and the first value kept per timestamp. | `public.py` module docstring |
| A fourth, found here: the table holds 212,289 `ibm_fez` rows flagged as failed calibrations (gate error 1) that the served documents did not keep. Replaying them made one of 24 documents wrong in 1,288 gate errors. An event table cannot say that a device went back to an older calibration. | `results/stage3-prep/README.md`; `read_events` has no default for these rows |
| Leaving the flagged rows out removes some `cz` gate errors entirely. The engine's builder then refuses a whole-device build ("missing required field 'gate_error'"), while a model for a healthy chain still builds. | Run on two replayed documents; `results/stage3-prep/README.md` |
| For the one burst examined, the table's `snapshot_update_time` is three days older than the events' own `calibrated_time`. This may separate backfilled failures from live ones. | `docs/implementations/2026-11-13-public-dataset-replay.md` (untested) |
| The dataset's author is named Charles Norton by the owner's Hugging Face profile. No source states a middle initial. | `README.md` |
| Checked by outcome, with flagged rows left out: over two weeks of `ibm_fez` the replay gives the archive's verdict on seven of eight hypotheses and four statistics to within 0.02, but its distances differ by up to a quarter and a statistic near its threshold changed sides. A replay is another view of the device, not the archive (added 2026-12-10). | `docs/implementations/2026-12-10-freeze-candidate-and-scoring-code.md`, Verification |
| The table's `ibm_fez` history starts in May 2025, a year before the archive's. A device's period, and the cost of scoring it, cannot be planned from the dataset card's dates (added 2026-12-10). | `scripts/replay_device.py` prints the span |
| The table observed every device only from 2026-01-31, about 17:00 UTC. Earlier rows carry back-dated calibration dates. A period that starts at a device's first event therefore starts in back-filled history, and a count over calibration rounds (H1) reads it (added 2026-12-11). | `results/stage3/README.md`, Limits; `results/sensitivity-observed-start/README.md` |
| `ibm_torino`'s rows carry no gate durations, and its gate circuits then respond to readout only: a T1/T2 or gate-error refresh leaves every distance unchanged. A device without durations cannot test a hypothesis about gate noise (added 2026-12-11). | `results/stage3/README.md`, Limits |
| The first documents of a replayed device may list no gates at all; `ibm_kingston`'s first 10 do. The frozen compaction took its gate list from the first document and so held none, which emptied H4 on every replayed device (added 2026-12-11). | `archive.compact_documents` after `9046601`; `test_gates_that_appear_after_the_first_document` |

## Readings as estimates, and scoring them against counts

Added 2026-11-14. No job has been run; these come from the archive and from a simulation on it.

| Lesson | Held in |
| --- | --- |
| Every assignment probability in the archive lies on a grid of 1/4096, so a reading is an estimate from a finite number of shots. Measured against two 4,096-shot estimates, 55% of the chain's readings that changed over 7 days moved by less than two standard errors. A distance between two models includes this noise. | `results/hardware-sizing/README.md`; `PROTOCOL.md` section 7 |
| The grid alone does not give the shot count: counts out of 2,048 or 1,024 shots lie on the 1/4096 grid too. Round by round the new readings fit 4,096 shots in 570 of 732 rounds, 2,048 in 145 and 1,024 in 17. Check a claim about a grid one calibration round at a time. | `scripts/hardware_sizing.py` prints the rounds by grid |
| The device's calibration pattern is not constant over the archive. Readout was renewed 4.3 times a day before 2026-10-27 and 1.1 times a day from then on, on a coarser grid, and not after 2026-11-09. Numbers pooled over the whole archive describe the earlier pattern. | `results/hardware-sizing/README.md`; `PROTOCOL.md` section 7 |
| A minority of large changes carries most of the summed change between readings (mean 0.0089 against a median of 0.0034 at 7 days). A squared score is decided by them and could not establish "no advantage" in simulation. | `noise_refresh.hardware` module docstring; `results/hardware-sizing/README.md` |
| A constant offset between a measurement and the calibration hides the change from an absolute-error score once the offset exceeds the change. An offset estimated from the midpoint of the two readings favours neither and can be removed. | `hardware.symmetric_offset`; `test_a_constant_offset_hides_the_change_from_the_absolute_loss_only` |
| A reading's age is counted from its own calibration date. When a file is archived the chain's readout is a median of 3.8 hours old, and over 18.6 hours in 5% of 120 files. | `docs/hardware-preregistration.md` section 3 |
| A percentile bootstrap over 7 days is too narrow: a device with no advantage was called better in 9% of simulated series, against 3% at 14 days. | The 14-day minimum in `docs/hardware-preregistration.md` section 7 |
| The number of shots did not change the simulated verdict between 4,096 and 65,536. It changes how well small changes are resolved. | `results/hardware-sizing/README.md` |
| The symmetric offset cannot tell a constant difference of the measurement from a gap between two readings that keeps one sign through the series: half the gap is removed and the entry confirms nothing. It is harmless where the gap changes sign from run to run (added 2026-12-09). | `test_the_offset_absorbs_a_change_that_keeps_one_sign_through_the_series`; `docs/hardware-preregistration.md` section 10 |
| The design needs rounds inside the series. On synthetic readings, at one round in ten days about half the days have no share and two series in three are inconclusive whatever the device does (added 2026-12-09). | `results/hardware-sparse-rounds/README.md` |
| In a simulated device, do not tie how much it drifts to how often it is calibrated. A first version stepped the device at every round and reported "better" in at least 93% of series from one round a day; with the drift set apart from the rounds, the same design gives 100% or 77% at a moderate drift, by the shots behind a reading. Print the size of the simulated changes beside the archive's (added 2026-12-09). | `scripts/hardware_sparse_rounds.py`; `results/hardware-sparse-rounds/README.md`, Limits |
| A date without a time zone cannot be placed on a UTC day, and a date read as local time moves a run across midnight. Every time goes through one conversion that refuses a date without an offset (added 2026-12-09). | `hardware.to_utc`; `test_times_are_placed_in_utc_whatever_offset_they_are_written_with` |

## Running on the device

Added 2026-11-14. No job has been run; these come from preparing one.

| Lesson | Held in |
| --- | --- |
| The service's usage period is a rolling 28 days: the end it reports is the moment of the request. A range on a dashboard is that window on that day, not a cycle with a reset, and unused time does not expire. Ask twice, a minute apart, before planning around a reset. | `scripts/hardware_collect.py --check` prints the period |
| The service reports an allowance in seconds and in RU side by side: 600 seconds are 10 RU, so one RU is one minute of processor time. In a rolling 28 days a 21-day series and its trial job share one allowance; nothing is given back until 28 days after a job (added 2026-12-09). | `scripts/hardware_collect.py --check` prints both figures |
| A job's `running` timestamp is when the service takes the job up, not when the device runs it: in the first job the two were two minutes apart. The device's own record is the execution spans in the result's metadata, which the client documents as UTC and returns without a zone (added 2026-12-09). | `executed` in `scripts/hardware_collect.py` attaches the zone and stores the spans; `docs/hardware-preregistration.md` section 3 |
| A job is charged more than it executes, by about 2.5 seconds whatever its size: two circuits of 1,024 shots executed in 0.53 seconds and were charged 3, three circuits of 8,192 shots executed in 6.36 and were charged 9. For the first job, the account's remaining seconds fell by 3, while its RU figure rose by 0.037, which is not 3 seconds at 60 seconds an RU. Budget on the seconds the service reports as remaining (added 2026-12-09). | `docs/hardware-preregistration.md` section 8; the script reads `usage_remaining_seconds` |
| The service answers a request for a device's properties at a past date (`backend.properties(datetime=...)`): asked for a moment five weeks back, it returned the document in force then, every readout date before that moment. Its dates carry the offset of the computer that asked, not UTC (added 2026-12-10). | `docs/hardware-preregistration.md` section 9, item 4; `hardware.to_utc` |
| The collector's first job against the service ran as written: the options were accepted, the charge was final within the wait, and the ledger closed the run (added 2026-12-09). | `docs/implementations/2026-12-09-collector-single-run-and-ledger.md` |
| An API key's identifier (`ApiKey-` and 36 characters, 43 in all) is not the key (44 characters, shown once when it is created). With the identifier the service answers "Provided API key could not be found". | This file |
| Pasting into a hidden prompt does not work in the Windows console, and copying a command to paste it replaces a key held in the clipboard. A save command that pauses, then reads the clipboard and prints only the length, avoids both. | `scripts/save_account.py` |
| The client's `job.usage()` returns 0 while the service still marks the charge as pending. A budget kept on it overspends. | `charge_of` in `scripts/hardware_collect.py` |
| The simulated device reports a job's status as an enum and the service as a string. A loop that compares with strings never ends on the simulated one. | `state` in `scripts/hardware_collect.py` |
| The client's `active_account()` returns the saved key. A script whose output is shared must not call it, and a usage report is printed without its instance fields. | `scripts/hardware_collect.py` |
| A workflow in a public repository has a public log and artifacts. Counts and calibration values would have to be encrypted before upload. | `docs/implementations/2026-11-14-hardware-collection-script.md` |
| A script that keeps its budget in memory forgets it when it is started again, and a script that dies after submitting leaves a job nobody is counting. The charge is written to a file at submission, at its expected size, and corrected when the job ends; a run whose end was never seen stops the next start (added 2026-12-09). | `noise_refresh.ledger`; `tests/test_ledger.py` |
| When a dry run's output is filtered for a few words, a failure is filtered out with it. One dry run died unseen that way; keep the whole output of anything that submits (added 2026-12-09). | `docs/implementations/2026-12-09-collector-single-run-and-ledger.md`, Verification |
| The old reading of a run is calibrated at least a lag before it, so it comes from a document older than the series. The collector saves the properties at submission only; without a script that asks the service for past dates, the first week of a series has no old reading (added 2026-12-11). | `scripts/hardware_documents.py` |
| The service's document for a past date is the archive's document of that date: for 2026-11-01 12:00 UTC all 20 readout readings of the chain agree in value and date, and the model built from it gives the same GHZ output. How far back it answers is known only by example, 39 days at most, so documents are asked for after every run (added 2026-12-11). | `docs/hardware-preregistration.md`, section 9 |
| All-zeros and all-ones read the same in both directions, so a GHZ test passes with the bit order reversed. Test the order with an outcome in which only the first qubit reads 1 (added 2026-12-11). | `tests/test_series.py` |
| A script that always scores makes the seal depend on nobody running it. The outcome script lists a series from its job records by default and opens counts only with `--unseal`; a test fills the sealed files with text that is not JSON and runs the listing (added 2026-12-11). | `scripts/hardware_outcome.py` |

## Reproducibility and tooling

| Lesson | Held in |
| --- | --- |
| The per-file distances of the pilot reproduce to 1e-13 on a second machine, operating system and Python version. | `docs/implementations/2026-11-13-stage4-standard-model.md` |
| Result files are public, so provenance records the processor and core count, not the host name. | `scripts/_common.py` |
| On a Windows checkout Git converts shell scripts to CRLF and bash rejects them. | `.gitattributes` |
| The exported archive is 4.8 GB in 2,926 files. Keep it outside any folder synchronised to a cloud drive. | `README.md`, Reproduce |
| Fetching only the pinned commit (`git fetch --depth 1 <url> <sha>`) into an empty repository exports the archive without downloading any later snapshot. | This file |
| Timings need a quiet machine. Long runs started side by side slowed each other. | The table in `results/stage4/README.md` was timed with nothing else running |
| A simulator call with a noise model has a fixed cost that dominates small circuits. The sweep made one call per circuit and model (4,416 calls, 31 minutes); one call per model for all its circuits ran 26 circuits in 9 minutes with identical results. | `outcome.exact_distributions`; `test_one_simulator_call_gives_the_distributions_of_one_call_each`; `run_sweep` still makes one call each |
| A long run started from a working session ends with the session. The first scoring of another device died that way after its replay, before any output. Start such a run as a detached process, from a script that skips what is done (added 2026-12-11). | `docs/implementations/2026-12-11-stage2-held-out-ibm-fez.md`; `results/stage3/chain.log` |
| `scripts/confirm.py` writes its output when it ends and nothing before. A run of hours shows no progress and loses everything if it stops. The script is frozen, so this stays; plan for it (added 2026-12-11). | `docs/status/2026-12-11-status.md` |
| A status check found the README still saying "the protocol is not frozen" a day after the freeze and the first confirmatory run. Update the README's status line in the same change that changes the status (added 2026-12-11). | `docs/status/2026-12-11-status.md`, record gaps |
| While a frozen run is still scoring, each device starts in a new process that loads the code on disk. New work during that time goes into new files only, and the existing ones are checked against the frozen commit when the run ends (added 2026-12-11). | `docs/implementations/2026-12-11-hardware-series-outcome-and-documents.md` |
| `echo "$(date) ... exit $?"` logs the exit status of `date`, not of the command before it: the command substitution runs first. Every runner of stages 3 and the correction logged "exit 0", including for two devices that crashed. Read the status into a variable on the next line, and treat only the result file as proof (added 2026-12-11). | `results/corrected/README.md`; `results/corrected/run_corrected.sh` |
| A runner that writes "chain finished" whether or not every device scored lets the next job start on incomplete input. The exploratory check started that way and was stopped by hand. Write a line that says which devices have a result, and wait for that (added 2026-12-11). | `results/corrected/run_corrected.sh`, `results/sensitivity-observed-start/run_sensitivity.sh` |
| Python's output to a file is buffered, so a process that crashes inside native code leaves an empty file and no cause. Run long jobs with `python -u` (added 2026-12-11). | `results/corrected/README.md` |
| On a 16 GB machine with everyday programs open, two hour-long scorings crashed for lack of memory, though the same runs had passed in the morning. Scoring is exact, so a crash costs time but cannot change a number; retry, alone (added 2026-12-11). | `results/corrected/chain.log` |
| A count made quickly before a write-up ("46 of 463" kingston times with an incomplete 720-hour document) was wrong; per circuit, over the times it scored, it is 4 of 407 and 4 of 436. Recount from the stored evaluation times, each circuit on its own qubits, before a figure goes into a document (added 2026-12-11). | `docs/implementations/2026-12-11-compact-gate-set-correction.md` |

## Literature and citations

| Lesson | Held in |
| --- | --- |
| Three sentences written from summaries were wrong when set against the papers, although the rows of `docs/related-work-draft.md` on the same papers were right. Dasgupta and Humble (arXiv:2105.09472) measure gate fidelities, duty cycles and addressability, not T1, T2 and readout. Müller et al. (arXiv:2504.08313) plot their comparison over 33 hours, not at one moment. Vishwakarma (2026) builds its historical Aer models from archived properties of `ibm_fez` and `ibm_marrakesh`; `ibm_kingston` joins them in the hardware runs. | Check every cited statement in the source before it is written |
| For Aer's device noise model, cite Aer's documentation and source. The arXiv HTML rendering of "Quantum computing with Qiskit" (arXiv:2405.08810) never mentions Aer. | Whether that rendering is the complete paper was not confirmed |
| For mirror circuits, cite arXiv:2112.09853, whose title and first figure define them. The abstract of arXiv:2008.11294 does not mention them. | This file |
| IBM's guide describes monitoring about once an hour, calibrations when needed and daily benchmarking. The archive's own change counts are the evidence for how often values move. | `results/pilot/change_structure.txt` |

## Not verified

- Continuous integration ran for the first time on 2026-12-09, on `main` at `7eb5604`, and passed
  on Python 3.11 and 3.12. It has not run on anything written since.
- The bound and the sweep circuits were scored on the data they were developed on.
- Leaving the flagged failed calibrations out has been tested by outcome on `ibm_fez` over two
  weeks only (2026-12-10). The `snapshot_update_time` lead has not been tested, and on other
  devices no treatment can be checked.
- One job has been run on hardware, on 2026-12-09: the collector's small first job, of which
  only status, charge, times and validity were read. Nothing has been scored. The sizing of the
  hardware test assumes six behaviours of the device and none is known to hold. Two
  jobs have now run (the second on 2026-12-10, of the series' own size). Whether the documents
  the service returns for a past date equal the archived ones has not been checked. Cancellation at the stop time and
  `--once` have run only against a simulated device.
- `docs/related-work-draft.md` rests on one reading per paper for most rows; its header says which
  sources have been checked. Of the repository named in an earlier novelty check, the README was
  read on 2026-12-09 and nothing else: a course project that simulates queue delays of 1 to 48
  hours on three machines, scores layout choices against the ideal output, and says a paper is
  being written. The draft's own entry on it has not been rewritten.
- The literature search reports that Kourousias et al. (arXiv:2610.09931) argue that checks on one
  field at a time do not compose. That argument bears on refreshing one family at a time and has not
  been read.
