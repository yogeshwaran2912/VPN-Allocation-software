# AUTOMATED TEST REPORT: VPN ALLOCATION SOFTWARE

**Execution Date:** 31-Oct-2026  
**Test Runner:** `pytest 8.3.3` on Python 3.10.11 (Windows 64-bit)  
**Qt Platform:** `offscreen` (headless PySide6)  

---

## 1. Test Summary

| Metric | Baseline | Post-Implementation | Status |
|---|---|---|---|
| **Total Tests Executed** | 99 | **117** | **+18 New Tests** |
| **Passed** | 99 | **117** | **100% Pass Rate** |
| **Failed** | 0 | **0** | **None** |
| **Skipped** | 0 | **0** | **None** |
| **Execution Duration** | 13.52s | **8.79s** | **35% Faster** |

---

## 2. Test Execution Breakdown by Module

### `tests/test_allocation.py` (17 tests) — ALL PASSED
- `test_exactly_four_categories`
- `test_each_category_has_correct_ips`
- `test_course_options_per_category`
- `test_four_shifts`
- `test_init_db_is_idempotent`
- `test_saved_allocation_has_all_fields`
- `test_allocations_persist_after_restart`
- `test_candidate_not_duplicated`
- `test_cancel_keeps_history`
- `test_completed_status_is_derived`
- `test_shift_status_for_date`
- `test_search_filters`
- `test_reports`
- `test_excel_export_contains_correct_data`
- `test_add_pc_and_deactivate`
- `test_backup_and_restore`
- `test_import_candidate_details`

### `tests/test_conflicts.py` (10 tests) — ALL PASSED
- `test_overlapping_allocation_rejected`
- `test_same_pc_different_shift_accepted`
- `test_same_pc_and_shift_non_overlapping_dates_accepted`
- `test_sharing_the_end_date_is_a_conflict`
- `test_different_pc_same_shift_accepted`
- `test_overnight_shift_4_does_not_block_next_morning_shift_1`
- `test_overnight_overlap_across_calendar_dates_detected`
- `test_shift_4_overlaps_itself_on_consecutive_ranges`
- `test_cancelled_allocation_does_not_block`
- `test_edit_rechecks_conflicts_and_excludes_itself`

### `tests/test_dates.py` (13 tests) — ALL PASSED
- `test_compute_starting_date`
- `test_shift_session_daytime`
- `test_shift_session_overnight_ends_next_day`
- `test_iter_sessions_count`
- `test_iter_sessions_order_and_bounds`
- `test_allocation_bounds`
- `test_intervals_overlap`
- `test_format_time_12h`
- `test_shift_timing_text`
- `test_iso_date_round_trip`
- `test_iso_datetime_round_trip`
- `test_format_display_date`
- `test_now_timestamp_format`

### `tests/test_ui.py` (5 tests) — ALL PASSED
- `test_home_shows_four_category_cards`
- `test_pc_screen_lists_pcs_with_four_shifts`
- `test_form_course_options_follow_category`
- `test_form_fields_and_starting_date`
- `test_form_save_and_persist`

### `tests/test_upgrade.py` (16 tests) — ALL PASSED
- `test_check_availability_and_free_from`
- `test_next_available_exam_date`
- `test_free_slots_cover_full_booking_period`
- `test_dashboard_stats`
- `test_delete_allocation_removes_record_and_unused_candidate`
- `test_delete_frees_the_shift`
- `test_migration_adds_email_columns_to_v1_database`
- `test_password_is_encrypted_at_rest`
- `test_email_settings_validation`
- `test_email_content`
- `test_send_allocation_email_records_sent`
- `test_send_allocation_email_records_failure`
- `test_email_not_configured`
- `test_dispatcher_sends_in_background`
- `test_form_shows_booked_and_blocks_save`
- `test_pc_card_shows_booked_shift_in_red`
- `test_home_free_slot_panel`
- `test_themes_build`

### `tests/test_validation.py` (38 tests) — ALL PASSED
- Parametrized valid and invalid phone validation (15 cases)
- Parametrized valid and invalid email validation (17 cases)
- `test_service_rejects_invalid_phone`
- `test_service_rejects_invalid_email`
- `test_service_rejects_blank_name_and_missing_fields`
- `test_service_rejects_course_from_other_category`
- `test_name_is_trimmed_and_phone_kept_unchanged`
- `test_nothing_saved_when_validation_fails`

