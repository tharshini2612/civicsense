CRITICAL_KEYWORDS = ["fire", "hospital", "gas leak", "accident", "collapsed", "hazard", "electric shock", "explosion"]
HIGH_KEYWORDS = ["garbage", "pothole", "sewage", "water leak", "five days", "school"]

def assign_priority(text: str, category: str) -> str:
    """Assign complaint priority based on safety risks and urgency."""
    text_lower = text.lower()
    
    if any(kw in text_lower for kw in CRITICAL_KEYWORDS):
        return "Critical"
    elif any(kw in text_lower for kw in HIGH_KEYWORDS):
        return "High"
    elif category in ["Electricity", "Water Supply"]:
        return "High"
    return "Medium"