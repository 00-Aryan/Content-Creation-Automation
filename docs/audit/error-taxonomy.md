# Error Taxonomy & Failure Catalog: Content Creation Automation

## 1. Catalog Metadata & Health Overview
- **Last Updated:** `2026-11-22T18:35:00+05:30`
- **Active Branch:** `feat/phase3a-lazy-track-engine`
- **Audited Commit (SHA):** `f11793c` (`f11793c9aba1f9d9314e5240b963975d20c3dc0e`)
- **Pytest Sweep Baseline:** `1591 passed, 8 failed, 0 skipped, 1 xfailed in 16.02s`
- **Total Observed Errors (`ERR-xxx`):** `38` (`6 OPEN`, `1 MITIGATED`, `31 RESOLVED`)
- **Total Anticipated Risks (`RISK-xxx`):** `7` (`3 COVERED`, `4 UNCOVERED`)
- **QA Coverage Ratio:** `33/38 (86.84%) Covered` (`2 Partial`, `3 Uncovered`)
- **Stage 3A Lazy-Loaded Track Engine & Convergent Creative Chain Milestone (`tracks/`, `inputs/`, Commit `f11793c` auditing `82afe47`):** Implemented Phase 3A track plugin architecture (`TrackPlugin`, `TrackMetadata`, `ProductionTopic`, `ProductionQueueManager`) and lazy input adapters (`ManualInputAdapter`, deferred `RssInputAdapter`) with strict zero-eager-import registries. Remediated Contract Verification Blocker #1 (`ERR-034`) by removing eager concrete adapter imports from `content_creation.inputs.__init__.py` and eliminating artificial test masking in `tests/test_inputs.py`. Resolved Mypy strict redundant cast in `tracks/base.py` (`ERR-035`), missing PyYAML stubs in `education/plugin.py` (`ERR-036`), and regex mismatch in `test_gaming_track_stub_behavior` (`ERR-037`). Upgraded test coverage for production queue cross-process race conditions (`RISK-007`) to covered via multi-threaded stress tests. Documented and locked Stage 4 candidate prioritization defect in `ContentIntelligenceService` (`ERR-038`) via strict xfail regression contract.
- **Phase 2D Creator Usability QA Verification Suite (`qa-test-engineer`, Commit `8d0faff`):** Executed 92 targeted QA tests (92 passed, 0 failed in 11.67s; 1482 passed overall) verifying fail-fast auth circuit breaker (`ERR-026`), zero-DDL read-only table probes (`ERR-027`), AST deprecation audits (`ERR-022`), and full interactive AppTest coverage across Streamlit UI pages (`ERR-028`..`ERR-033`).
- **Creator Usability & UI Polish Milestone (`UI-003`..`UI-008`, `REL-001`, `REL-002`):** Resolved 8 creator workflow, reliability, and UI presentation defects on `feat/phase2d-creator-usability`; added fail-fast auth circuit breaker for Gemini 400 `API_KEY_INVALID` errors (`ERR-026`); eliminated hot-path SQLite DDL execution via read-only `sqlite_master` probes (`ERR-027`); modernized deprecated parameters and fixed KaTeX formatting artifacts across Streamlit Pages 0–6 (`ERR-022`, `ERR-028`..`ERR-033`).
- **SQLite Consolidation Milestone (`ARCH-001`, `UI-002`, `PERF-001`):** Consolidated 6 fragmented discrete SQLite database files into single WAL-mode database `data/content_factory.db` via centralized factory in `platform/storage/database.py`; eliminated all inline DDL schema checks from Streamlit render hot paths (`ServiceClient.get_operations_snapshot()` and `get_notification_connection()`).
- **Deprecation Warnings Ratchet Milestone:** Completely retired legacy Server-Sent Events (SSE) streaming daemon and connection manager per ADR-001 (`ERR-004`, `DEAD-004`), eliminating all 35 deprecation warnings repository-wide (down to 0 warnings).
- **Windows Python Hygiene Milestone (`windows-python-hygiene`):** Resolved the final 2 Windows CP1252 file I/O and assertion failures via explicit `encoding="utf-8"` in `DryRunValidator.export_markdown` (`ERR-011`) and `tests/test_youtube_shorts_generation.py:719` (`ERR-012`).
- **Pending Operator Hygiene Action (`UI-005`):** 26 pre-existing 0-byte staged files (`data/staged/*.json`) and 5 pre-existing 0-byte storyboards (`data/storyboards/*.json`) safely guarded in code; pending operator execution of PowerShell cleanup: `Get-ChildItem -Path 'data/staged/*.json', 'data/storyboards/*.json' | Where-Object { $_.Length -eq 0 } | Remove-Item -Force`.
- **Runtime Friction Notes:** Windows pytest cache file locking (`.pytest_cache\v\cache\nodeids`, `ERR-023`) and coverage database locking (`.coverage`, `ERR-019`) mitigated via `-o addopts="" -p no:cov -p no:cacheprovider`; Mypy metastore database lock (`.mypy_cache`, `ERR-025`) mitigated via `--cache-dir "$env:TEMP\mypy_cache"`.

---

## 2. Stage x Error Class Heatmap

| Stage / Scope | TRANSPORT | SCHEMA | DATA_IO | QUALITY | STATE_CONCURRENCY | PLATFORM | STATIC_TYPING | BUDGET_CONFIG | Total |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Stage 1: Ingestion | 0 | 1 | 2 | 0 | 0 | 0 | 1 | 0 | 4 |
| Stage 2: Scoring | 0 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 3 |
| Stage 3: Briefs | 0 | 1 | 0 | 1 | 0 | 0 | 2 | 1 | 5 |
| Stage 4: Intelligence | 0 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 2 |
| Stage 5: Storyboard | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Stage 6: Assets | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| Stage 7: Review | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 |
| Stage 8: Manifest | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Stage 9: Planning | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| Stage 10: Dry Run | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| Stage 11: Analytics | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Stage 12: Event Store | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 |
| Stage 13: Metrics | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Stage 14: Audit | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Stage 15: Jobs | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Stage 16: Notifications | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 |
| UI Presentation Tier | 0 | 1 | 0 | 2 | 4 | 0 | 3 | 0 | 10 |
| CLI Entrypoint | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 3 |
| Infra / Tooling | 0 | 0 | 0 | 0 | 0 | 5 | 0 | 0 | 5 |
| **Total** | **0** | **7** | **3** | **5** | **5** | **6** | **11** | **1** | **38** |

---

## 3. Master Summary Ledger

| ID | Title | Stage / Scope | Error Class | Severity | Status | QA Coverage | First Seen | Resolved In |
|:---|:---|:---|:---|:---|:---|:---|:---|:---:|
| `ERR-001` | CLI Main Scope Local sys and timedelta Variable Shadowing | CLI Entrypoint | `CODE_STATIC_TYPING` | High | `RESOLVED` | `COVERED` | `5bbee84` | `96ec8d7` |
| `ERR-002` | Event Store Replay Non-Deterministic UUID String Tie-Breaker | Stage 12: Event Store | `STATE_WORKFLOW_CONCURRENCY` | Medium | `RESOLVED` | `COVERED` | `5bbee84` | `74a0031` |
| `ERR-003` | Issue Runner Subprocess Spawns POSIX bash on Windows Hosts | Infra / Tooling | `ENVIRONMENT_PLATFORM` | Medium | `RESOLVED` | `COVERED` | `5bbee84` | `91cd668` |
| `ERR-004` | Notification SSE Server IPv6 Localhost Socket Connect Denial and Legacy JS Iframe (UI-004, DEAD-004) | Stage 16: Notifications | `ENVIRONMENT_PLATFORM` | Medium | `RESOLVED` | `COVERED` | `5bbee84` | `e92cd16` |
| `ERR-005` | Brief Generator Fallback Leaks ReviewStatus String into Recommended Formats | Stage 3: Briefs | `QUALITY_GROUNDING` | Medium | `RESOLVED` | `COVERED` | `5bbee84` | `775cea2` |
| `ERR-006` | 0-Byte Storyboard JSON Truncation Triggers JSONDecodeError in Asset Generation and Storyboard Loader (UI-001) | Stage 6: Assets | `DATA_ENCODING_IO` | High | `RESOLVED` | `COVERED` | `5bbee84` | `f2e8c78` |
| `ERR-007` | Scoring Component Float Rounding Drift Violates Score Consistency Invariant | Stage 2: Scoring | `QUALITY_GROUNDING` | Low | `RESOLVED` | `COVERED` | `5bbee84` | `b2ebad1` |
| `ERR-008` | Teaser RSS Feed Items Discarded Prematurely by Insufficient Text Filter | Stage 2: Scoring | `QUALITY_GROUNDING` | Medium | `OPEN` | `UNCOVERED` | `5bbee84` | `-` |
| `ERR-009` | CLI Subcommand Drift vs Documentation for Content Intelligence and Storyboards | CLI Entrypoint | `CODE_STATIC_TYPING` | Medium | `RESOLVED` | `COVERED` | `5bbee84` | `b69115d` |
| `ERR-010` | AppContainer Sandbox Permission Denial on Storage Directory Writeability Probe | Infra / Tooling | `ENVIRONMENT_PLATFORM` | Medium | `OPEN` | `COVERED` | `5bbee84` | `-` |
| `ERR-011` | Windows CP1252 File I/O Encoding and Charmap Export Failures | Stage 1: Ingestion | `DATA_ENCODING_IO` | Low | `RESOLVED` | `COVERED` | `5bbee84` | `e30e4ac` |
| `ERR-012` | CLI Monolithic Scope Collisions and Windows Test Prompt Encoding Mojibake | CLI Entrypoint | `CODE_STATIC_TYPING` | Medium | `RESOLVED` | `COVERED` | `5bbee84` | `e30e4ac` |
| `ERR-013` | TopicItem Domain Model Typing.Any Metadata Leak | Stage 1: Ingestion | `SCHEMA_VALIDATION` | Medium | `RESOLVED` | `COVERED` | `5bbee84` | `3846d2d` |
| `ERR-014` | ScoredTopicItem Inherited Typing.Any Metadata Persistence Leak | Stage 2: Scoring | `SCHEMA_VALIDATION` | Medium | `RESOLVED` | `COVERED` | `5bbee84` | `3846d2d` |
| `ERR-015` | WeeklyCalendar Config Snapshot Raw Untyped Dict Leak | Stage 9: Planning | `SCHEMA_VALIDATION` | Low | `RESOLVED` | `COVERED` | `5bbee84` | `3846d2d` |
| `ERR-016` | ContentIntelligence Quality Status Unvalidated String Leak | Stage 4: Intelligence | `SCHEMA_VALIDATION` | Medium | `RESOLVED` | `COVERED` | `5bbee84` | `3846d2d` |
| `ERR-017` | AssetCheck Review Status Unvalidated String Leak in Dry Run | Stage 10: Dry Run | `SCHEMA_VALIDATION` | Medium | `RESOLVED` | `COVERED` | `5bbee84` | `3846d2d` |
| `ERR-018` | 0-Byte Staged JSON Truncation Triggers JSONDecodeError in Ingestion Staged Store | Stage 1: Ingestion | `DATA_ENCODING_IO` | Medium | `OPEN` | `COVERED` | `f6c3f43` | `-` |
| `ERR-019` | Windows File Lock Contention on .coverage Database During Pytest Invocations | Infra / Tooling | `ENVIRONMENT_PLATFORM` | Low | `OPEN` | `UNCOVERED` | `f6c3f43` | `-` |
| `ERR-020` | Operations Dashboard Direct SQLite Connection and Inline DDL Schema Violations (UI-002, PERF-001) | UI Presentation Tier | `STATE_WORKFLOW_CONCURRENCY` | High | `RESOLVED` | `COVERED` | `5bbee84` | `5ee9e78` |
| `ERR-021` | Timeline Component Direct Backend SQLite Persistence Coupling (UI-003) | UI Presentation Tier | `STATE_WORKFLOW_CONCURRENCY` | Medium | `RESOLVED` | `COVERED` | `5bbee84` | `c8acfb1` |
| `ERR-022` | Streamlit Runtime Deprecated Parameters and Legacy Component Warnings (UI-006) | UI Presentation Tier | `CODE_STATIC_TYPING` | Low | `RESOLVED` | `COVERED` | `5bbee84` | `f97d275` |
| `ERR-023` | Windows Pytest Cache Lock Contention on .pytest_cache During Rapid Invocations | Infra / Tooling | `ENVIRONMENT_PLATFORM` | Low | `OPEN` | `UNCOVERED` | `1904b6d` | `-` |
| `ERR-024` | Unreferenced Dead Code Paths and Deprecated Properties in Workflow Executor, Context, and CLI (DEAD-001, DEAD-002, DEAD-005) | Stage 7: Review | `CODE_STATIC_TYPING` | Low | `RESOLVED` | `COVERED` | `5bbee84` | `ce3f0a0` |
| `ERR-025` | Windows Mypy Metastore SQLite Lock Contention on .mypy_cache During Type Checking | Infra / Tooling | `ENVIRONMENT_PLATFORM` | Low | `MITIGATED` | `PARTIAL` | `c9343c9` | `-` |
| `ERR-026` | Batch LLM Generation Loop Non-Retryable Auth Error Iteration Delay (REL-001) | Stage 3: Briefs | `BUDGET_QUOTA_CONFIG` | High | `RESOLVED` | `COVERED` | `5bbee84` | `2284078` |
| `ERR-027` | Unconditional SQLite DDL Schema Execution on Application Hot Paths (REL-002, PERF-001) | UI Presentation Tier | `STATE_WORKFLOW_CONCURRENCY` | High | `RESOLVED` | `COVERED` | `5bbee84` | `121e944` |
| `ERR-028` | Streamlit Markdown KaTeX Math Parse Failure on Arrow Escape Sequences (UI-003) | UI Presentation Tier | `QUALITY_GROUNDING` | Low | `RESOLVED` | `COVERED` | `5bbee84` | `f97d275` |
| `ERR-029` | Non-Functional Scoring Weight Controls Obscuring Primary Pipeline Actions (UI-004) | UI Presentation Tier | `CODE_STATIC_TYPING` | Low | `RESOLVED` | `COVERED` | `5bbee84` | `f97d275` |
| `ERR-030` | Redundant Stacked Brief Summary Display in Editorial Review Console (UI-005) | UI Presentation Tier | `QUALITY_GROUNDING` | Low | `RESOLVED` | `COVERED` | `5bbee84` | `f97d275` |
| `ERR-031` | Raw Python List Representation Leaked for Manifest Blocking Reasons (UI-006) | UI Presentation Tier | `SCHEMA_VALIDATION` | Low | `RESOLVED` | `COVERED` | `5bbee84` | `e222f19` |
| `ERR-032` | Retired SSE Streaming Subsystem Retained in Operations Health Check (UI-007) | UI Presentation Tier | `CODE_STATIC_TYPING` | Low | `RESOLVED` | `COVERED` | `5bbee84` | `f97d275` |
| `ERR-033` | False-Positive Worker Daemon Offline Warning in Manual Operating Mode (UI-008) | UI Presentation Tier | `STATE_WORKFLOW_CONCURRENCY` | Low | `RESOLVED` | `COVERED` | `5bbee84` | `f97d275` |
| `ERR-034` | Concrete Input Adapter Eager Imports in Package Init Defeating Lazy Registry Isolation | Stage 1: Ingestion | `CODE_STATIC_TYPING` | High | `RESOLVED` | `COVERED` | `12b0b3b` | `82afe47` |
| `ERR-035` | Mypy Strict Redundant Literal Cast in Topic Unpin State Transition | Stage 3: Briefs | `CODE_STATIC_TYPING` | Low | `RESOLVED` | `COVERED` | `12b0b3b` | `12b0b3b` |
| `ERR-036` | Missing Third-Party PyYAML Type Stubs in Education Track Configuration Loader | Stage 3: Briefs | `CODE_STATIC_TYPING` | Low | `RESOLVED` | `COVERED` | `12b0b3b` | `12b0b3b` |
| `ERR-037` | Track Status Literal Underscore vs Spaced Regex Mismatch in Gaming Stub Behavior Test | Stage 3: Briefs | `SCHEMA_VALIDATION` | Low | `RESOLVED` | `COVERED` | `12b0b3b` | `12b0b3b` |
| `ERR-038` | Content Intelligence Service Leaked Loop Variable Inverts Priority Slicing and Candidate Filtering | Stage 4: Intelligence | `CODE_STATIC_TYPING` | Medium | `OPEN` | `PARTIAL` | `7b80e06` | `-` |

