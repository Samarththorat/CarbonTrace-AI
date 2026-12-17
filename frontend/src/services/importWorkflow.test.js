import assert from "node:assert/strict";
import test from "node:test";
import {
  getImportOutcome,
  humanizeValidationMessage,
  summarizeValidation,
} from "./importWorkflow.js";

test("validation summary separates invalid rows, duplicates, and importable rows", () => {
  const summary = summarizeValidation({
    row_count: 5,
    valid_count: 2,
    duplicate_count: 1,
    existing_duplicate_count: 0,
    importable_count: 2,
    error_count: 2,
  });

  assert.deepEqual(summary, {
    rowCount: 5,
    validCount: 2,
    invalidCount: 2,
    duplicateCount: 1,
    importableCount: 2,
    validationIssueCount: 2,
  });
});

test("validation issues are not mistaken for invalid record counts", () => {
  const summary = summarizeValidation({
    row_count: 4,
    valid_count: 2,
    duplicate_count: 2,
    existing_duplicate_count: 1,
    importable_count: 1,
    error_count: 3,
  });

  assert.equal(summary.invalidCount, 1);
  assert.equal(summary.validationIssueCount, 3);
});

test("import outcome is successful only when the API confirms inserted records", () => {
  const validation = {
    row_count: 1,
    valid_count: 1,
    duplicate_count: 0,
    existing_duplicate_count: 0,
    importable_count: 1,
    error_count: 0,
  };

  assert.equal(getImportOutcome({ imported_count: 1 }, validation).success, true);
  assert.equal(getImportOutcome({ imported_count: 0, duplicate_count: 1 }, validation).success, false);
  assert.equal(getImportOutcome({ status: "confirmed" }, validation).success, false);
});

test("zero-record outcomes explain empty, duplicate, and invalid imports", () => {
  const empty = getImportOutcome({ imported_count: 0 }, {
    row_count: 0,
    valid_count: 0,
    duplicate_count: 0,
    existing_duplicate_count: 0,
    importable_count: 0,
    error_count: 0,
  });
  const duplicate = getImportOutcome({ imported_count: 0, duplicate_count: 2 }, {
    row_count: 2,
    valid_count: 2,
    duplicate_count: 2,
    existing_duplicate_count: 2,
    importable_count: 0,
    error_count: 0,
  });
  const invalid = getImportOutcome({ imported_count: 0 }, {
    row_count: 1,
    valid_count: 0,
    duplicate_count: 0,
    existing_duplicate_count: 0,
    importable_count: 0,
    error_count: 1,
  });

  assert.match(empty.message, /no data rows/i);
  assert.match(duplicate.message, /duplicates/i);
  assert.match(invalid.message, /validation/i);
});

test("missing validation fields are not replaced with guessed counts", () => {
  assert.equal(summarizeValidation({ row_count: 3, valid_count: 2 }).invalidCount, null);
});

test("validation messages are phrased for non-technical users", () => {
  assert.equal(
    humanizeValidationMessage("Timestamp is not a valid date/time."),
    "Use a recognizable date/time, such as 2026-03-30 14:30.",
  );
});
