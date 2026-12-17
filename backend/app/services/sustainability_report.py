from io import BytesIO
from typing import Any

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas


def build_sustainability_pdf(report: dict[str, Any]) -> bytes:
    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=letter)
    width, height = letter
    y = height - 54

    def line(text: str, *, size: int = 10, gap: int = 16) -> None:
        nonlocal y
        if y < 54:
            pdf.showPage()
            y = height - 54
        pdf.setFont("Helvetica", size)
        safe_text = text.encode("ascii", "replace").decode("ascii")
        pdf.drawString(48, y, safe_text[:110])
        y -= gap

    def bar_chart(title: str, values: list[tuple[str, float, str]], unit: str) -> None:
        nonlocal y
        line(title, size=13, gap=20)
        max_value = max((max(0.0, value) for _, value, _ in values), default=0.0)
        if max_value <= 0:
            line(f"No positive {unit} values are available for this chart.")
            return

        chart_left = 184
        chart_width = 300
        for label, value, color in values:
            if y < 75:
                pdf.showPage()
                y = height - 54
                line(title, size=13, gap=20)
            safe_label = label.encode("ascii", "replace").decode("ascii")[:28]
            pdf.setFont("Helvetica", 9)
            pdf.setFillColor(HexColor("#34443a"))
            pdf.drawString(48, y, safe_label)
            bar_width = chart_width * max(0.0, value) / max_value
            pdf.setFillColor(HexColor(color))
            pdf.roundRect(chart_left, y - 3, bar_width, 10, 3, fill=1, stroke=0)
            pdf.setFillColor(HexColor("#17231d"))
            pdf.setFont("Helvetica", 8)
            pdf.drawRightString(
                width - 48,
                y,
                f"{value:,.4g} {unit}",
            )
            y -= 22
        y -= 4

    pdf.setTitle("CarbonTrace AI Sustainability Report")
    line("CarbonTrace AI - Sustainability Report", size=16, gap=26)
    line(f"Generated: {report['created_at']}")
    line(f"Reporting period: {report['reporting_period']}")
    line(f"Region: {report.get('region') or 'Not selected'}")
    line("")
    line("At a glance", size=13, gap=20)
    energy = report["energy"]
    if energy["record_count"] == 0:
        line("No energy records were available for this reporting period.")
    else:
        line(
            f"Energy records include {energy['measured_whole_device_kwh']:.6g} kWh measured "
            f"and {energy['estimated_whole_device_kwh']:.6g} kWh estimated."
        )
    carbon = report.get("carbon")
    if carbon is None:
        line("Carbon emissions were not calculated because no reporting region was selected.")
    elif carbon.get("calculated_record_count", 0) > 0 or (
        carbon.get("measured_kg_co2e", 0) > 0 or carbon.get("estimated_kg_co2e", 0) > 0
    ):
        line(
            f"Calculated emissions: {carbon['measured_kg_co2e']:.6g} kg from measured energy "
            f"and {carbon['estimated_kg_co2e']:.6g} kg from estimated energy."
        )
    elif carbon.get("missing_factor_record_count", 0) > 0:
        line(
            f"Carbon emissions were not calculated for {carbon['missing_factor_record_count']} "
            "eligible record(s) because no effective factor was available."
        )
    else:
        line("No eligible whole-device energy was available for a carbon calculation.")
    line("")
    line("Energy summary", size=13, gap=20)
    if energy["record_count"] == 0:
        line("No energy totals are reported because there are no records in this period.")
    line(f"Measured whole-device energy: {energy['measured_whole_device_kwh']:.6g} kWh")
    line(f"Estimated whole-device energy: {energy['estimated_whole_device_kwh']:.6g} kWh")
    line(f"CPU-package energy (separate): {energy['cpu_package_kwh']:.6g} kWh")
    line(f"Unclassified energy (excluded): {energy['unclassified_kwh']:.6g} kWh")
    line(f"Energy records: {energy['record_count']}")
    line("Measured values come from whole-device readings; estimates use a separate calculation basis.")
    bar_chart(
        "Whole-device energy by measurement type",
        [
            ("Measured", float(energy["measured_whole_device_kwh"]), "#1c7c54"),
            ("Estimated", float(energy["estimated_whole_device_kwh"]), "#78b994"),
        ],
        "kWh",
    )
    line("")
    line("Carbon summary", size=13, gap=20)
    if carbon is None:
        line("Not calculated: no reporting region was selected.")
    else:
        line(f"Calculation status: {carbon['status'].replace('_', ' ')}")
        if carbon.get("calculated_record_count", 0) > 0 or (
            carbon["measured_kg_co2e"] > 0 or carbon["estimated_kg_co2e"] > 0
        ):
            line(f"Measured-energy emissions: {carbon['measured_kg_co2e']:.6g} kg CO2e")
            line(f"Estimated-energy emissions: {carbon['estimated_kg_co2e']:.6g} kg CO2e")
        elif carbon["missing_factor_record_count"] == 0:
            line("No eligible whole-device energy was available for carbon calculation.")
        line(f"Records missing an effective factor: {carbon['missing_factor_record_count']}")
        line("Emissions use only whole-device energy with a factor effective on the record date.")
        if carbon.get("calculated_record_count", 0) > 0 or (
            carbon["measured_kg_co2e"] > 0 or carbon["estimated_kg_co2e"] > 0
        ):
            bar_chart(
                "Emissions by measurement type",
                [
                    ("Measured energy", float(carbon["measured_kg_co2e"]), "#1c7c54"),
                    ("Estimated energy", float(carbon["estimated_kg_co2e"]), "#78b994"),
                ],
                "kg CO2e",
            )
        for factor in carbon["factors_used"]:
            line(
                f"Factor: {factor['region']}, {factor['grams_co2e_per_kwh']} gCO2e/kWh, "
                f"source {factor['source']}, effective {factor['effective_from']}"
            )
    line("")
    line("Green IT Score", size=13, gap=20)
    score = report["green_score"]
    if score.get("score") is None:
        line("Status: insufficient data; no overall score is reported.")
    else:
        line(f"Score: {score['score']:.2f}/100 ({score['status']})")
    line(score["formula"], gap=24)
    line("")
    line("Measurement scope and limitations", size=13, gap=20)
    for note in (
        "Measured and estimated whole-device energy and emissions are shown separately.",
        "CPU-package, unclassified, and utilization-only data are not treated as whole-device electricity.",
        "Records without an effective organization-configured factor are not included in carbon totals.",
        "This report describes observations; it does not claim that a particular action caused a change.",
    ):
        line(note, gap=20)
    pdf.save()
    return output.getvalue()
