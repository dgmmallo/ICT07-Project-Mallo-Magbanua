"""Risk status for a trainee. Computed on the fly (never stored) so it can't go stale.

Compares hours actually rendered with the hours expected so far, assuming hours are
spread evenly across the placement period:
    ratio >= 0.9  -> ON_TRACK
    0.6 - 0.9     -> BEHIND
    < 0.6         -> AT_RISK
"""
ON_TRACK, BEHIND, AT_RISK, COMPLETED, INACTIVE = "ON_TRACK", "BEHIND", "AT_RISK", "COMPLETED", "INACTIVE"

RISK_LABELS = {
    ON_TRACK: "On track",
    BEHIND: "Behind",
    AT_RISK: "At risk",
    COMPLETED: "Completed",
    INACTIVE: "Inactive",
}


def compute_risk(*, status, required_hours, rendered_hours, start_date, end_date, today):
    if status == "DROPPED":
        return INACTIVE
    if status == "COMPLETED" or rendered_hours >= required_hours:
        return COMPLETED
    total_days = (end_date - start_date).days
    if total_days <= 0:
        return ON_TRACK
    elapsed = min(1.0, max(0.0, (today - start_date).days / total_days))
    expected = required_hours * elapsed
    if expected < 1:            # too early in the placement to judge
        return ON_TRACK
    ratio = rendered_hours / expected
    if ratio >= 0.9:
        return ON_TRACK
    if ratio >= 0.6:
        return BEHIND
    return AT_RISK