---

## 4. Detailed Observed Error Cards

### `ERR-001`: CLI Main Scope Local sys and timedelta Variable Shadowing
- **Stage / Scope:** CLI Entrypoint
- **Error Class:** `CODE_STATIC_TYPING`
- **Severity:** High
- **Status:** `RESOLVED` (`resolved_in_commit: 96ec8d7`)
- **Source Evidence:** `docs/audit/03-drift-and-defects-register.md:11`, `docs/audit/handoffs/fix-phase1a-core-defects.md:11, 20-21`
- **Exception / Symptom:** cannot access local variable 'sys' where it is not associated with a value / cannot access local variable 'timedelta'
- **Root Cause Location:** `src/content_creation/cli.py:1350`, `src/content_creation/cli.py:1283`, `src/content_creation/cli.py:1338`, `src/content_creation/cli.py:1479`, `src/content_creation/cli.py:1726`
- **Affected Tests / Callsites:**
  - `tests/test_cli.py:test_status_command`
  - `tests/test_cli.py:test_collect_command_real`
  - `tests/test_cli.py:test_collect_command_all`
  - `tests/test_plan_week_default_date_uses_unshadowed_timedelta`
- **Reproduction Command:** `uv run python -m pytest tests/test_cli.py -k test_status_command --no-cov`
- **Recommended Runtime Policy:** `CODE_REFACTOR_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Add test_exception_handler_uses_unshadowed_sys verifying sys.stderr write on exception and test_plan_week_default_date_uses_unshadowed_timedelta.

---

### `ERR-002`: Event Store Replay Non-Deterministic UUID String Tie-Breaker
- **Stage / Scope:** Stage 12: Event Store
- **Error Class:** `STATE_WORKFLOW_CONCURRENCY`
- **Severity:** Medium
- **Status:** `RESOLVED` (`resolved_in_commit: 74a0031`)
- **Source Evidence:** `docs/audit/03-drift-and-defects-register.md:12`, `docs/audit/handoffs/fix-phase1a-core-defects.md:22-25`
- **Exception / Symptom:** list_after_event returns empty list due to random UUID string comparison on identical timestamps
- **Root Cause Location:** `src/content_creation/events/store/sqlite_repository.py:205-206`
- **Affected Tests / Callsites:**
  - `tests/test_event_persistence.py:test_list_after_event`
  - `tests/test_event_persistence.py:test_replay_after_event`
  - `tests/test_event_persistence.py:test_replay_after_event_for_sse`
  - `tests/test_event_persistence.py:test_sse_recovery_no_duplicate_delivery`
- **Reproduction Command:** `uv run python -m pytest tests/test_event_persistence.py:test_list_after_event --no-cov`
- **Recommended Runtime Policy:** `DETERMINISTIC_STATE_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Add test_list_after_event_identical_timestamps_deterministic enforcing rowid sorting on events with identical timestamps and inverted UUID strings.

---

### `ERR-003`: Issue Runner Subprocess Spawns POSIX bash on Windows Hosts
- **Stage / Scope:** Infra / Tooling
- **Error Class:** `ENVIRONMENT_PLATFORM`
- **Severity:** Medium
- **Status:** `RESOLVED` (`resolved_in_commit: 91cd668`)
- **Source Evidence:** `docs/audit/03-drift-and-defects-register.md:13`, `tests/test_issue_runner.py:323`, `docs/audit/handoffs/refactor-phase2a-typer-cli.md:41-45`, `docs/audit/verification/refactor-phase2a-typer-cli-b09f85b.md:91`, `docs/audit/qa/refactor-phase2a-typer-cli.md:15-24, 92`
- **Exception / Symptom:** [WinError 1920] The file cannot be accessed by the system when invoking subprocess with bash on Windows (due to 0-byte WindowsApps UWP stub at AppData\Local\Microsoft\WindowsApps\bash.exe)
- **Root Cause Location:** `scripts/issue_runner.py:622-647`
- **Affected Tests / Callsites:**
  - `tests/test_issue_runner.py (83 tests in suite now pass on Windows)`
  - `tests/test_issue_runner.py:test_validation_sequential_failure_stops_block`
  - `tests/test_issue_runner.py:test_validation_successful_sequential_commands_pass`
  - `tests/test_issue_runner.py:test_validation_multiple_blocks_stop_at_first_failure`
  - `tests/test_issue_runner.py:test_validation_uses_bash_pipefail`
  - `tests/test_issue_runner.py:test_get_bash_executable_non_windows`
  - `tests/test_issue_runner.py:test_get_bash_executable_windows_valid_candidate_in_path`
  - `tests/test_issue_runner.py:test_get_bash_executable_windows_skips_windowsapps_stub_and_finds_git_bash`
  - `tests/test_issue_runner.py:test_get_bash_executable_windows_git_relative_paths`
  - `tests/test_issue_runner.py:test_get_bash_executable_windows_program_files_fallback`
  - `tests/test_issue_runner.py:test_get_bash_executable_windows_program_files_x86_fallback`
  - `tests/test_issue_runner.py:test_get_bash_executable_windows_fallback_to_bare_bash_when_not_found`
  - `tests/test_issue_runner.py:test_run_validation_blocks_invokes_resolved_bash_with_pipefail`
  - `tests/test_issue_runner.py:test_run_validation_blocks_short_circuit_and_error_propagation`
  - `tests/test_issue_runner.py:test_run_validation_blocks_empty_list`
- **Reproduction Command:** `uv run python -m pytest tests/test_issue_runner.py --no-cov`
- **Recommended Runtime Policy:** `CROSS_PLATFORM_GUARD`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Parametrize test_issue_runner.py to inspect sys.platform and verify get_bash_executable() discovers Git Bash or falls back gracefully without WinError 1920.

---

### `ERR-004`: Notification SSE Server IPv6 Localhost Socket Connect Denial and Legacy JS Iframe (UI-004, DEAD-004)
- **Stage / Scope:** Stage 16: Notifications
- **Error Class:** `ENVIRONMENT_PLATFORM`
- **Severity:** Medium
- **Status:** `RESOLVED` (`resolved_in_commit: e92cd16`)
- **Source Evidence:** `docs/audit/03-drift-and-defects-register.md:14 (DEF-004), 25 (DEAD-004)`, `docs/refactor/adrs/001-native-fragments-and-ui-facades.md (ADR-001)`, `docs/refactor/tasks/phase2b-ui-and-fragments.md:36-39, 53 (UI-004)`, `docs/audit/handoffs/refactor-phase2b-ui-and-fragments.md:22, 27-28`, `docs/audit/verification/refactor-phase2b-ui-and-fragments-a13ff82.md:101, 128-130`, `docs/audit/qa/refactor-phase2b-ui-and-fragments.md:60, 113-116`, `docs/audit/handoffs/refactor-phase2c-sqlite-consolidation.md:31-37`, `docs/audit/verification/refactor-phase2c-sqlite-consolidation-21d9b27.md:155`, `docs/audit/qa/refactor-phase2c-sqlite-consolidation.md:29-31, 60, 92-94`
- **Exception / Symptom:** [WinError 10013] An attempt was made to access a socket in a way forbidden by its access permissions / broken JS postMessage bridge in embedded iframe. Completely resolved per ADR-001: retired SSE background server, connection manager (DEAD-004), publisher, and iframe in favor of native Streamlit @st.fragment polling; purged client connection manager instantiation and eliminated all 35 deprecation warnings repository-wide in commit e92cd16.
- **Root Cause Location:** `src/content_creation/notifications/streaming/server.py:254`, `src/content_creation/notifications/streaming/connection_manager.py:51`, `src/content_creation/notifications/streaming/publisher.py:1-40`, `src/content_creation/ui/components/sse_client.py:1-42`, `src/content_creation/ui/services/client.py:29-31, 576-581`, `tests/test_notification_streaming.py:43`, `tests/test_notification_streaming.py:457`
- **Affected Tests / Callsites:**
  - `tests/test_notification_streaming.py:TestSSEStreamingRetiral`
  - `tests/test_notification_streaming.py:test_deprecated_streaming_stubs_are_retired`
  - `tests/test_notification_streaming.py:test_notification_stream_event_serialization`
  - `tests/test_ui_pages.py:test_all_pages_render_without_exceptions`
  - `tests/test_ui_pages.py:test_notification_badge_and_summary_fragments`
  - `tests/test_ui_client.py:test_deprecated_sse_shims_are_safe_noops`
  - `tests/test_ui_client.py:test_notification_facade_methods`
- **Reproduction Command:** `uv run python -m pytest tests/test_notification_streaming.py -o addopts="" -p no:cov`
- **Recommended Runtime Policy:** `CROSS_PLATFORM_GUARD`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Verify tests/test_notification_streaming.py asserts clean retirement of deprecated SSE server and connection manager, and assert full test suite executes with 0 deprecation warnings.

---

