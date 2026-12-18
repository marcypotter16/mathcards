"""Grouping for inline ring expressions. Products and tensors show their binary grouping."""

from enum import IntEnum


class Binding(IntEnum):
    PRODUCT = 1
    QUOTIENT = 2
    ATOM = 3


def operand(ring, binding: Binding) -> str:
    value = ring.typst_str
    if getattr(ring, "typst_binding", Binding.ATOM) <= binding:
        return f"lr(({value}))"
    return value


def binary_label(left, operator: str, right) -> str:
    return f"{operand(left, Binding.PRODUCT)} {operator} {operand(right, Binding.PRODUCT)}"


def quotient_label(base, ideal: str) -> str:
    return f"frac({operand(base, Binding.QUOTIENT)}, {ideal})"
