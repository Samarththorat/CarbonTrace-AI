from typing import Any

from app.services.analytics import carbon_summary, energy_summary


def build_chat_context(
    energy_records: list[dict[str, Any]],
    application_records: list[dict[str, Any]],
    investigations: list[dict[str, Any]],
    recommendations: list[dict[str, Any]],
    green_score: dict[str, Any],
    factors: list[dict[str, Any]],
    region: str | None,
) -> dict[str, Any]:
    energy = energy_summary(energy_records)
    measured_devices = sorted(
        (
            device for device in energy["devices"]
            if device.get("measured_whole_device_kwh", 0) > 0
        ),
        key=lambda item: item["measured_whole_device_kwh"],
        reverse=True,
    )
    measured_apps = sorted(
        (
            item for item in energy_summary(application_records)["applications"]
            if item.get("measured_whole_device_kwh", 0) > 0
        ),
        key=lambda item: item["measured_whole_device_kwh"],
        reverse=True,
    )
    carbon = carbon_summary(energy_records, factors, region) if region else None
    severity_counts = {
        level: sum(item.get("severity") == level for item in investigations)
        for level in ("critical", "high", "medium", "low")
    }
    active_recommendations = [
        item for item in recommendations
        if item.get("status") in {"open", "accepted", "in_progress"}
    ]
    sources = []
    if energy_records:
        sources.extend(["/api/analytics/energy", "/api/analytics/devices", "/api/analytics/trends"])
    if application_records:
        sources.append("/api/analytics/applications")
    if investigations:
        sources.append("/api/investigations")
    if recommendations:
        sources.append("/api/recommendations")
    if region:
        sources.append(f"/api/analytics/carbon?region={region}")
    sources.append("/api/green-score")

    return {
        "energy": energy,
        "measured_top_device": measured_devices[0] if measured_devices else None,
        "measured_top_application": measured_apps[0] if measured_apps else None,
        "carbon": carbon,
        "investigation_count": len(investigations),
        "investigations_by_severity": severity_counts,
        "active_recommendations": active_recommendations,
        "green_score": green_score,
        "sources": sources,
        "shareable_facts": {
            "energy_record_count": energy["record_count"],
            "measured_whole_device_kwh": energy["measured_whole_device_kwh"],
            "estimated_whole_device_kwh": energy["estimated_whole_device_kwh"],
            "cpu_package_kwh_separate": energy["cpu_package_kwh"],
            "unclassified_kwh_excluded": energy["unclassified_kwh"],
            "application_record_count": len(application_records),
            "investigation_count": len(investigations),
            "investigations_by_severity": severity_counts,
            "active_recommendation_count": len(active_recommendations),
            "recommendations_by_priority": {
                priority: sum(item.get("priority") == priority for item in active_recommendations)
                for priority in ("high", "medium", "low")
            },
            "green_it_score": green_score.get("score"),
            "green_it_score_status": green_score.get("status"),
            "carbon_region": region,
            "carbon_status": carbon.get("status") if carbon else "region_not_selected",
            "measured_carbon_kg_co2e": carbon.get("measured_kg_co2e") if carbon else None,
            "estimated_carbon_kg_co2e": carbon.get("estimated_kg_co2e") if carbon else None,
            "carbon_missing_factor_count": (
                carbon.get("missing_factor_record_count") if carbon else None
            ),
        },
    }


