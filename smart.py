"""Read-only disk health evaluation. Missing readings never become healthy."""
def disk_health(site):
    if not site["online"]:
        return "unknown", ["Agent unreachable"]
    critical, warning = [], []
    if site.get("smart_ok") is False:
        critical.append("SMART self-assessment failed")
    for key, label in (("pending","Pending sectors"),("uncorrectable","Uncorrectable sectors")):
        if (site.get(key) or 0) > 0:
            critical.append(f"{label}: {site[key]}")
    if (site.get("reallocated") or 0) > 0:
        warning.append(f"Reallocated sectors: {site['reallocated']}")
    temp = site.get("disk_temp")
    if temp is not None:
        if temp >= 65:
            critical.append("High disk temperature")
        elif temp >= 55:
            warning.append("Elevated disk temperature")
    used = site.get("disk_used_percent")
    if used is not None:
        if used >= 95:
            critical.append("Insufficient free disk space")
        elif used >= 85:
            warning.append("Low free disk space")
    wear = site.get("wear_percent")
    if wear is not None and wear >= 90:
        warning.append("SSD wear is high")
    if critical:
        return "critical", critical + warning
    if warning:
        return "warning", warning
    if site.get("smart_ok") is True:
        return "healthy", ["No issue detected in reported SMART values"]
    return "unknown", ["SMART data not available"]