### `ERR-005`: Brief Generator Fallback Leaks ReviewStatus String into Recommended Formats
- **Stage / Scope:** Stage 3: Briefs
- **Error Class:** `QUALITY_GROUNDING`
- **Severity:** Medium
- **Status:** `RESOLVED` (`resolved_in_commit: 775cea2`, `mitigated_in_commit: aabeeeb`)
- **Source Evidence:** `docs/audit/handoffs/fix-phase1a-core-defects.md:26-30, 97-100`, `docs/audit/verification/fix-phase1a-core-defects-f738dc9.md:93-97, 127-130`, `docs/audit/handoffs/fix-phase1b-data-and-schemas.md:18-19, 81-84`, `docs/audit/verification/fix-phase1b-data-and-schemas-a0a799b.md:78-81`, `docs/audit/qa/fix-phase1b-data-and-schemas.md:16-17`
- **Exception / Symptom:** Brief fallback sets recommended_formats=['needs_review'], causing downstream manifest builder to warn on unknown format and fallback to short_video
- **Root Cause Location:** `src/content_creation/generation/brief.py:71`, `src/content_creation/manifest.py:189-195`
- **Affected Tests / Callsites:**
  - `tests/test_manifest.py:test_upstream_brief_generator_fallback_does_not_leak_review_status`
  - `tests/test_manifest.py:test_recommended_formats_filters_review_status_leak`
  - `tests/test_manifest.py:test_recommended_formats_with_only_review_status_defaults_cleanly`
  - `tests/test_manifest.py:test_recommended_formats_genuine_unknown_format_logs_warning`
  - `tests/test_phase1b_qa.py:test_fallback_brief_generates_valid_short_video_without_leak`
  - `tests/test_phase1b_qa.py:test_fallback_brief_triggered_by_malformed_json_response`
  - `tests/test_phase1b_qa.py:test_manifest_builder_filters_all_review_status_leak_variants`
  - `tests/test_phase1b_qa.py:test_manifest_builder_preserves_valid_formats_in_mixed_list`
- **Reproduction Command:** `uv run python -m pytest tests/test_manifest.py -k test_upstream_brief_generator_fallback_does_not_leak_review_status --no-cov`
- **Recommended Runtime Policy:** `ENRICHMENT_OR_CRITIC_LOOP`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Verify test_upstream_brief_generator_fallback_does_not_leak_review_status asserts fallback brief recommended_formats produces valid format ('short_video') without 'needs_review'.

---

### `ERR-006`: 0-Byte Storyboard JSON Truncation Triggers JSONDecodeError in Asset Generation and Storyboard Loader (UI-001)
- **Stage / Scope:** Stage 6: Assets
- **Error Class:** `DATA_ENCODING_IO`
- **Severity:** High
- **Status:** `RESOLVED` (`resolved_in_commit: f2e8c78`)
- **Source Evidence:** `Live pipeline smoke test: generate-assets --top 2`, `docs/refactor/tasks/phase2b-ui-and-fragments.md:40-44, 50 (UI-001)`, `docs/audit/handoffs/refactor-phase2b-ui-and-fragments.md:18, 25, 43-47`, `docs/audit/verification/refactor-phase2b-ui-and-fragments-a13ff82.md:99, 120-125`, `Note: UI-005 tracks pending operator removal of 5 pre-existing 0-byte storyboards on disk`, `docs/audit/qa/refactor-phase2b-ui-and-fragments.md:17-36, 51, 55, 57, 117-121`
- **Exception / Symptom:** Failed to load Storyboard <topic_id>.json: Expecting value: line 1 column 1 (char 0), crashing UI storyboard page and causing AssetGenerationService to skip asset generation. Resolved in JsonRepository with st_size == 0 guard, UTF-8/cp1252 fallback, atomic os.replace temp write, and client.storyboard_file_exists() UI diagnostics.
- **Root Cause Location:** `src/content_creation/platform/storage/json_repository.py:34-45`, `src/content_creation/platform/storage/json_repository.py:65-75`, `src/content_creation/ui/pages/4_storyboard.py:78-105`, `src/content_creation/ui/pages/5_asset_workshop.py:120-135`
- **Affected Tests / Callsites:**
  - `tests/test_json_repository.py:test_load_file_zero_byte_warning_returns_none`
  - `tests/test_json_repository.py:test_get_storyboard_corrupt_logs_error`
  - `tests/test_json_repository.py:test_atomic_write_creates_valid_json`
  - `tests/test_manifest.py:TestStoryboardFaultInjectionAndUpstreamProbes::test_load_storyboard_handles_empty_or_truncated_file`
  - `tests/test_ui_pages.py:test_all_pages_render_without_exceptions`
  - `tests/test_json_repository.py:test_get_zero_byte_file_returns_none_and_warns`
  - `tests/test_json_repository.py:test_get_corrupted_json_returns_none_and_warns`
  - `tests/test_json_repository.py:test_list_all_skips_zero_byte_and_corrupt`
  - `tests/test_json_repository.py:test_cp1252_fallback_decoding`
  - `tests/test_json_repository.py:test_exists_on_zero_byte_file_vs_get`
  - `tests/test_json_repository.py:test_get_truncated_json_returns_none`
  - `tests/test_json_repository.py:test_get_non_object_json_returns_none`
  - `tests/test_json_repository.py:test_get_pydantic_validation_error_returns_none`
  - `tests/test_json_repository.py:test_utf8_multibyte_unicode_roundtrip`
  - `tests/test_json_repository.py:test_cp1252_fallback_all_common_smart_punctuation`
  - `tests/test_json_repository.py:test_binary_garbage_unparseable_returns_none`
  - `tests/test_json_repository.py:test_list_all_nonexistent_directory_returns_empty`
  - `tests/test_json_repository.py:test_load_file_nonexistent_returns_none`
  - `tests/test_json_repository.py:test_cp1252_read_exception_handling`
  - `tests/test_json_repository.py:test_filesystem_oserror_handling_in_load`
  - `tests/test_ui_pages.py:test_storyboard_page_handles_corrupt_artifact_gracefully`
  - `tests/test_ui_pages.py:test_asset_workshop_handles_corrupt_storyboard`
  - `tests/test_ui_client.py:test_storyboard_file_exists_and_get_storyboard_matrix`
- **Reproduction Command:** `uv run python -m pytest tests/test_json_repository.py tests/test_manifest.py -k test_load_storyboard_handles_empty_or_truncated_file -o addopts="" -p no:cov`
- **Recommended Runtime Policy:** `DEFENSIVE_IO_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Verify tests/test_json_repository.py asserts 0-byte and corrupted storyboards log structured warnings and return None, while tests/test_ui_pages.py asserts corrupted files display clear UI diagnostic warnings rather than unhandled JSONDecodeError crashes.

---

### `ERR-007`: Scoring Component Float Rounding Drift Violates Score Consistency Invariant
- **Stage / Scope:** Stage 2: Scoring
- **Error Class:** `QUALITY_GROUNDING`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: b2ebad1`)
- **Source Evidence:** `Live pipeline smoke test: score-topics validation log`, `src/content_creation/scoring/validation.py:49`, `docs/audit/handoffs/fix-phase1b-data-and-schemas.md:24, 29`, `docs/audit/verification/fix-phase1b-data-and-schemas-a0a799b.md:82`, `docs/audit/qa/fix-phase1b-data-and-schemas.md:23`
- **Exception / Symptom:** Score inconsistency: priority_score (65.75) != sum of components (65.76) flagged across multiple scored topics due to floating-point representation drift
- **Root Cause Location:** `src/content_creation/scoring/base.py:108-115`, `src/content_creation/scoring/validation.py:48-50`
- **Affected Tests / Callsites:**
  - `tests/test_scoring.py:test_score_consistency_rule_tolerates_float_rounding_drift`
  - `tests/test_phase1b_qa.py:test_score_consistency_rule_drift_bva`
  - `tests/test_phase1b_qa.py:test_score_consistency_rule_disabled_when_config_false`
- **Reproduction Command:** `uv run python -m pytest tests/test_scoring.py:test_score_consistency_rule_tolerates_float_rounding_drift --no-cov`
- **Recommended Runtime Policy:** `ENRICHMENT_OR_CRITIC_LOOP`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Add test_score_consistency_rule_tolerates_float_rounding_drift verifying 0.05 tolerance threshold ignores harmless floating-point delta while flagging genuine inconsistencies > 0.05.

---

### `ERR-008`: Teaser RSS Feed Items Discarded Prematurely by Insufficient Text Filter
- **Stage / Scope:** Stage 2: Scoring
- **Error Class:** `QUALITY_GROUNDING`
- **Severity:** Medium
- **Status:** `OPEN` (None)
- **Source Evidence:** `Live pipeline smoke test: score-topics execution summary`, `src/content_creation/scoring/engine.py:252-254`
- **Exception / Symptom:** 290 out of 2048 topics rejected as insufficient_text when raw_text < 100 chars, discarding flagship posts (GPT-4o System Card, Introducing OpenAI o1)
- **Root Cause Location:** `src/content_creation/scoring/engine.py:252`
- **Affected Tests / Callsites:**
  - *None / Statically detected*
- **Reproduction Command:** `uv run python -c "from content_creation.scoring.engine import ScoringEngine; from content_creation.scoring.config import ScoringConfig; from content_creation.models.topic import TopicItem; t = TopicItem(id='test', title='Introducing OpenAI o1', url='https://openai.com/index/o1', source='openai', category='release', raw_text='Short teaser'); e = ScoringEngine(ScoringConfig()); res = e.score_items([t]); print(res['rejected'][0].rejection_reason)"`
- **Recommended Runtime Policy:** `ENRICHMENT_OR_CRITIC_LOOP`
- **QA Coverage Status:** `UNCOVERED`
- **QA Test Directive:** Add test_short_teaser_flagged_for_enrichment asserting that topics with short raw_text but high-credibility sources trigger an enrichment fetch rather than immediate rejection.

---

### `ERR-009`: CLI Subcommand Drift vs Documentation for Content Intelligence and Storyboards
- **Stage / Scope:** CLI Entrypoint
- **Error Class:** `CODE_STATIC_TYPING`
- **Severity:** Medium
- **Status:** `RESOLVED` (`resolved_in_commit: b69115d`)
- **Source Evidence:** `README.md:445, 448`, `docs/audit/handoffs/refactor-phase2a-typer-cli.md:23`, `docs/audit/verification/refactor-phase2a-typer-cli-b09f85b.md:89`, `docs/audit/qa/refactor-phase2a-typer-cli.md:25-34, 93`
- **Exception / Symptom:** cli.py: error: argument command: invalid choice: 'generate-ci' / 'generate-storyboards' when following README.md operational instructions; now implemented as Typer subcommands generate-ci and generate-storyboards with --top and --topic-id options
- **Root Cause Location:** `src/content_creation/cli/pipeline.py:84-148`
- **Affected Tests / Callsites:**
  - `tests/test_cli.py:TestCLI::test_generate_ci_and_storyboards_commands`
  - `tests/test_cli.py:test_generate_ci_custom_top_and_topic_id`
  - `tests/test_cli.py:test_generate_ci_default_targets_all_with_default_top`
  - `tests/test_cli.py:test_generate_ci_unrecognized_all_option_returns_usage_error`
  - `tests/test_cli.py:test_generate_ci_executor_failure_returns_exit_code_1`
  - `tests/test_cli.py:test_generate_ci_missing_gemini_api_key_passes_none`
  - `tests/test_cli.py:test_generate_storyboards_custom_top_and_topic_id`
  - `tests/test_cli.py:test_generate_storyboards_default_targets_all_with_default_top`
  - `tests/test_cli.py:test_generate_storyboards_unrecognized_all_option_returns_usage_error`
  - `tests/test_cli.py:test_generate_storyboards_executor_failure_returns_exit_code_1`
  - `tests/test_cli.py:test_generate_storyboards_missing_gemini_api_key_passes_none`
