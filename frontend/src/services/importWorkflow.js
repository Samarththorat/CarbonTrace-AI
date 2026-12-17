function count(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function summarizeValidation(validation) {
  if (!validation || typeof validation !== "object") return null;

  const rowCount = count(validation.row_count);
  const validCount = count(validation.valid_count);
  const duplicateCount = count(validation.duplicate_count);
  const existingDuplicateCount = count(validation.existing_duplicate_count);
  const inFileDuplicateCount = duplicateCount == null || existingDuplicateCount == null
    ? null
    : Math.max(0, duplicateCount - existingDuplicateCount);
  const invalidCount = rowCount == null || validCount == null || inFileDuplicateCount == null
    ? null
    : Math.max(0, rowCount - validCount - inFileDuplicateCount);

  return {
    rowCount,
    validCount,
    invalidCount,
    duplicateCount,
    importableCount: count(validation.importable_count),
    validationIssueCount: count(validation.error_count),
  };
}

export function getImportOutcome(result, validation) {
  const importedCount = count(result?.imported_count);
  if (importedCount == null) {
    return {
      success: false,
      importedCount: null,
      message: "The server did not confirm how many records were imported. Check import history before retrying.",
    };
  }
  if (importedCount > 0) {
    return {
      success: true,
      importedCount,
      message: `${importedCount} record${importedCount === 1 ? "" : "s"} imported successfully.`,
    };
  }

  const summary = summarizeValidation(validation);
  const duplicateCount = count(result?.duplicate_count) ?? summary?.duplicateCount ?? 0;
  const invalidCount = summary?.invalidCount;

  if (summary?.rowCount === 0) {
    return {
      success: false,
      importedCount,
      message: "No records were imported because this file contains column headers but no data rows.",
    };
  }
  if (duplicateCount > 0 && invalidCount > 0) {
    return {
      success: false,
      importedCount,
      message: `No new records were imported: ${duplicateCount} duplicate row(s) were skipped and ${invalidCount} row(s) need corrections.`,
    };
  }
  if (duplicateCount > 0) {
    return {
      success: false,
      importedCount,
      message: `No new records were imported because all valid rows were duplicates (${duplicateCount} skipped).`,
    };
  }
  if ((summary?.validationIssueCount ?? 0) > 0) {
    return {
      success: false,
      importedCount,
      message: "No records were imported because the rows did not pass validation. Correct the issues and try again.",
    };
  }
  return {
    success: false,
    importedCount,
    message: "The server confirmed that no records were imported. Review the summary and try another file.",
  };
}

export function humanizeValidationMessage(message) {
  const explanations = {
    "Must be a numeric value.": "Enter a number.",
    "Must be a finite number.": "Enter a valid number.",
    "Must be between 0 and 100.": "Enter a percentage from 0 to 100.",
    "Cannot be negative.": "This value cannot be negative.",
    "Timestamp is required.": "Add a date and time for this record.",
    "Timestamp is not a valid date/time.": "Use a recognizable date/time, such as 2026-03-30 14:30.",
    "Unsupported measurement type.": "Choose one of the supported measurement types.",
    "Provide a device or application identifier.": "Add a device name, device ID, or application name.",
    "Provide at least one energy or utilization measurement.": "Add at least one energy or device-usage value.",
  };
  return explanations[message] || message;
}
