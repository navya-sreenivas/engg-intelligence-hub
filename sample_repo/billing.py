"""Billing helpers built on top of the calculator."""
from calculator import add, multiply


def calculate_amount(items, tax_rate=0.1):
    """Return the total cost of all items including tax."""
    subtotal = 0
    for price, quantity in items:
        subtotal = add(subtotal, multiply(price, quantity))
    return multiply(subtotal, 1 + tax_rate)


class Invoice:
    """A customer invoice."""

    def __init__(self, items):
        self.items = items

    def total(self):
        """Total payable amount for this invoice."""
        return calculate_amount(self.items)
