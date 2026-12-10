"""Converting units (/convert, release 4.11), with no internet.

  /convert 5 km to miles     length, weight, volume, speed and temperature:
                             "5 kilometres is 3.11 miles"
  /convert 70 f in c         "to" or "in"; short or long names, singular or plural

Cups, pints, quarts, gallons and fluid ounces are the US ones."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

USAGE = (
    "Usage: /convert, a number, a unit, to, and another unit, such as /convert 5 km to miles "
    "or /convert 70 f to c. Length, weight, volume, speed and temperature."
)
ASKED = re.compile(r"^(-?\d+(?:,\d{3})*(?:[.,]\d+)?)\s*(.+?)\s+(?:to|in|into)\s+(.+)$")
THOUSANDS = re.compile(r",(?=\d{3}(?:\D|$))")  # 1,000 is a thousand; 1,5 is one and a half

# unit -> (kind, how many of the kind's base unit one is, singular, plural, names typed)
UNITS: dict[str, tuple[str, float, str, str, tuple[str, ...]]] = {
    "mm": ("length", 0.001, "millimetre", "millimetres", ("millimeter", "millimeters")),
    "cm": ("length", 0.01, "centimetre", "centimetres", ("centimeter", "centimeters")),
    "m": ("length", 1.0, "metre", "metres", ("meter", "meters")),
    "km": ("length", 1000.0, "kilometre", "kilometres", ("kilometer", "kilometers", "kms")),
    "in": ("length", 0.0254, "inch", "inches", ("inch", "inches")),
    "ft": ("length", 0.3048, "foot", "feet", ("foot", "feet")),
    "yd": ("length", 0.9144, "yard", "yards", ("yds",)),
    "mi": ("length", 1609.344, "mile", "miles", ()),
    "mg": ("weight", 0.000001, "milligram", "milligrams", ()),
    "g": ("weight", 0.001, "gram", "grams", ("gm", "gr")),
    "kg": ("weight", 1.0, "kilogram", "kilograms", ("kilo", "kilos", "kgs")),
    "t": ("weight", 1000.0, "tonne", "tonnes", ("ton", "tons")),
    "oz": ("weight", 0.028349523125, "ounce", "ounces", ()),
    "lb": ("weight", 0.45359237, "pound", "pounds", ("lbs",)),
    "st": ("weight", 6.35029318, "stone", "stone", ("stones",)),
    "ml": ("volume", 0.001, "millilitre", "millilitres", ("milliliter", "milliliters")),
    "cl": ("volume", 0.01, "centilitre", "centilitres", ("centiliter", "centiliters")),
    "l": ("volume", 1.0, "litre", "litres", ("liter", "liters", "ltr")),
    "tsp": ("volume", 0.00492892159375, "teaspoon", "teaspoons", ()),
    "tbsp": ("volume", 0.01478676478125, "tablespoon", "tablespoons", ()),
    "floz": (
        "volume",
        0.0295735295625,
        "fluid ounce",
        "fluid ounces",
        ("fl oz", "fluid ounce", "fluid ounces"),
    ),
    "cup": ("volume", 0.2365882365, "cup", "cups", ()),
    "pt": ("volume", 0.473176473, "pint", "pints", ()),
    "qt": ("volume", 0.946352946, "quart", "quarts", ()),
    "gal": ("volume", 3.785411784, "gallon", "gallons", ()),
    "m/s": (
        "speed",
        1.0,
        "metre a second",
        "metres a second",
        ("mps", "meters per second", "metres per second"),
    ),
    "km/h": ("speed", 1 / 3.6, "kilometre an hour", "kilometres an hour", ("kmh", "kph", "kmph")),
    "mph": ("speed", 0.44704, "mile an hour", "miles an hour", ("miles per hour", "mi/h")),
    "knot": ("speed", 0.514444444, "knot", "knots", ("kn", "kt", "kts")),
    "c": ("temperature", 1.0, "degree Celsius", "degrees Celsius", ("°c", "celsius", "centigrade")),
    "f": ("temperature", 1.0, "degree Fahrenheit", "degrees Fahrenheit", ("°f", "fahrenheit")),
    "k": ("temperature", 1.0, "kelvin", "kelvin", ("kelvins",)),
}


def find_unit(typed: str) -> str | None:
    """The unit's key from what was typed: "km", "kilometres", "Miles", "°F"."""
    word = " ".join(typed.lower().split()).rstrip(".")
    for key, (_, _, one, many, others) in UNITS.items():
        if word in (key, one.lower(), many.lower(), *others):
            return key
    if word.endswith("s") and word[:-1] in UNITS:
        return word[:-1]  # "cups", "mis"
    return None


def to_celsius(value: float, unit: str) -> float:
    return value if unit == "c" else (value - 32) * 5 / 9 if unit == "f" else value - 273.15


def from_celsius(value: float, unit: str) -> float:
    return value if unit == "c" else value * 9 / 5 + 32 if unit == "f" else value + 273.15


def number_words(value: float) -> str:
    """A number as it is said: at most 2 places, more for a tiny one; no trailing zeros."""
    tiny = value != 0 and abs(value) < 0.01
    text = f"{value:.3g}" if tiny else f"{value:,.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def unit_words(value: float, unit: str) -> str:
    _, _, one, many, _ = UNITS[unit]
    return f"{number_words(value)} {one if number_words(value) in ('1', '-1') else many}"


def convert_text(text: str) -> str:
    """What you hear for /convert text."""
    asked = ASKED.match(text.strip())
    if asked is None:
        return USAGE
    number, typed_from, typed_to = asked.groups()
    value = float(THOUSANDS.sub("", number).replace(",", "."))
    unit_from, unit_to = find_unit(typed_from), find_unit(typed_to)
    if unit_from is None or unit_to is None:
        unknown = typed_from if unit_from is None else typed_to
        return f"I do not know the unit {unknown}. " + USAGE
    kind_from, kind_to = UNITS[unit_from][0], UNITS[unit_to][0]
    if kind_from != kind_to:
        return f"{UNITS[unit_from][3].capitalize()} are {kind_from}, and {UNITS[unit_to][3]} are {kind_to}."
    if kind_from == "temperature":
        result = from_celsius(to_celsius(value, unit_from), unit_to)
    else:
        result = value * UNITS[unit_from][1] / UNITS[unit_to][1]
    return f"{unit_words(value, unit_from)} is {unit_words(result, unit_to)}."


def convert(frame: MainFrame, argument: str) -> None:
    """/convert number unit to unit."""
    frame.review.speak_now(convert_text(argument), as_written=True)
