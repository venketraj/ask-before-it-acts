PRICES = {"wedding_card": 18, "visiting_card": 2, "banner": 450}  # Rs, pretend


def bill(item, quantity):
    if quantity <= 0:
        raise ValueError("quantity must be more than zero")
    return PRICES[item] * quantity
