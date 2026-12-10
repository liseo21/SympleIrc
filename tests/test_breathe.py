"""Release 4.21: /breathe, a calm breathing guide, in breathe.py."""

import support  # noqa: F401  (a throwaway settings folder)

from test_window import WindowTestCase


class BreatheTests(WindowTestCase):
    def tearDown(self):
        self.frame.breathe.stop()
        super().tearDown()

    def test_a_minute_of_steps_then_done(self):
        breathe = self.frame.breathe
        self.frame.commands.handle("/breathe")
        self.assertEqual(self.speaker.spoken[-1], "Breathe in.")
        self.assertTrue(breathe.running)
        heard = ["Breathe in."]
        while breathe.running:
            breathe.timer.Stop()  # pyright: ignore[reportOptionalMemberAccess]
            breathe.step()
            heard.append(self.speaker.spoken[-1])
        self.assertEqual(heard[:4], ["Breathe in.", "Hold.", "Breathe out.", "Breathe in."])
        self.assertEqual(len(heard), 16, "15 steps of 4 seconds, then done")
        self.assertEqual(heard[-2], "Breathe out.")
        self.assertEqual(heard[-1], "Done. Well breathed.")

    def test_minutes_stop_and_usage(self):
        self.frame.commands.handle("/breathe 3")
        self.assertEqual(self.frame.breathe.left, 44, "45 steps, one already said")
        self.frame.commands.handle("/breathe stop")
        self.assertEqual(self.speaker.spoken[-1], "Breathing stopped.")
        self.assertFalse(self.frame.breathe.running)
        self.frame.commands.handle("/breathe stop")
        self.assertEqual(self.speaker.spoken[-1], "No breathing guide is running.")
        for wrong in ("/breathe 11", "/breathe 0", "/breathe slowly"):
            self.frame.commands.handle(wrong)
            self.assertTrue(self.speaker.spoken[-1].startswith("Usage: /breathe"), wrong)