def answer_from_organization_data(
    question: str,
    context: dict[str, Any],
) -> dict[str, Any] | None:
    normalized = question.casefold()
    sources = context["sources"]

    if "device" in normalized and any(word in normalized for word in ("most", "highest", "top")):
        top = context["measured_top_device"]
        if top is None:
            return {
                "answer": "There are no measured whole-device energy records available to rank devices. Estimated, CPU-package, and utilization-only data are not substituted for measured device energy.",
                "sources": sources,
            }
        name = top.get("device_name") or top.get("device_id") or "Unlabeled device"
        return {
            "answer": (
                f"{name} has the highest attributed measured whole-device energy in the available records "
                f"({top['measured_whole_device_kwh']:.6g} kWh). This is an observed ranking, not a finding of waste."
            ),
            "sources": sources,
        }

    if any(word in normalized for word in ("application", "app")) and any(
        word in normalized for word in ("most", "highest", "top")
    ):
        top = context["measured_top_application"]
        if top is None:
            return {
                "answer": "There are no measured whole-device records attributed to applications, so an application energy ranking is unavailable.",
                "sources": sources,
            }
        return {
            "answer": (
                f"{top['application_name']} has the highest attributed measured whole-device energy "
                f"({top['measured_whole_device_kwh']:.6g} kWh). Attribution and measurement scope should be verified before interpretation."
            ),
            "sources": sources,
        }

    if any(word in normalized for word in ("anomal", "investigation", "unusual")):
        counts = context["investigations_by_severity"]
        if context["investigation_count"] == 0:
            answer = "No investigation records are available. Run anomaly detection after collecting enough data; small samples are intentionally not classified."
        else:
            answer = (
                f"There are {context['investigation_count']} stored investigations: "
                + ", ".join(f"{key}: {value}" for key, value in counts.items())
                + ". An anomaly is an investigation lead, not proof of energy waste."
            )
        return {"answer": answer, "sources": sources}

    if "recommendation" in normalized and any(
        word in normalized for word in ("priority", "highest", "top", "recommend")
    ):
        items = context["active_recommendations"]
        if not items:
            answer = "There are no active recommendations. Generate recommendations from current organization data first."
        else:
            priority_rank = {"high": 0, "medium": 1, "low": 2}
            items = sorted(items, key=lambda item: priority_rank.get(item.get("priority"), 3))
            top = items[0]
            answer = (
                f"The highest current priority is {top.get('priority', 'unrated')}: "
                f"{top.get('title', 'Untitled recommendation')}. "
                "Savings are not quantified unless a validated calculation method supports them."
            )
        return {"answer": answer, "sources": sources}

    if "score" in normalized or "green it" in normalized:
        score = context["green_score"]
        if score.get("score") is None:
            answer = "A Green IT Score is unavailable because comparable, sufficient data is missing. The score endpoint lists which components are unavailable."
        else:
            answer = (
                f"The current Green IT Score is {score['score']:.2f}/100 "
                f"({score['status']}). It uses the documented weighted formula and available components only."
            )
        return {"answer": answer, "sources": sources}

    if "energy" in normalized and any(
        word in normalized
        for word in ("total", "consumption", "consume", "how much", "usage")
    ) and not any(word in normalized for word in ("increase", "increased", "rise", "trend")):
        energy = context["energy"]
        if energy["record_count"] == 0:
            return {
                "answer": "No energy records are available for this organization, so an energy-consumption total cannot be reported.",
                "sources": sources,
            }
        answer = (
            f"The available records contain {energy['measured_whole_device_kwh']:.6g} kWh "
            f"measured as whole-device energy and {energy['estimated_whole_device_kwh']:.6g} kWh "
            f"estimated as whole-device energy. CPU-package energy "
            f"({energy['cpu_package_kwh']:.6g} kWh) is reported separately; "
            f"{energy['unclassified_kwh']:.6g} kWh of unclassified readings are excluded from whole-device totals."
        )
        return {"answer": answer, "sources": sources}

    if (
        ("carbon" in normalized or "emission" in normalized)
        and not ("reduce" in normalized and ("carbon" in normalized or "footprint" in normalized))
    ):
        carbon = context["carbon"]
        if carbon is None:
            answer = "Select a reporting region to calculate carbon emissions; no region-specific factor was assumed."
        elif carbon["status"] == "no_eligible_energy":
            answer = f"No eligible whole-device energy records are available for a carbon calculation in {carbon['region']}."
        elif carbon["status"] != "calculated":
            answer = (
                f"Carbon emissions are not fully calculable for {carbon['region']}: status is "
                f"{carbon['status']}, with {carbon['missing_factor_record_count']} eligible records missing an effective factor."
            )
        else:
            answer = (
                f"For {carbon['region']}, calculated emissions are {carbon['measured_kg_co2e']:.6g} kgCO2e "
                f"from measured energy and {carbon['estimated_kg_co2e']:.6g} kgCO2e from estimated energy. "
                "CPU-package energy is excluded."
            )
        return {"answer": answer, "sources": sources}

    if "energy" in normalized and any(word in normalized for word in ("increase", "increased", "rise", "trend")):
        daily = context["energy"]["daily"]
        measured = [day["measured_whole_device_kwh"] for day in daily]
        if len(measured) < 2:
            answer = "There are not at least two dated daily measurements to compare. No cause can be inferred from the current data."
        else:
            previous, current = measured[-2:]
            delta = current - previous
            answer = (
                f"Measured whole-device energy changed by {delta:.6g} kWh between the latest two days "
                f"({previous:.6g} to {current:.6g} kWh). These data do not establish why it changed."
            )
        return {"answer": answer, "sources": sources}

    if "reduce" in normalized and ("carbon" in normalized or "footprint" in normalized):
        items = context["active_recommendations"]
        titles = [item.get("title") for item in items[:3] if item.get("title")]
        if titles:
            answer = "Current evidence-based actions to review: " + "; ".join(titles) + ". Their savings remain unquantified."
        else:
            answer = "No active evidence-based recommendations are available. Import eligible energy data and run investigations before prioritizing action."
        return {"answer": answer, "sources": sources}

    return None