- **Reproduction Command:** `uv run python -m content_creation.cli generate-ci --top 5`
- **Recommended Runtime Policy:** `CODE_REFACTOR_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Add comprehensive tests verifying generate-ci and generate-storyboards handle missing API keys, invalid topic IDs, and failure responses from WorkflowActionExecutor.

---

### `ERR-010`: AppContainer Sandbox Permission Denial on Storage Directory Writeability Probe
- **Stage / Scope:** Infra / Tooling
- **Error Class:** `ENVIRONMENT_PLATFORM`
- **Severity:** Medium
- **Status:** `OPEN` (None)
- **Source Evidence:** `docs/audit/verification/fix-phase1a-core-defects-f738dc9.md:146`, `Live pytest sweep within AppContainer sandbox`
- **Exception / Symptom:** PermissionError: [WinError 13] Access is denied: '[USER_HOME]/.../.write_test_*' during LocalStorage initialization under AppContainer sandbox
- **Root Cause Location:** `src/content_creation/storage/local.py:64-70`
- **Affected Tests / Callsites:**
  - `tests/test_cli.py:TestCLI::test_status_command`
  - `tests/test_cli.py:TestCLI::test_collect_command_real`
  - `tests/test_cli.py:TestCLI::test_collect_command_all`
  - `tests/test_cli.py:TestCLI::test_plan_week_default_date_uses_unshadowed_timedelta`
  - `tests/test_cli.py:TestCLI::test_generate_ci_and_storyboards_commands`
- **Reproduction Command:** `uv run python -m pytest tests/test_cli.py --no-cov`
- **Recommended Runtime Policy:** `CROSS_PLATFORM_GUARD`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Update LocalStorage._verify_writeable to probe data/ subdirectory rather than workspace root, avoiding AppContainer ACL permission blocks on root.

---

### `ERR-011`: Windows CP1252 File I/O Encoding and Charmap Export Failures
- **Stage / Scope:** Stage 1: Ingestion
- **Error Class:** `DATA_ENCODING_IO`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: e30e4ac`)
- **Source Evidence:** `docs/audit/handoffs/fix-phase1a-core-defects.md:101-103`, `docs/audit/verification/fix-phase1a-core-defects-f738dc9.md:131-135`, `docs/audit/handoffs/fix-phase1b-data-and-schemas.md:25, 30`, `docs/audit/verification/fix-phase1b-data-and-schemas-a0a799b.md:81`, `docs/audit/qa/fix-phase1b-data-and-schemas.md:24`, `docs/audit/handoffs/refactor-phase2c-sqlite-consolidation.md:28-29`, `docs/audit/verification/refactor-phase2c-sqlite-consolidation-21d9b27.md:96, 157`, `docs/audit/qa/refactor-phase2c-sqlite-consolidation.md:27-28, 60, 89-91`
- **Exception / Symptom:** 'utf-8' codec can't decode byte 0x97 in position 360 when reading staged JSON files; and UnicodeEncodeError: 'charmap' codec can't encode character '\u2713' (and '\u2717') on native Windows CP1252 codepage during dry-run markdown export. Resolved via explicit encoding='utf-8' across storage writes and DryRunValidator.export_markdown.
- **Root Cause Location:** `src/content_creation/storage/local.py:77-90`, `src/content_creation/planning/dryrun.py:177`
- **Affected Tests / Callsites:**
  - `tests/test_dryrun.py:TestDryRunUnicodeEncoding`
  - `tests/test_storage.py:test_local_storage_cp1252_smart_quotes_decoding_fallback`
  - `tests/test_local_storage.py`
  - `tests/test_phase1b_qa.py:test_read_json_clean_utf8_does_not_log_fallback_warning`
  - `tests/test_phase1b_qa.py:test_read_json_cp1252_smart_punctuation_suite`
  - `tests/test_phase1b_qa.py:test_storage_write_methods_enforce_utf8`
  - `tests/test_dryrun.py`
- **Reproduction Command:** `uv run python -m pytest tests/test_dryrun.py tests/test_storage.py -o addopts="" -p no:cov`
- **Recommended Runtime Policy:** `DEFENSIVE_IO_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Verify tests/test_dryrun.py asserts export_markdown writes Unicode symbols (checkmarks, ballot crosses) with UTF-8 encoding on Windows hosts, and tests/test_storage.py asserts LocalStorage handles non-UTF8 smart quotes safely.

---

### `ERR-012`: CLI Monolithic Scope Collisions and Windows Test Prompt Encoding Mojibake
- **Stage / Scope:** CLI Entrypoint
- **Error Class:** `CODE_STATIC_TYPING`
- **Severity:** Medium
- **Status:** `RESOLVED` (`resolved_in_commit: e30e4ac`)
- **Source Evidence:** `docs/audit/handoffs/fix-phase1a-core-defects.md:68-71`, `docs/audit/verification/fix-phase1a-core-defects-f738dc9.md:29, 136-139`, `docs/audit/handoffs/refactor-phase2a-typer-cli.md:18-25, 64-73`, `docs/audit/verification/refactor-phase2a-typer-cli-b09f85b.md:19, 64-73, 90`, `docs/audit/qa/refactor-phase2a-typer-cli.md:35-45, 94`, `docs/audit/handoffs/refactor-phase2c-sqlite-consolidation.md:30`, `docs/audit/verification/refactor-phase2c-sqlite-consolidation-21d9b27.md:97, 158`, `docs/audit/qa/refactor-phase2c-sqlite-consolidation.md:60`
- **Exception / Symptom:** 127 errors in 1 file in monolithic cli.py due to repeated local variable scope collisions and unencoded CP1252 export; decomposed into 7 modular Typer submodules passing mypy --strict with 0 errors. Also resolved unencoded read_text() in tests/test_youtube_shorts_generation.py:719 causing Windows CP1252 mojibake on UTF-8 en-dashes (\u2013) in prompt assertions without modifying frozen prompt files.
- **Root Cause Location:** `src/content_creation/cli/`, `tests/test_youtube_shorts_generation.py:719`
- **Affected Tests / Callsites:**
  - `tests/test_cli.py`
  - `tests/test_cli.py:test_main_programmatic_sequence_argument`
  - `tests/test_cli.py:test_main_programmatic_invalid_command_returns_code_2`
  - `tests/test_cli.py:test_main_programmatic_invalid_option_returns_code_2`
  - `tests/test_cli.py:test_main_unhandled_exception_returns_code_1`
  - `tests/test_cli.py:test_main_click_exception_with_exit_code_and_show_method`
  - `tests/test_cli.py:test_main_click_exception_without_callable_show`
  - `tests/test_cli.py:test_write_text_utf8_unicode_content`
  - `tests/test_cli.py:test_plan_week_markdown_export_utf8_with_unicode_characters`
  - `tests/test_cli.py:test_get_next_monday_bva_and_date_boundaries`
  - `tests/test_cli.py:test_get_next_monday_default_today`
  - `tests/test_cli.py:test_subcommand_dispatch_and_help_text_rendering`
  - `tests/test_youtube_shorts_generation.py:test_prompt_content_requirements`
- **Reproduction Command:** `uv run python -m pytest tests/test_youtube_shorts_generation.py -k test_prompt_content_requirements -o addopts="" -p no:cov`
- **Recommended Runtime Policy:** `CODE_REFACTOR_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Verify test_prompt_content_requirements reads prompt templates using explicit UTF-8 encoding on Windows hosts, and verify mypy --strict passes on cli package.

---

### `ERR-013`: TopicItem Domain Model Typing.Any Metadata Leak
- **Stage / Scope:** Stage 1: Ingestion
- **Error Class:** `SCHEMA_VALIDATION`
- **Severity:** Medium
- **Status:** `RESOLVED` (`resolved_in_commit: 3846d2d`)
- **Source Evidence:** `docs/audit/03-drift-and-defects-register.md:47`, `docs/audit/handoffs/fix-phase1b-data-and-schemas.md:20, 33`, `docs/audit/verification/fix-phase1b-data-and-schemas-a0a799b.md:69`, `docs/audit/qa/fix-phase1b-data-and-schemas.md:18`
- **Exception / Symptom:** TopicItem.metadata was declared as Dict[str, Any] = Field(default_factory=dict), allowing arbitrary unvalidated dictionary structures to bypass Pydantic type validation during ingestion normalization
- **Root Cause Location:** `src/content_creation/models/topic.py:34-60`
- **Affected Tests / Callsites:**
  - `tests/test_models.py:test_topic_metadata_schema_tightening`
  - `tests/test_phase1b_qa.py:test_topic_metadata_typed_and_dynamic_attributes`
  - `tests/test_phase1b_qa.py:test_topic_metadata_mutation_and_keyerror`
  - `tests/test_phase1b_qa.py:test_topic_item_roundtrip_preserves_extra_metadata_fields`
  - `tests/test_phase1b_qa.py:test_topic_storage_roundtrip_with_extra_metadata`
- **Reproduction Command:** `uv run python -m pytest tests/test_models.py:test_topic_metadata_schema_tightening --no-cov`
- **Recommended Runtime Policy:** `GUIDED_SCHEMA_REPAIR`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Add test_topic_metadata_schema_tightening verifying TopicItem uses typed TopicMetadata with extra='allow' and dict access compatibility.

---

