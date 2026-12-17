const ACTIVE_RECOMMENDATION_STATUSES = new Set(["open", "accepted", "in_progress"]);

function isFiniteNumber(value) {
  return typeof value === "number" && Number.isFinite(value);
}

export function createDashboardModel({
  energy,
  trends,
  deviceAnalytics,
  devices,
  recommendations,
  investigations,
  carbon,
}) {
  const hasEnergyRecords = isFiniteNumber(energy?.record_count) && energy.record_count > 0;
  const recommendationItems = Array.isArray(recommendations?.recommendations)
    ? recommendations.recommendations
    : [];
  const activeRecommendations = recommendationItems.filter((item) =>
    ACTIVE_RECOMMENDATION_STATUSES.has(item.status),
  );
  const quantifiedSavings = activeRecommendations
    .map((item) => item.estimated_energy_savings_kwh)
    .filter(isFiniteNumber);
  const recommendationTotal = isFiniteNumber(recommendations?.total)
    ? recommendations.total
    : recommendationItems.length;
  const recommendationsComplete = recommendationTotal <= recommendationItems.length;
  const deviceItems = Array.isArray(deviceAnalytics?.devices) ? deviceAnalytics.devices : [];
  const topDevices = deviceItems
    .map((device) => {
      const measuredKwh = isFiniteNumber(device.measured_whole_device_kwh)
        ? device.measured_whole_device_kwh
        : 0;
      const estimatedKwh = isFiniteNumber(device.estimated_whole_device_kwh)
        ? device.estimated_whole_device_kwh
        : 0;
      return {
        ...device,
        measuredKwh,
        estimatedKwh,
        totalKwh: measuredKwh + estimatedKwh,
      };
    })
    .filter((device) => device.totalKwh > 0)
    .sort((left, right) => right.totalKwh - left.totalKwh)
    .slice(0, 5);
  const calculatedCarbon = carbon?.status === "calculated"
    && isFiniteNumber(carbon.calculated_record_count)
    && carbon.calculated_record_count > 0
    && isFiniteNumber(carbon.total_kg_co2e)
    ? {
      totalKg: carbon.total_kg_co2e,
      measuredKg: isFiniteNumber(carbon.measured_kg_co2e) ? carbon.measured_kg_co2e : 0,
      estimatedKg: isFiniteNumber(carbon.estimated_kg_co2e) ? carbon.estimated_kg_co2e : 0,
      recordCount: carbon.calculated_record_count,
    }
    : null;

  return {
    hasEnergyRecords,
    measuredEnergyKwh: hasEnergyRecords && isFiniteNumber(energy.measured_whole_device_kwh)
      ? energy.measured_whole_device_kwh
      : null,
    estimatedEnergyKwh: hasEnergyRecords && isFiniteNumber(energy.estimated_whole_device_kwh)
      ? energy.estimated_whole_device_kwh
      : null,
    wholeDeviceEnergyKwh: hasEnergyRecords && isFiniteNumber(energy.whole_device_energy_kwh)
      ? energy.whole_device_energy_kwh
      : null,
    activeDeviceCount: Array.isArray(devices?.devices)
      ? devices.devices.filter((device) => device.status === "online").length
      : null,
    potentialSavingsKwh: recommendationsComplete && quantifiedSavings.length
      ? quantifiedSavings.reduce((total, value) => total + value, 0)
      : null,
    quantifiedSavingsCount: quantifiedSavings.length,
    recommendationsComplete,
    activeRecommendations,
    activeRecommendationCount: activeRecommendations.length,
    topDevices,
    energyTrend: Array.isArray(trends?.daily) ? trends.daily.slice(-30) : [],
    investigations: Array.isArray(investigations?.investigations)
      ? investigations.investigations
      : [],
    recommendations: recommendationItems,
    carbon: calculatedCarbon,
    carbonStatus: carbon?.status || null,
    missingFactorRecordCount: isFiniteNumber(carbon?.missing_factor_record_count)
      ? carbon.missing_factor_record_count
      : null,
    energyRecordCount: isFiniteNumber(energy?.record_count) ? energy.record_count : null,
  };
}

export function getCarbonRegions(emissionFactors) {
  if (!Array.isArray(emissionFactors)) return [];
  return [...new Set(
    emissionFactors
      .map((factor) => factor.region?.trim())
      .filter(Boolean),
  )].sort((left, right) => left.localeCompare(right));
}