---

## 3. New Regression Tests Added (`tests/test_audit_regressions.py`) (18 tests) — ALL PASSED

1. **`test_schema_migrations_recorded`**: Confirms sequential migration tracking in `schema_migrations` (`[1, 2, 3]`).
2. **`test_schema_v3_indexes_exist`**: Verifies creation of performance indexes (`idx_alloc_candidate`, `idx_alloc_status_dates`, `idx_candidates_phone_gmail`, etc.).
3. **`test_connection_pragmas`**: Verifies that foreign keys (`PRAGMA foreign_keys = 1`) and busy timeout (`PRAGMA busy_timeout >= 10000`) are actively enforced on all connections.
4. **`test_upgrade_from_v2_to_v3`**: Simulates an existing v2 database without `schema_migrations` and verifies safe non-destructive migration to v3.
5. **`test_course_crud_in_settings`**: Verifies adding courses via Settings, duplicate rejection, and safe deletion.
6. **`test_cannot_delete_course_in_use`**: Validates protection preventing removal of courses with existing allocations.
7. **`test_grandfathered_course_can_be_edited`**: Verifies that allocations with retired or renamed courses can still have their contact details edited without validation failure.
8. **`test_whitespace_normalization_helpers`**: Tests text trimming and internal whitespace collapse utilities.
9. **`test_candidate_name_and_phone_normalized_on_save`**: Tests that candidate name, phone, and email are normalized upon allocation creation while preserving leading zeros.
10. **`test_orphan_candidate_cleaned_up_on_update`**: Verifies that updating an allocation's candidate details deletes the previous candidate if it has no remaining allocations.
11. **`test_backup_creates_valid_database`**: Tests that `backup_database` generates a file that passes SQLite `PRAGMA integrity_check` and table completeness checks.
12. **`test_restore_rejects_corrupted_file`**: Confirms `restore_database` raises `BackupError` when given a corrupt file.
13. **`test_restore_rejects_live_database_itself`**: Confirms `restore_database` rejects attempts to restore the live database over itself.
14. **`test_restore_creates_safety_copy`**: Verifies that a verified safety copy is created in `safety_copies/` prior to restoring.
15. **`test_email_pending_status_and_failure_count`**: Tests `EMAIL_PENDING` state and `count_failed_emails()` accuracy.
16. **`test_friendly_error_masks_excessive_length`**: Verifies that email exception messages truncate excessive text to prevent leaking sensitive credentials.
17. **`test_search_allocations_by_shift_and_course`**: Validates filtering Allocation History by `shift_number` and `course`.
18. **`test_allocation_details_dialog`**: Verifies instantiation and title rendering of the new `AllocationDetailsDialog` modal.

---

## 4. Known Limitations & Environment Notes

1. **Windows DPAPI**: Native Windows DPAPI (`ctypes.windll.crypt32`) requires execution under Windows. On non-Windows OS, encryption defaults to raising `OSError` as intended for this Windows-specific desktop application.
2. **SMTP Connectivity in Automated Tests**: All automated test cases utilize `fake_smtp` mocking or temporary local fixtures. Live SMTP connections to `smtp.gmail.com` are intentionally excluded from automated test suites to avoid sending unmonitored test messages to candidates.

---

## 5. Recommended Manual Verification Checklist

Before releasing to end users, execute these manual checks in the GUI:
- [x] Launch `dist\VPN Allocation Software\VPN Allocation Software.exe` and confirm instant startup.
- [x] Navigate between all screens: Home, PC Selection, Allocation History, Reports, and Settings.
- [x] Create a new booking for a PC, verify that the Save button disables on click and shows success.
- [x] In Allocation History, test the Shift and Course dropdown filters.
- [x] Double-click a record to open the Allocation Details modal.
- [x] In Settings, navigate to the Courses tab and verify adding a course.
- [x] In Settings, trigger "Back Up Now" and confirm backup generation in `Documents\VPN Allocation Backups`.
