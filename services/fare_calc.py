"""
Distance and stage-based fare calculator for Namma Metro & BMTC Buses (INR).
"""


def metro_fare_inr(distance_km: float, use_smart_card: bool = False) -> float:
    """Namma Metro slab-based fare structure (approximate 2025/2026 slabs)."""
    if distance_km <= 0:
        return 0.0
    if distance_km <= 2.0:
        fare = 10
    elif distance_km <= 4.0:
        fare = 15
    elif distance_km <= 6.0:
        fare = 20
    elif distance_km <= 8.0:
        fare = 25
    elif distance_km <= 10.0:
        fare = 30
    elif distance_km <= 15.0:
        fare = 40
    elif distance_km <= 20.0:
        fare = 50
    elif distance_km <= 25.0:
        fare = 55
    else:
        fare = 60

    if use_smart_card:
        fare = round(fare * 0.95, 1)
    return float(fare)


def bus_fare_inr(distance_km: float, bus_type: str = "ordinary", line_code: str = "") -> float:
    """BMTC Ordinary, Vajra AC, and KIA Airport Express stage-based fare structure (INR)."""
    if distance_km <= 0:
        return 0.0

    # Dedicated airport express (Vayu Vajra KIA) flat distance-band pricing
    if line_code.startswith("KIA"):
        if distance_km <= 10.0:
            return 90.0
        elif distance_km <= 20.0:
            return 160.0
        elif distance_km <= 30.0:
            return 220.0
        else:
            return 270.0

    if bus_type == "ac":
        if distance_km <= 2.0:
            return 15.0
        elif distance_km <= 4.0:
            return 25.0
        elif distance_km <= 6.0:
            return 35.0
        elif distance_km <= 10.0:
            return 45.0
        elif distance_km <= 15.0:
            return 55.0
        elif distance_km <= 20.0:
            return 65.0
        elif distance_km <= 30.0:
            return 80.0
        else:
            return 100.0
    else:
        if distance_km <= 2.0:
            return 6.0
        elif distance_km <= 4.0:
            return 12.0
        elif distance_km <= 6.0:
            return 16.0
        elif distance_km <= 10.0:
            return 22.0
        elif distance_km <= 15.0:
            return 26.0
        elif distance_km <= 22.0:
            return 30.0
        else:
            return 35.0


def calculate_route_fare(segments: list, use_smart_card: bool = False) -> dict:
    """
    Calculate itemized fare across transit segments.
    Metro transfers within the metro network are charged as a single continuous metro distance.
    Each separate bus boarding incurs a separate stage-based ticket.
    """
    metro_km = 0.0
    bus_fare_total = 0.0
    breakdown = []

    for seg in segments:
        mode = seg["mode"]
        dist = seg["distance_km"]
        if mode == "metro":
            metro_km += dist
        elif mode == "bus":
            b_type = seg.get("bus_type") or "ordinary"
            line_code = seg.get("line_code") or ""
            fare = bus_fare_inr(dist, b_type, line_code=line_code)
            bus_fare_total += fare
            breakdown.append({
                "label": f"BMTC {seg['line_code']} ({'AC' if b_type == 'ac' else 'Ord'})",
                "mode": "bus",
                "distance_km": round(dist, 2),
                "fare_inr": round(fare, 2),
            })

    metro_fare_total = metro_fare_inr(metro_km, use_smart_card=use_smart_card)
    if metro_km > 0:
        breakdown.insert(0, {
            "label": "Namma Metro" + (" (Smart Card -5%)" if use_smart_card else ""),
            "mode": "metro",
            "distance_km": round(metro_km, 2),
            "fare_inr": round(metro_fare_total, 2),
        })

    total = round(metro_fare_total + bus_fare_total, 2)
    smart_card_saving = 0.0
    if metro_km > 0 and not use_smart_card:
        smart_card_saving = round(metro_fare_total - metro_fare_inr(metro_km, use_smart_card=True), 2)

    return {
        "metro_fare": round(metro_fare_total, 2),
        "bus_fare": round(bus_fare_total, 2),
        "total_fare": total,
        "currency": "INR",
        "smart_card_applied": use_smart_card,
        "smart_card_potential_saving": smart_card_saving,
        "breakdown": breakdown,
    }
