from io import BytesIO
from typing import Any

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

    pdf.setTitle("CarbonTrace AI Sustainability Report")
    line("CarbonTrace AI - Sustainability Report", size=16, gap=26)
    line(f"Generated: {report['created_at']}")
    line(f"Reporting period: {report['reporting_period']}")
    line(f"Region: {report.get('region') or 'Not selected'}")
    line("")
    line("Energy summary", size=13, gap=20)
    energy = report["energy"]
    if energy["record_count"] == 0:
        line("No energy records are available; totals below are empty-set totals.")
    line(f"Measured whole-device energy: {energy['measured_whole_device_kwh']:.6g} kWh")
    line(f"Estimated whole-device energy: {energy['estimated_whole_device_kwh']:.6g} kWh")
    line(f"CPU-package energy (separate): {energy['cpu_package_kwh']:.6g} kWh")
    line(f"Unclassified energy (excluded): {energy['unclassified_kwh']:.6g} kWh")
    line(f"Energy records: {energy['record_count']}")
    line("")
    line("Carbon summary", size=13, gap=20)
    carbon = report.get("carbon")
    if carbon is None:
        line("Not calculated: no reporting region was selected.")
    else:
        line(f"Calculation status: {carbon['status']}")
        line(f"Measured emissions: {carbon['measured_kg_co2e']:.6g} kgCO2e")
        line(f"Estimated emissions: {carbon['estimated_kg_co2e']:.6g} kgCO2e")
        line(f"Records missing an effective factor: {carbon['missing_factor_record_count']}")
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
        "Measured and estimated whole-device energy are reported separately.",
        "CPU-package energy is not treated as whole-device electricity.",
        "Carbon calculations use only records with an effective organization-configured factor.",
        "This report does not claim that observed changes were caused by a particular action.",
    ):
        line(note, gap=20)
    pdf.save()
    return output.getvalue()
