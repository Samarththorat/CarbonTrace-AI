import assert from "node:assert/strict";
import test from "node:test";
import { createAnalyticsParams, getDateRangeError } from "./analyticsFilters.js";

test("analytics filters become inclusive API date bounds and optional dimensions", () => {
  assert.deepEqual(createAnalyticsParams({
    startDate: "2026-12-01",
    endDate: "2026-12-31",
    deviceId: "device-1",
    department: "Engineering",
  }), {
    start: "2026-12-01T00:00:00Z",
    end: "2026-12-31T23:59:59.999Z",
    device_id: "device-1",
    department: "Engineering",
  });
  assert.deepEqual(createAnalyticsParams({}), {});
});

test("analytics filters reject a reversed date range", () => {
  assert.match(getDateRangeError({ startDate: "2026-12-02", endDate: "2026-12-01" }), /end date/i);
  assert.equal(getDateRangeError({ startDate: "2026-12-01", endDate: "2026-12-01" }), "");
});
