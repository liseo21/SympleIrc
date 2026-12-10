"""Release 4.11: converting units (/convert), in unit_convert.py."""

import unittest

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui.unit_convert import UNITS, convert_text, find_unit, number_words
from test_window import WindowTestCase


class ConvertTests(unittest.TestCase):
    def test_conversions(self):
        for asked, said in (
            ("5 km to miles", "5 kilometres is 3.11 miles."),
            ("70 f to c", "70 degrees Fahrenheit is 21.11 degrees Celsius."),
            ("100 C in F", "100 degrees Celsius is 212 degrees Fahrenheit."),
            ("0 kelvin to celsius", "0 kelvin is -273.15 degrees Celsius."),
            ("1 mile into km", "1 mile is 1.61 kilometres."),
            ("10 kg to lbs", "10 kilograms is 22.05 pounds."),
            ("1 lb to oz", "1 pound is 16 ounces."),
            ("2 cups to ml", "2 cups is 473.18 millilitres."),
            ("60 mph to km/h", "60 miles an hour is 96.56 kilometres an hour."),
            ("12 inches to feet", "12 inches is 1 foot."),
            ("1,000 m to km", "1,000 metres is 1 kilometre."),
            ("1,5 l to ml", "1.5 litres is 1,500 millilitres."),
            ("0.001 g to mg", "0.001 grams is 1 milligram."),
            ("5km to mi", "5 kilometres is 3.11 miles."),
        ):
            with self.subTest(asked):
                self.assertEqual(convert_text(asked), said)

    def test_problems(self):
        self.assertEqual(convert_text("5 km to kg"), "Kilometres are length, and kilograms are weight.")
        self.assertTrue(convert_text("3 parsecs to m").startswith("I do not know the unit parsecs. Usage"))
        self.assertTrue(convert_text("five km to mi").startswith("Usage: /convert"))
        self.assertTrue(convert_text("").startswith("Usage: /convert"))

    def test_every_unit_is_found_by_its_names(self):
        for key, (_, _, one, many, others) in UNITS.items():
            for name in (key, one, many, *others):
                with self.subTest(name):
                    self.assertEqual(find_unit(name), key)

    def test_numbers(self):
        self.assertEqual(number_words(3.10686), "3.11")
        self.assertEqual(number_words(2.0), "2")
        self.assertEqual(number_words(1500.0), "1,500")
        self.assertEqual(number_words(0.000123), "0.000123")
        self.assertEqual(number_words(-0.001), "-0.001")


class CommandTests(WindowTestCase):
    def test_command_and_key(self):
        from simple_irc.settings.key_bindings import DEFAULT_KEYS

        self.frame.commands.handle("/convert 5 km to miles")
        self.assertEqual(self.speaker.spoken[-1], "5 kilometres is 3.11 miles.")
        self.assertIn(("Alt+Shift+D", "/todo", ""), DEFAULT_KEYS)
        self.assertIn(("Alt+Shift+I", "/media where", ""), DEFAULT_KEYS)
