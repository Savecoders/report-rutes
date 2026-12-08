"""Entry fee and discount rules from Guide §4."""

from __future__ import annotations

from ruta_patrimonial.domain.models import GroupCostResult, TicketBreakdown

DISCOUNT_HALF = 0.5


def calculate_group_entry_cost(
    base_per_adult_usd: float,
    breakdown: TicketBreakdown,
) -> GroupCostResult:
    """Compute total entry fee with 50% off for students/seniors and free under age 6."""
    if base_per_adult_usd < 0:
        raise ValueError("base_per_adult_usd must be non-negative")

    adults_usd = round(breakdown.adults * base_per_adult_usd, 2)
    students_usd = round(breakdown.students * base_per_adult_usd * DISCOUNT_HALF, 2)
    seniors_usd = round(breakdown.seniors * base_per_adult_usd * DISCOUNT_HALF, 2)
    children_usd = 0.0
    total_usd = round(adults_usd + students_usd + seniors_usd + children_usd, 2)
    total_people = (
        breakdown.adults
        + breakdown.students
        + breakdown.seniors
        + breakdown.children_under_6
    )

    return GroupCostResult(
        total_people=total_people,
        base_per_adult_usd=round(base_per_adult_usd, 2),
        adults_usd=adults_usd,
        students_usd=students_usd,
        seniors_usd=seniors_usd,
        children_usd=children_usd,
        total_usd=total_usd,
    )
