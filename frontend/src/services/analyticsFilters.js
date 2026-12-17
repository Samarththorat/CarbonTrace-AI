export function createAnalyticsParams(filters) {
  const params = {};
  if (filters.startDate) params.start = `${filters.startDate}T00:00:00Z`;
  if (filters.endDate) params.end = `${filters.endDate}T23:59:59.999Z`;
  if (filters.deviceId) params.device_id = filters.deviceId;
  if (filters.department) params.department = filters.department;
  return params;
}

export function getDateRangeError(filters) {
  return filters.startDate && filters.endDate && filters.startDate > filters.endDate
    ? "The end date must be the same as or later than the start date."
    : "";
}
