"""Integer exercises. See NOTICE.md."""
import random


def addition(max_sum, max_addend):
    a = random.randint(1, min(max_addend, max_sum - 1))
    b = random.randint(1, min(max_sum - a, max_addend))
    return a, b, a + b


def subtraction(max_minuend, max_diff):
    a = random.randint(3, max_minuend)
    b = random.randint(max(1, a - max_diff), a - 1)
    return a, b, a - b


def multiplication(max_multi):
    a = random.randint(2, max_multi)
    b = random.randint(2, 9)
    return a, b, a * b


def division(max_quotient):
    a, b, product = multiplication(max_quotient)
    return product, b, product // b