### `ERR-014`: ScoredTopicItem Inherited Typing.Any Metadata Persistence Leak
- **Stage / Scope:** Stage 2: Scoring
- **Error Class:** `SCHEMA_VALIDATION`
- **Severity:** Medium
- **Status:** `RESOLVED` (`resolved_in_commit: 3846d2d`)
- **Source Evidence:** `docs/audit/03-drift-and-defects-register.md:48`, `docs/audit/handoffs/fix-phase1b-data-and-schemas.md:20, 33`, `docs/audit/verification/fix-phase1b-data-and-schemas-a0a799b.md:69`, `docs/audit/qa/fix-phase1b-data-and-schemas.md:18-19`
- **Exception / Symptom:** ScoredTopicItem inherited metadata: Dict[str, Any] from TopicItem, permitting arbitrary untyped payloads to propagate across the scoring stage and persist into data/scored/*.json
- **Root Cause Location:** `src/content_creation/models/topic.py:75`
- **Affected Tests / Callsites:**
  - `tests/test_models.py:test_topic_metadata_schema_tightening`
  - `tests/test_phase1b_qa.py:test_scored_topic_item_inherits_topic_metadata_cleanly`
  - `tests/test_phase1b_qa.py:test_scored_topic_item_priority_score_bva`
- **Reproduction Command:** `uv run python -m pytest tests/test_models.py:test_topic_metadata_schema_tightening --no-cov`
- **Recommended Runtime Policy:** `GUIDED_SCHEMA_REPAIR`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Add test_topic_metadata_schema_tightening verifying ScoredTopicItem inherits typed TopicMetadata and validates schema persistence cleanly.

---

### `ERR-015`: WeeklyCalendar Config Snapshot Raw Untyped Dict Leak
- **Stage / Scope:** Stage 9: Planning
- **Error Class:** `SCHEMA_VALIDATION`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: 3846d2d`)
- **Source Evidence:** `docs/audit/03-drift-and-defects-register.md:49`, `docs/audit/handoffs/fix-phase1b-data-and-schemas.md:21, 34`, `docs/audit/verification/fix-phase1b-data-and-schemas-a0a799b.md:70`, `docs/audit/qa/fix-phase1b-data-and-schemas.md:20`
- **Exception / Symptom:** config_snapshot: Dict in WeeklyCalendar used raw unparameterized Dict with no key or value type constraints, allowing arbitrary unconstrained configuration objects to persist in calendar records
- **Root Cause Location:** `src/content_creation/models/calendar.py:23-68`
- **Affected Tests / Callsites:**
  - `tests/test_models.py:test_weekly_calendar_publishing_config_snapshot`
  - `tests/test_phase1b_qa.py:test_publishing_config_snapshot_typed_access_and_dict_compatibility`
  - `tests/test_phase1b_qa.py:test_publishing_config_snapshot_mutation_and_keyerror`
  - `tests/test_phase1b_qa.py:test_weekly_calendar_storage_roundtrip_with_config_snapshot_mutations`
- **Reproduction Command:** `uv run python -m pytest tests/test_models.py:test_weekly_calendar_publishing_config_snapshot --no-cov`
- **Recommended Runtime Policy:** `GUIDED_SCHEMA_REPAIR`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Add test_weekly_calendar_publishing_config_snapshot asserting WeeklyCalendar uses typed PublishingConfigSnapshot preserving backward-compatible dict indexing and JSON serialization.

---

### `ERR-016`: ContentIntelligence Quality Status Unvalidated String Leak
- **Stage / Scope:** Stage 4: Intelligence
- **Error Class:** `SCHEMA_VALIDATION`
- **Severity:** Medium
- **Status:** `RESOLVED` (`resolved_in_commit: 3846d2d`)
- **Source Evidence:** `docs/audit/03-drift-and-defects-register.md:50`, `docs/audit/handoffs/fix-phase1b-data-and-schemas.md:23, 35`, `docs/audit/verification/fix-phase1b-data-and-schemas-a0a799b.md:72`, `docs/audit/qa/fix-phase1b-data-and-schemas.md:21`
- **Exception / Symptom:** quality_status: Optional[str] = None used unconstrained str rather than QualityStatus enum, allowing invalid quality states to bypass Pydantic model validation
- **Root Cause Location:** `src/content_creation/domains/content_intelligence/model.py:53`
- **Affected Tests / Callsites:**
  - `tests/test_models.py:test_content_intelligence_quality_status_schema`
  - `tests/test_phase1b_qa.py:test_content_intelligence_quality_status_valid_variants`
  - `tests/test_phase1b_qa.py:test_content_intelligence_quality_status_invalid_variants_reject`
  - `tests/test_phase1b_qa.py:test_content_intelligence_storage_roundtrip`
- **Reproduction Command:** `uv run python -m pytest tests/test_models.py:test_content_intelligence_quality_status_schema --no-cov`
- **Recommended Runtime Policy:** `GUIDED_SCHEMA_REPAIR`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Add test_content_intelligence_quality_status_schema enforcing QualityStatus enum validation and asserting ValidationError on illegal strings.

---

### `ERR-017`: AssetCheck Review Status Unvalidated String Leak in Dry Run
- **Stage / Scope:** Stage 10: Dry Run
- **Error Class:** `SCHEMA_VALIDATION`
- **Severity:** Medium
- **Status:** `RESOLVED` (`resolved_in_commit: 3846d2d`)
- **Source Evidence:** `docs/audit/03-drift-and-defects-register.md:51`, `docs/audit/handoffs/fix-phase1b-data-and-schemas.md:22, 36`, `docs/audit/verification/fix-phase1b-data-and-schemas-a0a799b.md:71`, `docs/audit/qa/fix-phase1b-data-and-schemas.md:22`
- **Exception / Symptom:** AssetCheck.review_status was typed as unconstrained str instead of ReviewStatus enum or DryRunReviewStatus union, allowing invalid review states to pass dry run verification checks without schema error
- **Root Cause Location:** `src/content_creation/models/dryrun.py:7-17`
- **Affected Tests / Callsites:**
  - `tests/test_dryrun.py:test_asset_check_review_status_schema_constraint`
  - `tests/test_phase1b_qa.py:test_asset_check_review_status_valid_variants`
  - `tests/test_phase1b_qa.py:test_asset_check_review_status_invalid_variants_reject`
  - `tests/test_phase1b_qa.py:test_dryrun_report_storage_roundtrip`
- **Reproduction Command:** `uv run python -m pytest tests/test_dryrun.py:test_asset_check_review_status_schema_constraint --no-cov`
- **Recommended Runtime Policy:** `GUIDED_SCHEMA_REPAIR`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Add test_asset_check_review_status_schema_constraint asserting AssetCheck rejects arbitrary string values outside ReviewStatus enum or allowed literal statuses.

---

### `ERR-018`: 0-Byte Staged JSON Truncation Triggers JSONDecodeError in Ingestion Staged Store
- **Stage / Scope:** Stage 1: Ingestion
- **Error Class:** `DATA_ENCODING_IO`
- **Severity:** Medium
- **Status:** `OPEN` (None)
- **Source Evidence:** `docs/audit/verification/fix-phase1b-data-and-schemas-a0a799b.md:114-117`, `Live LocalStorage.list_staged() scan`, `docs/audit/qa/fix-phase1b-data-and-schemas.md:25-26`, `Note: UI-005 tracks pending operator removal of 26 pre-existing 0-byte staged JSON files in data/staged/`, `docs/audit/qa/refactor-phase2b-ui-and-fragments.md:16, 30-31, 35, 122-123`
- **Exception / Symptom:** Failed to load staged item data/staged/05738f6c55b7147880500b666d1a96e73b80de79c9a4453c521b0ffc55549d70.json: Expecting value: line 1 column 1 (char 0). Creation origin of 0-byte truncation in data/staged/ remains unconfirmed in storage backend; unhandled 0-byte read occurs in LocalStorage._read_json.
- **Root Cause Location:** `src/content_creation/storage/local.py:77-90`, `data/staged/05738f6c55b7147880500b666d1a96e73b80de79c9a4453c521b0ffc55549d70.json`
- **Affected Tests / Callsites:**
  - `tests/test_phase1b_qa.py:test_list_staged_handles_zero_byte_file_gracefully`
  - `tests/test_phase1b_qa.py:test_get_staged_handles_zero_byte_file`
  - `tests/test_phase1b_qa.py:test_list_and_get_scored_handles_zero_byte_file`
  - `tests/test_phase1b_qa.py:test_list_and_get_analytics_handles_zero_byte_file`
  - `tests/test_phase1b_qa.py:test_list_staged_handles_corrupt_non_dict_json`
  - `tests/test_phase1b_qa.py:test_save_staged_deduplication_atomic_mode_x`
  - `tests/test_json_repository.py:test_save_atomic_and_get`
  - `tests/test_json_repository.py:test_save_atomic_failure_cleans_up_tmp_file`
  - `tests/test_json_repository.py:test_save_creates_nested_directory_if_missing`
  - `tests/test_json_repository.py:test_save_unlink_oserror_suppression`
- **Reproduction Command:** `uv run python -c "from content_creation.storage.local import LocalStorage; from pathlib import Path; s = LocalStorage(Path('.')); print(s.get_staged('05738f6c55b7147880500b666d1a96e73b80de79c9a4453c521b0ffc55549d70'))"`
- **Recommended Runtime Policy:** `DEFENSIVE_IO_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Add test_read_json_handles_zero_byte_staged_file asserting LocalStorage._read_json or get_staged/list_staged detects 0-byte file and handles gracefully without raising unhandled JSONDecodeError.

---

### `ERR-019`: Windows File Lock Contention on .coverage Database During Pytest Invocations
- **Stage / Scope:** Infra / Tooling
- **Error Class:** `ENVIRONMENT_PLATFORM`
- **Severity:** Low
- **Status:** `OPEN` (None)
- **Source Evidence:** `docs/audit/handoffs/fix-phase1b-data-and-schemas.md:39-43`, `docs/audit/verification/fix-phase1b-data-and-schemas-a0a799b.md:128`, `docs/audit/handoffs/refactor-phase2c-sqlite-consolidation.md:83-88 (Error #2)`, `docs/audit/handoffs/feat-phase3a-lazy-track-engine.md:58-62 (Error #1)`, `docs/audit/verification/feat-phase3a-lazy-track-engine-82afe47.md:136-139 (Advisory #1)`
- **Exception / Symptom:** PermissionError: [WinError 5] Access is denied: '[USER_HOME]/.../.coverage' when pytest-cov attempts to delete/recreate .coverage while a concurrent process or prior handle is locked on Windows hosts
- **Root Cause Location:** `pyproject.toml:68`
- **Affected Tests / Callsites:**
  - *None / Statically detected*
- **Reproduction Command:** `uv run python -m pytest --tb=no -q`
- **Recommended Runtime Policy:** `CROSS_PLATFORM_GUARD`
- **QA Coverage Status:** `UNCOVERED`
- **QA Test Directive:** Configure pytest invocations to pass -o addopts='' -p no:cacheprovider or specify distinct COVERAGE_FILE environment variable under Windows to prevent lock contention on workspace root.

---

### `ERR-020`: Operations Dashboard Direct SQLite Connection and Inline DDL Schema Violations (UI-002, PERF-001)
- **Stage / Scope:** UI Presentation Tier
- **Error Class:** `STATE_WORKFLOW_CONCURRENCY`
- **Severity:** High
- **Status:** `RESOLVED` (`resolved_in_commit: 5ee9e78`)
- **Source Evidence:** `docs/audit/02-dependencies-and-boundaries.md:38`, `docs/refactor/adrs/001-native-fragments-and-ui-facades.md:14-18 (UI-002)`, `docs/refactor/adrs/003-single-wal-sqlite-database.md (ADR-003)`, `docs/refactor/tasks/phase2b-ui-and-fragments.md:31-35, 51`, `docs/audit/handoffs/refactor-phase2b-ui-and-fragments.md:20, 38-42`, `docs/audit/verification/refactor-phase2b-ui-and-fragments-a13ff82.md:83-85, 100`, `docs/audit/qa/refactor-phase2b-ui-and-fragments.md:39, 45-48, 62-63, 124-127`, `docs/audit/handoffs/refactor-phase2c-sqlite-consolidation.md:38-43`, `docs/audit/verification/refactor-phase2c-sqlite-consolidation-21d9b27.md:98, 159`, `docs/audit/qa/refactor-phase2c-sqlite-consolidation.md:23-24, 60, 86-88`
- **Exception / Symptom:** Operations dashboard directly executed sqlite3.connect() on 6 backend databases (jobs.db, locks.db, events.db, notifications.db, metrics.db, audit.db), executed inline DDL migrations (create_*_schema), and instantiated 11 internal infrastructure classes on every page render, producing 18 AST layer boundary violations and high risk of Windows SQLite file lock contention. In Phase 2C (commit 5ee9e78), ServiceClient hot paths (get_operations_snapshot and get_notification_connection) were completely purged of inline DDL, routing to unified content_factory.db with WAL mode pragmas.
- **Root Cause Location:** `src/content_creation/ui/pages/6_operations_dashboard.py:24-286`, `src/content_creation/ui/services/client.py:82, 519-574`
- **Affected Tests / Callsites:**
  - `tests/test_content_factory_db.py:TestZeroDDLInHotPaths`
  - `tests/test_operations_dashboard.py`
  - `tests/test_ui_client.py:test_get_operations_snapshot`
  - `tests/test_ui_pages.py:test_all_pages_render_without_exceptions`
  - `tests/test_ui_pages.py:test_operations_dashboard_ast_zero_sqlite_layer_violations`
  - `tests/test_ui_pages.py:test_operations_dashboard_snapshot_and_badge_helpers`
  - `tests/test_ui_client.py:test_get_operations_snapshot_worker_idle_healthy_when_no_jobs`
  - `tests/test_ui_client.py:test_get_operations_snapshot_with_populated_subsystems`
  - `tests/test_ui_client.py:test_get_operations_snapshot_corrupted_db_fallback`
  - `tests/test_ui_client.py:test_get_operations_snapshot_critical_failure_fallback`
  - `tests/test_content_factory_db.py`
- **Reproduction Command:** `uv run python -m pytest tests/test_operations_dashboard.py tests/test_ui_client.py tests/test_content_factory_db.py -o addopts="" -p no:cov`
- **Recommended Runtime Policy:** `DETERMINISTIC_STATE_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Assert AST scan confirms 0 direct sqlite3, repository, or DDL imports in 6_operations_dashboard.py and tests/test_content_factory_db.py validates unified schema initialization and concurrency without inline DDL.

---

### `ERR-021`: Timeline Component Direct Backend SQLite Persistence Coupling (UI-003)
- **Stage / Scope:** UI Presentation Tier
- **Error Class:** `STATE_WORKFLOW_CONCURRENCY`
- **Severity:** Medium
- **Status:** `RESOLVED` (`resolved_in_commit: c8acfb1`)
- **Source Evidence:** `docs/refactor/adrs/001-native-fragments-and-ui-facades.md:14-18 (UI-003)`, `docs/refactor/tasks/phase2b-ui-and-fragments.md:33, 52`, `docs/audit/handoffs/refactor-phase2b-ui-and-fragments.md:21`, `docs/audit/verification/refactor-phase2b-ui-and-fragments-a13ff82.md:83-85, 100`, `docs/audit/qa/refactor-phase2b-ui-and-fragments.md:40-42, 49-50, 128-131`
- **Exception / Symptom:** Timeline presentation component directly instantiated EventTimelineService and imported backend EventRecord, bypassing ServiceClient and coupling UI rendering to SQLite event store internals
- **Root Cause Location:** `src/content_creation/ui/components/timeline.py:13-68`
- **Affected Tests / Callsites:**
  - `tests/test_ui_client.py:test_get_event_timeline`
  - `tests/test_ui_pages.py:test_all_pages_render_without_exceptions`
  - `tests/test_ui_client.py:test_get_event_timeline_empty`
  - `tests/test_ui_client.py:test_get_event_timeline_with_events`
  - `tests/test_ui_client.py:test_get_event_timeline_filtering_and_limits`
  - `tests/test_ui_client.py:test_get_event_timeline_corrupt_db_returns_empty_list`
  - `tests/test_ui_components/test_timeline.py:test_timeline_component_rendering`
- **Reproduction Command:** `uv run python -m pytest tests/test_ui_client.py -k test_get_event_timeline -o addopts="" -p no:cov`
- **Recommended Runtime Policy:** `DETERMINISTIC_STATE_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Assert timeline component accepts presentation-ready event DTOs without importing backend EventRecord or SQLite event repositories.

---

### `ERR-022`: Streamlit Runtime Deprecated Parameters and Legacy Component Warnings (UI-006)
- **Stage / Scope:** UI Presentation Tier
- **Error Class:** `CODE_STATIC_TYPING`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: f97d275`, `mitigated_in_commit: 4dc3426`)
- **Source Evidence:** `docs/refactor/tasks/phase2b-ui-and-fragments.md:45-47, 54 (UI-006)`, `docs/audit/handoffs/refactor-phase2b-ui-and-fragments.md:23, 25-26, 89`, `docs/audit/verification/refactor-phase2b-ui-and-fragments-a13ff82.md:103, 151`, `docs/audit/qa/refactor-phase2b-ui-and-fragments.md:54, 132-135`, `docs/audit/verification/refactor-phase2c-sqlite-consolidation-21d9b27.md:145-149`, `docs/audit/handoffs/feat-phase2d-creator-usability.md:68`, `docs/audit/verification/feat-phase2d-creator-usability-44141bb.md:139-140`, `docs/audit/qa/feat-phase2d-creator-usability.md:43, 96`
- **Exception / Symptom:** Streamlit runtime emits deprecation warnings for use_container_width=True (deprecated in Streamlit 1.58 in favor of width='stretch') and st.components.v1.html (scheduled for removal). Mitigated on app.py and pages 4, 5, 6 in commit 4dc3426; fully resolved across pages 1, 2, 3 in commits 3be85b4 and f97d275 with width='stretch' replacing all use_container_width occurrences, eliminating all deprecation warnings.
- **Root Cause Location:** `src/content_creation/ui/pages/4_storyboard.py:145`, `src/content_creation/ui/pages/5_asset_workshop.py:79, 126, 140, 162, 178, 226, 276`, `src/content_creation/ui/app.py:84`, `src/content_creation/ui/pages/1_topic_collection.py`, `src/content_creation/ui/pages/2_topic_pipeline.py`, `src/content_creation/ui/pages/3_brief_viewer.py`
- **Affected Tests / Callsites:**
  - `tests/test_ui_pages.py:test_all_pages_render_without_exceptions`
  - `tests/test_ui_pages.py:test_all_pages_ast_zero_deprecated_parameters_and_html_components`
- **Reproduction Command:** `uv run python -m pytest tests/test_ui_pages.py -o addopts="" -p no:cov`
- **Recommended Runtime Policy:** `CODE_REFACTOR_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Headless AppTest verifies refactored pages 4, 5, 6 and app.py render without deprecation warnings; complete parameter migration on pages 1-3 during Phase 2D/3.
- **Verified in Tests:**
  - `tests/test_ui_pages.py:test_all_pages_ast_zero_deprecated_parameters_and_html_components`

---

### `ERR-023`: Windows Pytest Cache Lock Contention on .pytest_cache During Rapid Invocations
- **Stage / Scope:** Infra / Tooling
- **Error Class:** `ENVIRONMENT_PLATFORM`
- **Severity:** Low
- **Status:** `OPEN` (None)
- **Source Evidence:** `Live pytest baseline sweep output on refactor/phase2b-ui-and-fragments`, `docs/audit/handoffs/refactor-phase2b-ui-and-fragments.md:49-52 (Error #3)`, `docs/audit/verification/refactor-phase2b-ui-and-fragments-a13ff82.md:164`
- **Exception / Symptom:** PytestCacheWarning: cache could not write path ... [Errno 13] Permission denied: '[USER_HOME]/.../.pytest_cache/v/cache/nodeids' and 'lastfailed' when pytest processes run consecutively or terminate rapidly under Windows NTFS file locking
- **Root Cause Location:** `.venv/Lib/site-packages/_pytest/cacheprovider.py:475`, `.venv/Lib/site-packages/_pytest/cacheprovider.py:429`
- **Affected Tests / Callsites:**
  - *None / Statically detected*
- **Reproduction Command:** `uv run python -m pytest -o addopts="" -p no:cov -q`
- **Recommended Runtime Policy:** `CROSS_PLATFORM_GUARD`
- **QA Coverage Status:** `UNCOVERED`
- **QA Test Directive:** Document standard Windows pytest invocation flags in developer docs and configure test scripts to use isolated cache roots or -p no:cacheprovider when rapid execution is required.

---

### `ERR-024`: Unreferenced Dead Code Paths and Deprecated Properties in Workflow Executor, Context, and CLI (DEAD-001, DEAD-002, DEAD-005)
- **Stage / Scope:** Stage 7: Review
- **Error Class:** `CODE_STATIC_TYPING`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: ce3f0a0`)
- **Source Evidence:** `docs/audit/03-drift-and-defects-register.md:22, 23, 26 (DEAD-001, DEAD-002, DEAD-005)`, `docs/audit/handoffs/refactor-phase2c-sqlite-consolidation.md:44-47, 131`, `docs/audit/verification/refactor-phase2c-sqlite-consolidation-21d9b27.md:141-144, 161-164`, `docs/audit/qa/refactor-phase2c-sqlite-consolidation.md:95-97`
- **Exception / Symptom:** Unreferenced factory method fail_blocked (0 AST callers in src/ and tests/), unimplemented mock publish branch returning dummy dictionary, unreferenced ApplicationContext.content_intelligence_dir property, and unused LocalStorage import accumulating dead code debt across the workflow engine and CLI entrypoint. Resolved in commits 5ee9e78 and ce3f0a0 with backward-compatible __getattr__ preserved on context.
- **Root Cause Location:** `src/content_creation/workflow/workflow_action_executor.py:69-81`, `src/content_creation/workflow/workflow_action_executor.py:749-750`, `src/content_creation/application/context.py:53-55`, `src/content_creation/cli/common.py:9`
- **Affected Tests / Callsites:**
  - `tests/test_storage_integration.py:32`
- **Reproduction Command:** `uv run python -c "from content_creation.workflow.workflow_action_executor import WorkflowActionExecutor; assert not hasattr(WorkflowActionExecutor, 'fail_blocked')"`
- **Recommended Runtime Policy:** `CODE_REFACTOR_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Verify AST check confirms 0 unreferenced methods in workflow_action_executor.py, 0 unused imports in cli/common.py, and tests/test_storage_integration.py continues to resolve content_intelligence_dir through backward-compatible fallback.

---

### `ERR-025`: Windows Mypy Metastore SQLite Lock Contention on .mypy_cache During Type Checking
- **Stage / Scope:** Infra / Tooling
- **Error Class:** `ENVIRONMENT_PLATFORM`
- **Severity:** Low
- **Status:** `MITIGATED` (None, `mitigated_in_commit: ce3f0a0`)
- **Source Evidence:** `docs/audit/handoffs/refactor-phase2c-sqlite-consolidation.md:89-94 (Error #3)`, `docs/audit/verification/refactor-phase2c-sqlite-consolidation-21d9b27.md:67`, `docs/audit/handoffs/feat-phase3a-lazy-track-engine.md:64-68 (Error #2)`, `docs/audit/verification/feat-phase3a-lazy-track-engine-82afe47.md:140-143 (Advisory #2)`
- **Exception / Symptom:** sqlite3.OperationalError: unable to open database file inside mypy.metastore when executing uv run mypy --strict on Windows due to restricted file permissions on root .mypy_cache directory. Mitigated by redirecting cache to isolated temporary directory via --cache-dir '$env:TEMP\mypy_cache'.
- **Root Cause Location:** `.mypy_cache/3.12/`
- **Affected Tests / Callsites:**
  - *None / Statically detected*
- **Reproduction Command:** `uv run mypy src/content_creation/platform/storage/database.py --strict`
- **Recommended Runtime Policy:** `CROSS_PLATFORM_GUARD`
- **QA Coverage Status:** `PARTIAL`
- **QA Test Directive:** Configure developer scripts and CI workflows to pass --cache-dir into user temporary directories when running mypy under Windows AppContainer environments.

---

### `ERR-026`: Batch LLM Generation Loop Non-Retryable Auth Error Iteration Delay (REL-001)
- **Stage / Scope:** Stage 3: Briefs
- **Error Class:** `BUDGET_QUOTA_CONFIG`
- **Severity:** High
- **Status:** `RESOLVED` (`resolved_in_commit: 2284078`)
- **Source Evidence:** `docs/audit/handoffs/feat-phase2d-creator-usability.md:57 (REL-001)`, `docs/refactor/tasks/phase2d-creator-usability-and-ui-polish.md:59-60, 77`, `docs/audit/verification/feat-phase2d-creator-usability-44141bb.md:118-119, 169`, `docs/audit/qa/feat-phase2d-creator-usability.md:16-22, 97`
- **Exception / Symptom:** Google GenAI HTTP 400 error containing API_KEY_INVALID payload was misclassified as INVALID_REQUEST instead of ErrorCategory.AUTH. In BriefGenerationService.run(), unhandled non-retryable auth exceptions caused the service to log an error and sleep for rate_limit_delay (5.0s) per topic, retrying across all remaining items in the batch rather than failing fast. Resolved in commit 2284078 by classifying 400 API_KEY_INVALID as ErrorCategory.AUTH and aborting the batch loop immediately on auth error.
- **Root Cause Location:** `src/content_creation/inference/providers/gemini.py:34-41`, `src/content_creation/application/brief_generation_service.py:104-118`
- **Affected Tests / Callsites:**
  - `tests/test_inference_gemini_auth.py:test_classify_client_error_api_key_invalid`
  - `tests/test_inference_gemini_auth.py:test_brief_generation_aborts_immediately_on_auth_error`
  - `tests/test_inference_gemini_auth.py:test_brief_generation_continues_on_transient_error`
  - `tests/test_inference_gemini_auth.py:test_brief_generation_circuit_breaker_auth_variants`
  - `tests/test_inference_gemini_auth.py:test_brief_generation_auth_abort_zero_sleep_delay`
- **Reproduction Command:** `uv run python -m pytest tests/test_inference_gemini_auth.py -o addopts="" -v`
- **Recommended Runtime Policy:** `FAIL_FAST_NO_RETRY`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Verify GeminiProvider._classify_client_error maps 400 API_KEY_INVALID to ErrorCategory.AUTH with retryable=False, and assert BriefGenerationService.run aborts batch execution on the first topic failure without iterating remaining items.
- **Verified in Tests:**
  - `tests/test_inference_gemini_auth.py:test_classify_client_error_payload_variants`
  - `tests/test_inference_gemini_auth.py:test_brief_generation_circuit_breaker_auth_variants`
  - `tests/test_inference_gemini_auth.py:test_brief_generation_auth_abort_zero_sleep_delay`

---

### `ERR-027`: Unconditional SQLite DDL Schema Execution on Application Hot Paths (REL-002, PERF-001)
- **Stage / Scope:** UI Presentation Tier
- **Error Class:** `STATE_WORKFLOW_CONCURRENCY`
- **Severity:** High
- **Status:** `RESOLVED` (`resolved_in_commit: 121e944`, `mitigated_in_commit: 2284078`)
- **Source Evidence:** `docs/audit/handoffs/feat-phase2d-creator-usability.md:58 (REL-002, PERF-001)`, `docs/refactor/tasks/phase2d-creator-usability-and-ui-polish.md:58, 78`, `docs/audit/verification/feat-phase2d-creator-usability-44141bb.md:114-116, 163-164`, `docs/audit/qa/feat-phase2d-creator-usability.md:32-34, 98`
- **Exception / Symptom:** Database startup self-heal in ensure_database_initialized() unconditionally executed 35 DDL statements (CREATE TABLE IF NOT EXISTS, CREATE INDEX IF NOT EXISTS) during UI operations and hot queries such as get_operations_snapshot(), violating ADR-003 and zero-DDL invariants. Remediated in commit 121e944 by performing a fast read-only table probe against sqlite_master that verifies all 6 required subsystem tables exist before falling back to full DDL initialization.
- **Root Cause Location:** `src/content_creation/ui/services/client.py:57-81`, `src/content_creation/ui/app.py:27`
- **Affected Tests / Callsites:**
  - `tests/test_content_factory_db.py:test_get_operations_snapshot_zero_ddl`
  - `tests/test_ui_client.py:test_ensure_database_initialized`
  - `tests/test_ui_client.py:test_ensure_database_initialized_zero_ddl_when_populated`
  - `tests/test_ui_client.py:test_ensure_database_initialized_partial_db_heals_all_tables`
- **Reproduction Command:** `uv run python -m pytest tests/test_content_factory_db.py -k test_get_operations_snapshot_zero_ddl -o addopts="" -v`
- **Recommended Runtime Policy:** `DETERMINISTIC_STATE_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Execute get_operations_snapshot() against an initialized content_factory.db and assert 0 DDL statements are executed against SQLite connection handle.
- **Verified in Tests:**
  - `tests/test_ui_client.py:test_ensure_database_initialized_zero_ddl_when_populated`
  - `tests/test_ui_client.py:test_ensure_database_initialized_partial_db_heals_all_tables`

---

### `ERR-028`: Streamlit Markdown KaTeX Math Parse Failure on Arrow Escape Sequences (UI-003)
- **Stage / Scope:** UI Presentation Tier
- **Error Class:** `QUALITY_GROUNDING`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: f97d275`)
- **Source Evidence:** `docs/refactor/tasks/phase2d-creator-usability-and-ui-polish.md:63, 71 (UI-003)`, `docs/audit/handoffs/feat-phase2d-creator-usability.md:51`, `docs/audit/verification/feat-phase2d-creator-usability-44141bb.md:139-140`, `docs/audit/qa/feat-phase2d-creator-usability.md:99`
- **Exception / Symptom:** Pipeline flow caption string in app.py used LaTeX math delimiter $\rightarrow$, causing Streamlit KaTeX parser failure that rendered malformed text 'ightarrow' in the application header. Resolved in commit f97d275 by replacing LaTeX notation with clean Unicode arrow character '→'.
- **Root Cause Location:** `src/content_creation/ui/app.py:68`
- **Affected Tests / Callsites:**
  - `tests/test_ui_pages.py:test_app_page_latex_escape_and_navigation`
- **Reproduction Command:** `uv run python -m pytest tests/test_ui_pages.py -k test_app_page_latex_escape_and_navigation -o addopts="" -v`
- **Recommended Runtime Policy:** `ENRICHMENT_OR_CRITIC_LOOP`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** AppTest renders app.py headlessly and asserts rendered markdown caption contains '→' and does not contain 'ightarrow' or raw LaTeX math delimiters.
- **Verified in Tests:**
  - `tests/test_ui_pages.py:test_app_page_latex_escape_and_navigation`

---

### `ERR-029`: Non-Functional Scoring Weight Controls Obscuring Primary Pipeline Actions (UI-004)
- **Stage / Scope:** UI Presentation Tier
- **Error Class:** `CODE_STATIC_TYPING`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: f97d275`)
- **Source Evidence:** `docs/refactor/tasks/phase2d-creator-usability-and-ui-polish.md:64, 72 (UI-004)`, `docs/audit/handoffs/feat-phase2d-creator-usability.md:52`, `docs/audit/verification/feat-phase2d-creator-usability-44141bb.md:139-140`, `docs/audit/qa/feat-phase2d-creator-usability.md:38, 100`
- **Exception / Symptom:** Page 2 displayed 5 interactive st.slider widgets for scoring weights (Technical Depth, Practical Utility, Market Viability, Pedagogical Value, Novelty & Virality) that had zero binding or effect on backend scoring configuration (config/scoring.yaml), pushing Score Topics and the scored topic table below the fold. Resolved in commit f97d275 by replacing sliders with a compact read-only expander displaying current configuration weights.
- **Root Cause Location:** `src/content_creation/ui/pages/2_topic_pipeline.py:25-46`
- **Affected Tests / Callsites:**
  - `tests/test_ui_pages.py:test_topic_pipeline_read_only_expander_and_priority_tier_badges`
  - `tests/test_ui_pages.py:test_topic_pipeline_interactive_filters_and_tier_badges`
- **Reproduction Command:** `uv run python -m pytest tests/test_ui_pages.py -k test_topic_pipeline_read_only_expander_and_priority_tier_badges -o addopts="" -v`
- **Recommended Runtime Policy:** `CODE_REFACTOR_FIX`
- **QA Coverage Status:** `COVERED`

- **QA Test Directive:** AppTest renders 2_topic_pipeline.py headlessly and asserts that no st.slider widgets exist and the read-only expander renders scoring weights from config/scoring.yaml.
- **Verified in Tests:**
  - `tests/test_ui_pages.py:test_topic_pipeline_interactive_filters_and_tier_badges`

---

### `ERR-030`: Redundant Stacked Brief Summary Display in Editorial Review Console (UI-005)
- **Stage / Scope:** UI Presentation Tier
- **Error Class:** `QUALITY_GROUNDING`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: f97d275`)
- **Source Evidence:** `docs/refactor/tasks/phase2d-creator-usability-and-ui-polish.md:65, 73 (UI-005)`, `docs/audit/handoffs/feat-phase2d-creator-usability.md:53`, `docs/audit/verification/feat-phase2d-creator-usability-44141bb.md:139-140`, `docs/audit/qa/feat-phase2d-creator-usability.md:39, 101`
- **Exception / Symptom:** Page 3 rendered a duplicate stacked Brief Summary section above the review decision container that duplicated plain English summaries and key concepts already displayed in the main brief card. Resolved in commit f97d275 by pruning the duplicate stacked card and formatting raw needs_review statuses as muted Pending review ⏳ badges.
- **Root Cause Location:** `src/content_creation/ui/pages/3_brief_viewer.py:107-144`
- **Affected Tests / Callsites:**
  - `tests/test_ui_pages.py:test_brief_viewer_status_badge_and_no_duplicate_summary`
  - `tests/test_ui_pages.py:test_brief_viewer_interactive_status_badges`
- **Reproduction Command:** `uv run python -m pytest tests/test_ui_pages.py -k test_brief_viewer_status_badge_and_no_duplicate_summary -o addopts="" -v`
- **Recommended Runtime Policy:** `ENRICHMENT_OR_CRITIC_LOOP`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** AppTest renders 3_brief_viewer.py headlessly with staged briefs and verifies that exactly one Brief Summary container renders and needs_review displays as Pending review ⏳.
- **Verified in Tests:**
  - `tests/test_ui_pages.py:test_brief_viewer_interactive_status_badges`

---

### `ERR-031`: Raw Python List Representation Leaked for Manifest Blocking Reasons (UI-006)
- **Stage / Scope:** UI Presentation Tier
- **Error Class:** `SCHEMA_VALIDATION`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: e222f19`)
- **Source Evidence:** `docs/refactor/tasks/phase2d-creator-usability-and-ui-polish.md:54, 74 (UI-006)`, `docs/audit/handoffs/feat-phase2d-creator-usability.md:54`, `docs/audit/verification/feat-phase2d-creator-usability-44141bb.md:139-140`, `docs/audit/qa/feat-phase2d-creator-usability.md:41, 102`
- **Exception / Symptom:** In 5_asset_workshop.py, manifest.blocking_reasons was rendered as a raw Python list representation (e.g., ['script: missing']) in warning callouts, leaking unformatted internal collection strings to creators. Resolved in commit e222f19 by formatting each blocking reason into an individual UI badge 🚫 <reason>.
- **Root Cause Location:** `src/content_creation/ui/pages/5_asset_workshop.py:125-185`
- **Affected Tests / Callsites:**
  - `tests/test_ui_pages.py:test_asset_workshop_blocking_reasons_and_cue_blocks`
  - `tests/test_asset_workshop_interactive_blocking_badges_and_cue_blocks`
- **Reproduction Command:** `uv run python -m pytest tests/test_ui_pages.py -k test_asset_workshop_blocking_reasons_and_cue_blocks -o addopts="" -v`
- **Recommended Runtime Policy:** `GUIDED_SCHEMA_REPAIR`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** AppTest renders 5_asset_workshop.py headlessly with a blocked manifest and asserts that raw Python list bracket repr does not appear in markdown text and blocking reasons render as individual badges.
- **Verified in Tests:**
  - `tests/test_asset_workshop_interactive_blocking_badges_and_cue_blocks`

---

### `ERR-032`: Retired SSE Streaming Subsystem Retained in Operations Health Check (UI-007)
- **Stage / Scope:** UI Presentation Tier
- **Error Class:** `CODE_STATIC_TYPING`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: f97d275`)
- **Source Evidence:** `docs/refactor/tasks/phase2d-creator-usability-and-ui-polish.md:67, 75 (UI-007)`, `docs/audit/handoffs/feat-phase2d-creator-usability.md:55`, `docs/audit/verification/feat-phase2d-creator-usability-44141bb.md:139-140`, `docs/audit/qa/feat-phase2d-creator-usability.md:42, 103`
- **Exception / Symptom:** In client.py:get_operations_snapshot(), ComponentType.SSE remained in the active component checklist despite the SSE subsystem being retired in Phase 2C, causing Page 6 to display a confusing ⚪ SSE Streaming: UNKNOWN health status card. Resolved in commit f97d275 by removing ComponentType.SSE from get_operations_snapshot() components and filtering out retired SSE entries from the dashboard.
- **Root Cause Location:** `src/content_creation/ui/services/client.py:616-640`, `src/content_creation/ui/pages/6_operations_dashboard.py:54-75`
- **Affected Tests / Callsites:**
  - `tests/test_ui_client.py:test_get_operations_snapshot_excludes_retired_sse_and_downgrades_worker_alert`
  - `tests/test_ui_pages.py:test_operations_dashboard_snapshot_and_badge_helpers`
  - `tests/test_ui_pages.py:test_operations_dashboard_retired_sse_and_worker_offline_downgrade`
- **Reproduction Command:** `uv run python -m pytest tests/test_ui_client.py -k test_get_operations_snapshot_excludes_retired_sse_and_downgrades_worker_alert -o addopts="" -v`
- **Recommended Runtime Policy:** `CODE_REFACTOR_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Verify ServiceClient.get_operations_snapshot().components contains only active components (DATABASE, WORKER_DAEMON, LOCK_MANAGER, EVENT_STORE, NOTIFICATION_CENTER) and does not include ComponentType.SSE.
- **Verified in Tests:**
  - `tests/test_ui_pages.py:test_operations_dashboard_retired_sse_and_worker_offline_downgrade`

---

### `ERR-033`: False-Positive Worker Daemon Offline Warning in Manual Operating Mode (UI-008)
- **Stage / Scope:** UI Presentation Tier
- **Error Class:** `STATE_WORKFLOW_CONCURRENCY`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: f97d275`)
- **Source Evidence:** `docs/refactor/tasks/phase2d-creator-usability-and-ui-polish.md:67, 76 (UI-008)`, `docs/audit/handoffs/feat-phase2d-creator-usability.md:56`, `docs/audit/verification/feat-phase2d-creator-usability-44141bb.md:139-140`, `docs/audit/qa/feat-phase2d-creator-usability.md:42, 104`
- **Exception / Symptom:** When running the platform in standard manual/synchronous mode, the operations health checker evaluated an inactive background worker daemon as an active system issue, firing a yellow warning alert expander (Worker Daemon: Not running (manual mode)). Resolved in commit f97d275 by checking if queued background jobs exist; if the queue is empty, the notification is downgraded to AlertSeverity.INFO and omitted from the active warnings expander.
- **Root Cause Location:** `src/content_creation/ui/services/client.py:642-665`, `src/content_creation/ui/pages/6_operations_dashboard.py:227-244`
- **Affected Tests / Callsites:**
  - `tests/test_ui_client.py:test_get_operations_snapshot_worker_idle_healthy_when_no_jobs`
  - `tests/test_ui_client.py:test_get_operations_snapshot_excludes_retired_sse_and_downgrades_worker_alert`
  - `tests/test_ui_pages.py:test_operations_dashboard_retired_sse_and_worker_offline_downgrade`
- **Reproduction Command:** `uv run python -m pytest tests/test_ui_client.py -k test_get_operations_snapshot_worker_idle_healthy_when_no_jobs -o addopts="" -v`
- **Recommended Runtime Policy:** `DETERMINISTIC_STATE_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Assert ServiceClient.get_operations_snapshot() returns AlertSeverity.INFO with message 'Worker Daemon: Not running (manual mode)' when no queued jobs exist, and AlertSeverity.WARNING when pending jobs exist.
- **Verified in Tests:**
  - `tests/test_ui_pages.py:test_operations_dashboard_retired_sse_and_worker_offline_downgrade`

---

### `ERR-034`: Concrete Input Adapter Eager Imports in Package Init Defeating Lazy Registry Isolation
- **Stage / Scope:** Stage 1: Ingestion
- **Error Class:** `CODE_STATIC_TYPING`
- **Severity:** High
- **Status:** `RESOLVED` (`resolved_in_commit: 82afe47`)
- **Source Evidence:** `docs/audit/verification/feat-phase3a-lazy-track-engine-12b0b3b.md:127-142 (Blocker #1)`, `docs/audit/handoffs/feat-phase3a-lazy-track-engine.md:88-97 (Error #6)`, `docs/audit/verification/feat-phase3a-lazy-track-engine-82afe47.md:97-105`, `docs/audit/qa/feat-phase3a-lazy-track-engine.md:30, 96-99`
- **Exception / Symptom:** AssertionError: EAGER LEAK: inputs.manual. Importing content_creation.inputs or calling list_input_adapters() executed inputs/__init__.py which eagerly imported ManualInputAdapter and RssInputAdapter, polluting sys.modules and defeating the Phase 3A lazy registry architecture. In tests/test_inputs.py, artificial sys.modules.pop calls masked the leak in unit tests.
- **Root Cause Location:** `src/content_creation/inputs/__init__.py:4, 13`, `tests/test_inputs.py:13-14`
- **Affected Tests / Callsites:**
  - `tests/test_inputs.py:test_lazy_input_registry_no_eager_imports`
- **Reproduction Command:** `uv run python -c "import sys; from content_creation.inputs.registry import list_input_adapters; list_input_adapters(); assert 'content_creation.inputs.manual' not in sys.modules, 'EAGER LEAK: inputs.manual'; assert 'content_creation.inputs.rss' not in sys.modules, 'EAGER LEAK: inputs.rss'; print('OK')"`
- **Recommended Runtime Policy:** `CODE_REFACTOR_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Execute independent subprocess test asserting that importing content_creation.inputs and calling list_input_adapters() leaves content_creation.inputs.manual and content_creation.inputs.rss unloaded without manipulating sys.modules.
- **Verified in Tests:**
  - `tests/test_inputs.py:test_lazy_input_registry_no_eager_imports`
  - `tests/test_qa_phase3a_contracts.py:test_lazy_registry_resolution_isolated_subprocess`

---

### `ERR-035`: Mypy Strict Redundant Literal Cast in Topic Unpin State Transition
- **Stage / Scope:** Stage 3: Briefs
- **Error Class:** `CODE_STATIC_TYPING`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: 12b0b3b`)
- **Source Evidence:** `docs/audit/handoffs/feat-phase3a-lazy-track-engine.md:70-74 (Error #3)`, `docs/audit/verification/feat-phase3a-lazy-track-engine-82afe47.md:20, 64`, `docs/audit/qa/feat-phase3a-lazy-track-engine.md:19, 100-102`
- **Exception / Symptom:** src/content_creation/tracks/base.py:75: error: Redundant cast to "Literal['draft', 'pinned', 'in_progress', 'completed', 'rejected']" [redundant-cast] when executing mypy --strict on ProductionTopic.unpin().
- **Root Cause Location:** `src/content_creation/tracks/base.py:75`
- **Affected Tests / Callsites:**
  - *None / Statically detected*
- **Reproduction Command:** `uv run mypy src/content_creation/tracks/base.py --strict --cache-dir="$env:TEMP/mypy_cache"`
- **Recommended Runtime Policy:** `CODE_REFACTOR_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Run mypy --strict across src/content_creation/tracks/base.py asserting 0 redundant-cast or typing errors.
- **Verified in Tests:**
  - `tests/test_qa_phase3a_contracts.py:test_production_topic_pin_unpin_transitions_and_idempotency`

---

### `ERR-036`: Missing Third-Party PyYAML Type Stubs in Education Track Configuration Loader
- **Stage / Scope:** Stage 3: Briefs
- **Error Class:** `CODE_STATIC_TYPING`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: 12b0b3b`)
- **Source Evidence:** `docs/audit/handoffs/feat-phase3a-lazy-track-engine.md:76-81 (Error #4)`, `docs/audit/verification/feat-phase3a-lazy-track-engine-82afe47.md:20, 67`, `docs/audit/qa/feat-phase3a-lazy-track-engine.md:23, 103-105`
- **Exception / Symptom:** src/content_creation/tracks/education/plugin.py:12: error: Library stubs not installed for "yaml" [import-untyped] when importing yaml without type stubs under mypy --strict.
- **Root Cause Location:** `src/content_creation/tracks/education/plugin.py:12`
- **Affected Tests / Callsites:**
  - *None / Statically detected*
- **Reproduction Command:** `uv run mypy src/content_creation/tracks/education/plugin.py --strict --cache-dir="$env:TEMP/mypy_cache"`
- **Recommended Runtime Policy:** `CODE_REFACTOR_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Verify mypy --strict on education/plugin.py passes cleanly with type ignore annotation and structured dict casting on yaml.safe_load.
- **Verified in Tests:**
  - `tests/test_qa_phase3a_contracts.py:test_education_track_valid_config_loading_and_caching`

---

### `ERR-037`: Track Status Literal Underscore vs Spaced Regex Mismatch in Gaming Stub Behavior Test
- **Stage / Scope:** Stage 3: Briefs
- **Error Class:** `SCHEMA_VALIDATION`
- **Severity:** Low
- **Status:** `RESOLVED` (`resolved_in_commit: 12b0b3b`)
- **Source Evidence:** `docs/audit/handoffs/feat-phase3a-lazy-track-engine.md:82-86 (Error #5)`, `tests/test_tracks.py:50-61`, `docs/audit/qa/feat-phase3a-lazy-track-engine.md:24, 106-108`
- **Exception / Symptom:** AssertionError: Regex pattern did not match. Expected: 'coming soon', Actual: 'The Gaming track is currently in 'coming_soon' status and cannot execute creative chains until Stage 3C.' caused by test expecting spaced string rather than TrackStatus literal "coming_soon".
- **Root Cause Location:** `tests/test_tracks.py:59`, `src/content_creation/tracks/gaming/plugin.py:34`
- **Affected Tests / Callsites:**
  - `tests/test_tracks.py:test_gaming_track_stub_behavior`
- **Reproduction Command:** `uv run python -m pytest tests/test_tracks.py -k test_gaming_track_stub_behavior -o "addopts=" -p no:cacheprovider`
- **Recommended Runtime Policy:** `GUIDED_SCHEMA_REPAIR`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Assert test_gaming_track_stub_behavior validates NotImplementedError matches canonical TrackStatus literal 'coming_soon'.
- **Verified in Tests:**
  - `tests/test_tracks.py:test_gaming_track_stub_behavior`
  - `tests/test_qa_phase3a_contracts.py:test_gaming_track_stub_config_and_prompt`

---

### `ERR-038`: Content Intelligence Service Leaked Loop Variable Inverts Priority Slicing and Candidate Filtering
- **Stage / Scope:** Stage 4: Intelligence
- **Error Class:** `CODE_STATIC_TYPING`
- **Severity:** Medium
- **Status:** `OPEN` (None)
- **Source Evidence:** `Live baseline pytest sweep on feat/phase3a-lazy-track-engine`, `src/content_creation/application/content_intelligence_service.py:127-130`, `tests/test_content_intelligence_service.py:330-345`, `docs/audit/qa/feat-phase3a-lazy-track-engine.md:32, 113-118`
- **Exception / Symptom:** In ContentIntelligenceService.run(), 'if not topic_id:' checks the loop variable 'topic_id' remaining from the previous 'for brief in briefs:' candidate collection loop. When candidate briefs have valid topic IDs, 'if not topic_id:' evaluates to False, completely skipping priority score sorting and top_n slicing (leaving candidates unsorted and unpruned). In addition, for None briefs, topic_id is assigned as 'unknown' rather than preserving failure tracking.
- **Root Cause Location:** `src/content_creation/application/content_intelligence_service.py:127-130`
- **Affected Tests / Callsites:**
  - `tests/test_content_intelligence_service.py:test_content_intelligence_service_prioritization_and_limit`
  - `tests/test_content_intelligence_service.py:test_content_intelligence_service_missing_and_invalid_briefs`
  - `tests/test_qa_phase3a_contracts.py:test_upstream_content_intelligence_loop_variable_leak_priority_sorting`
- **Reproduction Command:** `uv run python -m pytest tests/test_qa_phase3a_contracts.py -k test_upstream_content_intelligence_loop_variable_leak_priority_sorting -o "addopts=" -p no:cacheprovider -v`
- **Recommended Runtime Policy:** `CODE_REFACTOR_FIX`
- **QA Coverage Status:** `PARTIAL` (Strict xfail regression test locks defect behavior in Phase 3A)
- **QA Test Directive:** tests/test_qa_phase3a_contracts.py:test_upstream_content_intelligence_loop_variable_leak_priority_sorting reproduces candidate priority sorting skip and top_n slicing bypass with @pytest.mark.xfail(strict=True). Schedule permanent fix in refactor/phase4a-content-intelligence.
- **Verified in Tests:**
  - `tests/test_qa_phase3a_contracts.py:test_upstream_content_intelligence_loop_variable_leak_priority_sorting`

---

## 5. Anticipated Stage Risks

### `RISK-001`: Live LLM Provider Quota Exhaustion & Rate Limits
- **Stage / Scope:** Stage 3: Briefs
- **Error Class:** `TRANSPORT_TRANSIENT`
- **Likelihood:** Medium | **Impact:** High
- **Anchored Code Path:** `src/content_creation/inference/manager.py:70`, `src/content_creation/inference/providers/gemini.py:71`
- **Risk Description:** High-concurrency generation bursts without rate-limiting delays trigger HTTP 429 quota exhaustion on Gemini API endpoints.
- **Recommended Policy:** `RETRY_BACKOFF_FALLBACK`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Mock 429 response from GeminiProvider and assert failover to OpenRouter without pipeline abort.
- **Verified By:**
  - `tests/test_content_factory_db.py`
  - `tests/test_sqlite_wal_concurrency.py`

---

### `RISK-002`: Malformed Markdown Code Fences in LLM Synthesis Outputs
- **Stage / Scope:** Stage 4: Content Intelligence
- **Error Class:** `SCHEMA_VALIDATION`
- **Likelihood:** Medium | **Impact:** Medium
- **Anchored Code Path:** `src/content_creation/generation/brief.py:46`, `src/content_creation/domains/content_intelligence/generator.py:48`, `src/content_creation/domains/storyboard/generator.py:53`, `src/content_creation/tracks/education/plugin.py:176`
- **Risk Description:** LLM outputting JSON wrapped in markdown fences (```json ... ```) or conversational commentary triggers json.JSONDecodeError in generator parsing.
- **Recommended Policy:** `GUIDED_SCHEMA_REPAIR`
- **QA Coverage Status:** `UNCOVERED`
- **QA Test Directive:** Test ContentIntelligenceGenerator and StoryboardGenerator against synthetic responses containing markdown fences, trailing commentary, and unescaped quotes.

---

### `RISK-003`: Unchecked API Token Budget Consumption During High-Volume Batches
- **Stage / Scope:** Stage 6: Asset Generation
- **Error Class:** `BUDGET_QUOTA_CONFIG`
- **Likelihood:** Medium | **Impact:** High
- **Anchored Code Path:** `src/content_creation/inference/manager.py:25`, `src/content_creation/application/asset_generation_service.py:86`
- **Risk Description:** Uncapped multi-format asset generation across large topic batches exhausts account token budgets mid-run, aborting downstream stages.
- **Recommended Policy:** `FAIL_FAST_NO_RETRY`
- **QA Coverage Status:** `UNCOVERED`
- **QA Test Directive:** Implement pre-flight token budget validator in AssetGenerationService that calculates estimated batch cost and aborts before LLM dispatch.

---

### `RISK-004`: In-Memory Event Bus Isolation Across Worker Daemon Subprocesses
- **Stage / Scope:** Stage 12: Event Store
- **Error Class:** `STATE_WORKFLOW_CONCURRENCY`
- **Likelihood:** Medium | **Impact:** Medium
- **Anchored Code Path:** `src/content_creation/events/bus.py:11`, `src/content_creation/jobs/worker_daemon.py:35`
- **Risk Description:** Process-bound singleton _EVENT_BUS in background worker processes drops event delivery to UI subscriber threads and SSE streaming server.
- **Recommended Policy:** `DETERMINISTIC_STATE_FIX`
- **QA Coverage Status:** `UNCOVERED`
- **QA Test Directive:** Add test verifying background job completion events are persisted to SQLiteEventRepository and picked up by main process SSE subscribers.

---

### `RISK-005`: POSIX Signal Handling Incompatibility in Windows Background Worker Daemon
- **Stage / Scope:** Stage 15: Jobs
- **Error Class:** `ENVIRONMENT_PLATFORM`
- **Likelihood:** Medium | **Impact:** Medium
- **Anchored Code Path:** `src/content_creation/jobs/worker_daemon.py:35`
- **Risk Description:** Signal handlers using SIGTERM or SIGQUIT fail on Windows OS process termination, leaving stale resource locks in data/content_factory.db (consolidated database).
- **Recommended Policy:** `CROSS_PLATFORM_GUARD`
- **QA Coverage Status:** `UNCOVERED`
- **QA Test Directive:** Test WorkerDaemon graceful shutdown under Windows console termination events and verify LockManager releases all held locks on process exit.

---

### `RISK-006`: SQLite WAL File Accumulation and Busy Timeout Under Concurrent Background Workers
- **Stage / Scope:** Stage 15: Jobs
- **Error Class:** `STATE_WORKFLOW_CONCURRENCY`
- **Likelihood:** Medium | **Impact:** Medium
- **Anchored Code Path:** `src/content_creation/platform/storage/database.py:37`, `src/content_creation/platform/storage/database.py:115`
- **Risk Description:** High-volume concurrent background tasks executing write transactions on content_factory.db may trigger sqlite3.OperationalError: database is locked if long-running read transactions block WAL checkpointing beyond the 5000ms busy_timeout threshold on Windows.
- **Recommended Policy:** `DETERMINISTIC_STATE_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Execute stress test with concurrent reader and writer threads simulating active pipeline batches against content_factory.db and assert zero lock contention errors under 5000ms busy timeout.
- **Verified By:**
  - `tests/test_sqlite_wal_concurrency.py`

---

### `RISK-007`: Cross-Process Race Condition on Production Queue JSON Persistence File
- **Stage / Scope:** Stage 1: Ingestion
- **Error Class:** `STATE_WORKFLOW_CONCURRENCY`
- **Likelihood:** Medium | **Impact:** Medium
- **Anchored Code Path:** `src/content_creation/tracks/queue.py:50`, `src/content_creation/tracks/queue.py:86`
- **Risk Description:** ProductionQueueManager synchronizes queue state using an in-process threading.Lock(), which does not guard against concurrent cross-process writes between the Streamlit UI, background worker daemon, or CLI subcommands. While atomic file replacement via os.replace prevents 0-byte file truncation on Windows, concurrent process writes will silently overwrite topic additions or pin state transitions made by competing processes.
- **Recommended Policy:** `DETERMINISTIC_STATE_FIX`
- **QA Coverage Status:** `COVERED`
- **QA Test Directive:** Execute concurrent multi-process topic enqueue stress test and assert zero topic drops or pin state overwrites in production_queue.json.
- **Verified By:**
  - `tests/test_qa_phase3a_contracts.py:test_queue_manager_multithreaded_concurrency`
  - `tests/test_qa_phase3a_contracts.py:test_queue_manager_atomic_save_and_directory_creation`
  - `tests/test_qa_phase3a_contracts.py:test_queue_manager_corrupted_json_graceful_degradation`
