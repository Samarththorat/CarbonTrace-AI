export default function AnalyticsFilters({
  values,
  devices,
  departments,
  onChange,
  onApply,
  onReset,
  disabled = false,
}) {
  return (
    <form
      className="analytics-filter-form"
      aria-label="Analytics filters"
      onSubmit={(event) => {
        event.preventDefault();
        onApply();
      }}
    >
      <label className="form-field">
        Start date
        <input
          type="date"
          value={values.startDate}
          max={values.endDate || undefined}
          onChange={(event) => onChange({ ...values, startDate: event.target.value })}
          disabled={disabled}
        />
      </label>
      <label className="form-field">
        End date
        <input
          type="date"
          value={values.endDate}
          min={values.startDate || undefined}
          onChange={(event) => onChange({ ...values, endDate: event.target.value })}
          disabled={disabled}
        />
      </label>
      <label className="form-field">
        Device
        <select
          value={values.deviceId}
          onChange={(event) => onChange({ ...values, deviceId: event.target.value })}
          disabled={disabled}
        >
          <option value="">All devices</option>
          {devices.map((device) => (
            <option key={device.device_id} value={device.device_id}>
              {device.device_name || device.device_id}
            </option>
          ))}
        </select>
      </label>
      <label className="form-field">
        Department
        <select
          value={values.department}
          onChange={(event) => onChange({ ...values, department: event.target.value })}
          disabled={disabled}
        >
          <option value="">All departments</option>
          {departments.map((department) => (
            <option key={department} value={department}>{department}</option>
          ))}
        </select>
      </label>
      <div className="analytics-filter-actions">
        <button className="primary-button" type="submit" disabled={disabled}>Apply filters</button>
        <button className="secondary-button" type="button" onClick={onReset} disabled={disabled}>
          Clear filters
        </button>
      </div>
    </form>
  );
}
