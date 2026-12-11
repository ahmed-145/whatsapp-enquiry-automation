import unittest

from enquiry import faq, nlu
from enquiry.config import Config


class NormalizeTest(unittest.TestCase):
    def test_strips_arabic_diacritics_and_unifies_letters(self):
        self.assertEqual(nlu.normalize("أَهْلاً"), "اهلا")

    def test_converts_arabic_indic_digits(self):
        self.assertEqual(nlu.normalize("٢ مليون"), "2 مليون")

    def test_collapses_whitespace(self):
        self.assertEqual(nlu.normalize("  two   beds "), "two beds")


class IntentTest(unittest.TestCase):
    def test_opt_out_english(self):
        self.assertEqual(nlu.detect_intent("please stop messaging me"), nlu.OPT_OUT)

    def test_opt_out_arabic(self):
        self.assertEqual(nlu.detect_intent("مش عايز رسايل"), nlu.OPT_OUT)

    def test_human(self):
        self.assertEqual(nlu.detect_intent("can i speak to a human?"), nlu.HUMAN)

    def test_booking(self):
        self.assertEqual(nlu.detect_intent("can i book a viewing tomorrow?"), nlu.BOOK_VIEWING)

    def test_greeting(self):
        self.assertEqual(nlu.detect_intent("hello there"), nlu.GREETING)

    def test_plain_question_is_other(self):
        self.assertEqual(nlu.detect_intent("what are the service charges?"), nlu.OTHER)


class SlotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = Config.load()

    def test_area_longest_alias_wins(self):
        self.assertEqual(nlu.extract_area("jumeirah beach residence", self.cfg), "JBR")
        self.assertEqual(nlu.extract_area("jbr", self.cfg), "JBR")

    def test_area_arabic(self):
        self.assertEqual(nlu.extract_area("عايز شقة في المارينا", self.cfg), "Dubai Marina")

    def test_budget_millions(self):
        self.assertEqual(nlu.extract_budget("budget 1.2m"), 1_200_000)

    def test_budget_thousands(self):
        self.assertEqual(nlu.extract_budget("under 900k"), 900_000)

    def test_budget_arabic(self):
        self.assertEqual(nlu.extract_budget("بميزانية 2 مليون"), 2_000_000)

    def test_budget_with_currency(self):
        self.assertEqual(nlu.extract_budget("1,200,000 AED"), 1_200_000)

    def test_bedrooms_are_not_a_budget(self):
        self.assertIsNone(nlu.extract_budget("3 bed"))

    def test_timing_weekend_beats_this_week(self):
        self.assertEqual(nlu.extract_timing("viewing this weekend"), "weekend")
        self.assertEqual(nlu.extract_timing("some time this week"), "this_week")

    def test_timing_arabic_tomorrow(self):
        self.assertEqual(nlu.extract_timing("معاينة بكرة"), "tomorrow")

    def test_deal_type(self):
        self.assertEqual(nlu.extract_deal_type("i want to rent"), "rent")
        self.assertEqual(nlu.extract_deal_type("looking to buy"), "buy")
        self.assertIsNone(nlu.extract_deal_type("3 bed"))

    def test_next_question_order(self):
        self.assertEqual(nlu.next_question({}), "area")
        self.assertEqual(nlu.next_question({"area": "JVC"}), "budget")
        self.assertIsNone(nlu.next_question({"area": "JVC", "budget_aed": 1, "timing": "asap"}))

    def test_score_only_counts_given_fields(self):
        self.assertEqual(nlu.score_lead({}, self.cfg), 0)
        self.assertEqual(nlu.score_lead({"area": "JVC", "budget_aed": 900000}, self.cfg), 65)
        self.assertEqual(
            nlu.score_lead({"area": "JVC", "budget_aed": 900000, "timing": "asap",
                            "deal_type": "buy", "status": "booked"}, self.cfg),
            100,
        )


class SpamTest(unittest.TestCase):
    def test_spam_phrase(self):
        self.assertTrue(nlu.looks_like_spam("SELL YOUR PROPERTY FAST"))

    def test_shouting_with_link(self):
        self.assertTrue(nlu.looks_like_spam("SPECIAL OFFER FOR AGENTS ONLY cheap.example"))

    def test_normal_enquiry_with_link_is_not_spam(self):
        self.assertFalse(nlu.looks_like_spam("hi, is this the one on https://example.com/listing/42 ?"))


class FaqTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = Config.load()

    def test_every_configured_question_matches_itself(self):
        for entry in self.cfg.faqs:
            faq_id, answer = faq.answer(entry["question"], self.cfg)
            self.assertEqual(faq_id, entry["id"], entry["question"])
            self.assertTrue(answer)

    def test_unknown_question_is_not_guessed(self):
        self.assertEqual(faq.answer("do you manage holiday homes?", self.cfg), (None, None))

    def test_arabic_alias(self):
        self.assertEqual(faq.answer("كم عمولتكم؟", self.cfg)[0], "commission")


if __name__ == "__main__":
    unittest.main()
