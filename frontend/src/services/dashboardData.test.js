import assert from "node:assert/strict";
import test from "node:test";
import { createDashboardModel, getCarbonRegions } from "./dashboardData.js";

test("empty API responses do not produce dashboard metrics", () => {
  const model = createDashboardModel({
    energy: {
      record_count: 0,
      measured_whole_device_kwh: 0,
      estimated_whole_device_kwh: 0,
      whole_device_energy_kwh: 0,
    },
    trends: { daily: [] },
    deviceAnalytics: { devices: [] },
    devices: { devices: [] },
    recommendations: { total: 0, recommendations: [] },
    investigations: { investigations: [] },
    carbon: { status: "no_eligible_energy", total_kg_co2e: 0 },
  });

  assert.equal(model.hasEnergyRecords, false);
  assert.equal(model.measuredEnergyKwh, null);
  assert.equal(model.estimatedEnergyKwh, null);
  assert.equal(model.carbon, null);
  assert.equal(model.potentialSavingsKwh, null);
  assert.equal(model.activeDeviceCount, 0);
  assert.deepEqual(model.topDevices, []);
});

test("populated API responses keep measurement scopes and quantified savings separate", () => {
  const model = createDashboardModel({
    energy: {
      record_count: 3,
      measured_whole_device_kwh: 12.5,
      estimated_whole_device_kwh: 4.25,
      whole_device_energy_kwh: 16.75,
    },
    trends: { daily: [{ date: "2026-12-17", measured_whole_device_kwh: 12.5 }] },
    deviceAnalytics: {
      devices: [
        { device_name: "Server A", measured_whole_device_kwh: 10, estimated_whole_device_kwh: 1 },
        { device_name: "Laptop B", measured_whole_device_kwh: 2.5, estimated_whole_device_kwh: 3.25 },
        { device_name: "Telemetry only", measured_whole_device_kwh: 0, estimated_whole_device_kwh: 0 },
      ],
    },
    devices: { devices: [{ status: "online" }, { status: "stale" }] },
    recommendations: {
      total: 4,
      recommendations: [
        { status: "open", estimated_energy_savings_kwh: 2 },
        { status: "in_progress", estimated_energy_savings_kwh: 1.5 },
        { status: "completed", estimated_energy_savings_kwh: 100 },
        { status: "open", estimated_energy_savings_kwh: null },
      ],
    },
    investigations: { investigations: [{ investigation_id: "finding-1" }] },
    carbon: {
      status: "calculated",
      calculated_record_count: 2,
      total_kg_co2e: 3.6,
      measured_kg_co2e: 2.7,
      estimated_kg_co2e: 0.9,
    },
  });

  assert.equal(model.measuredEnergyKwh, 12.5);
  assert.equal(model.estimatedEnergyKwh, 4.25);
  assert.equal(model.carbon.totalKg, 3.6);
  assert.equal(model.carbon.measuredKg, 2.7);
  assert.equal(model.potentialSavingsKwh, 3.5);
  assert.equal(model.activeDeviceCount, 1);
  assert.equal(model.recommendationsComplete, true);
  assert.deepEqual(model.topDevices.map((device) => device.device_name), ["Server A", "Laptop B"]);
});

test("potential savings are withheld when recommendation results are truncated", () => {
  const model = createDashboardModel({
    recommendations: {
      total: 501,
      recommendations: [{ status: "open", estimated_energy_savings_kwh: 20 }],
    },
  });

  assert.equal(model.recommendationsComplete, false);
  assert.equal(model.potentialSavingsKwh, null);
});

test("carbon regions are unique and empty when no factors are available", () => {
  assert.deepEqual(getCarbonRegions([
    { region: "US-CA" },
    { region: " EU-FR " },
    { region: "US-CA" },
  ]), ["EU-FR", "US-CA"]);
  assert.deepEqual(getCarbonRegions(undefined), []);
});
