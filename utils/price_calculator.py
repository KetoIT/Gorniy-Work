from config import PRICES


def calculate_order_price(
    practicals_count: int,
    sheets_count: int,
    large_stamps_count: int,
    small_stamps_count: int,
    complexity: str = "base",
    urgency: str = "normal"
) -> int:
    price_key = f"practical_{complexity}"
    practical_price = PRICES.get(price_key, PRICES["practical_base"])
    
    total_practicals = practicals_count * practical_price
    total_sheets = sheets_count * PRICES["sheet"]
    total_large_stamps = large_stamps_count * PRICES["stamp_large"]
    total_small_stamps = small_stamps_count * PRICES["stamp_small"]
    
    total = total_practicals + total_sheets + total_large_stamps + total_small_stamps
    
    if urgency == "urgent":
        total = int(total * 1.5)
    
    return total

