import json
from types import SimpleNamespace
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .services import get_engine, run_evaluation


def chat(client, message, agree=True):
    return client.post(reverse("triage:api_chat"), json.dumps({"message": message, "agree": agree}),
                       content_type="application/json")


class TriageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_data", verbosity=0)

    def analyze(self, text):
        return get_engine().analyze(text)

    def test_singlish_headache_is_understood(self):
        a = self.analyze("oluwa ridenawa tikak")
        self.assertIn("headache", a.normalised)
        self.assertEqual(a.urgency, "LOW")

    def test_red_flag_overrides_similarity(self):
        a = self.analyze("chest pain but also mild cold and runny nose")
        self.assertEqual(a.urgency, "HIGH")
        self.assertTrue(a.override)

    def test_singlish_red_flag(self):
        self.assertEqual(self.analyze("husma ganna amaruwa").urgency, "HIGH")

    def test_sinhala_and_tamil_script_input(self):
        self.assertEqual(self.analyze("පපුව රිදෙනවා").urgency, "HIGH")
        self.assertEqual(self.analyze("நெஞ்சு வலி").urgency, "HIGH")
        self.assertEqual(self.analyze("බඩ රිදෙනවා").urgency, "MODERATE")

    def test_fever_and_headache_is_not_high(self):
        self.assertEqual(self.analyze("fever and headache").urgency, "MODERATE")

    def test_unclear_input_is_cautious(self):
        a = self.analyze("hello there")
        self.assertTrue(a.low_confidence)
        self.assertEqual(a.urgency, "MODERATE")

    def test_chat_requires_consent(self):
        self.assertEqual(chat(self.client, "fever", agree=False).status_code, 400)

    def test_chat_api_returns_urgency(self):
        r = chat(self.client, "papuwe kakkuma")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["urgency"], "HIGH")

    def test_patient_reply_hides_technical_details(self):
        r = chat(self.client, "una thiyenawa").json()
        self.assertNotIn("debug", r)
        self.assertIn("meaning", r)

    def test_chat_page_has_disclaimer(self):
        r = self.client.get(reverse("triage:chat"))
        self.assertContains(r, 'id="chat"')
        self.assertContains(r, "not a diagnosis")

    def test_language_switch_translates_page_and_reply(self):
        self.client.post(reverse("triage:set_language"), {"language": "si", "next": "/"})
        page = self.client.get(reverse("triage:chat"))
        self.assertContains(page, "රෝග ලක්ෂණ පරීක්ෂා කරන්න")
        reply = chat(self.client, "papuwe kakkuma").json()
        self.assertEqual(reply["label"], "ඉහළ හදිසි මට්ටම")
        self.assertFalse(reply["top"]["english_only"])

    def test_untranslated_topic_falls_back_to_english(self):
        self.client.post(reverse("triage:set_language"), {"language": "ta", "next": "/"})
        reply = chat(self.client, "scratchy throat and hoarse voice").json()
        self.assertTrue(reply["top"]["english_only"])
        self.assertTrue(reply["label"])

    def test_invalid_language_is_ignored(self):
        self.client.post(reverse("triage:set_language"), {"language": "zz", "next": "/"})
        self.assertContains(self.client.get(reverse("triage:chat")), "Check symptoms")

    def test_new_language_can_be_added_by_import(self):
        from .langpack import import_language_pack
        import_language_pack({"code": "hi", "name": "Hindi", "native_name": "हिन्दी",
                              "ui": {"nav.chat": "लक्षण जांचें"}})
        self.client.post(reverse("triage:set_language"), {"language": "hi", "next": "/"})
        page = self.client.get(reverse("triage:chat"))
        self.assertContains(page, "लक्षण जांचें")
        self.assertContains(page, "Find care nearby")      # untranslated keys fall back to English

    def test_facilities_api_validates_input(self):
        self.assertEqual(self.client.get(reverse("triage:api_facilities")).status_code, 400)
        self.assertEqual(self.client.get(reverse("triage:api_facilities"), {"lat": "999", "lng": "0"}).status_code, 400)

    def test_evaluation_page_is_staff_only(self):
        self.assertEqual(self.client.get(reverse("triage:evaluation")).status_code, 302)

    def test_evaluation_meets_safety_target(self):
        run = run_evaluation()
        self.assertEqual(run.total, 50)
        self.assertEqual(run.report["under_triage"], 0)

    def test_band_explains_the_specific_condition(self):
        generic = {"LOW": "Your symptoms sound mild and usually settle by themselves"}
        headache = chat(self.client, "oluwa ridenawa tikak").json()
        self.assertEqual(headache["urgency"], "LOW")
        self.assertIn("headache", headache["meaning"].lower())
        self.assertNotIn(generic["LOW"], headache["meaning"])
        fever = chat(self.client, "una thiyenawa").json()
        self.assertIn("infection", fever["meaning"].lower())
        self.assertNotEqual(headache["meaning"], fever["meaning"])

    def test_emergency_rule_explains_its_own_topic(self):
        r = chat(self.client, "chest pain but also mild cold and runny nose").json()
        self.assertEqual(r["urgency"], "HIGH")
        self.assertEqual(r["top"]["title"], "Chest pain or pressure")
        self.assertIn("heart", r["meaning"].lower())

    def test_specific_explanation_in_sinhala(self):
        self.client.post(reverse("triage:set_language"), {"language": "si", "next": "/"})
        r = chat(self.client, "una thiyenawa").json()
        self.assertIn("ආසාදන", r["meaning"])

    def test_shipped_languages_are_complete(self):
        """Language packs must cover every topic, red-flag message and interface string (no English leaks)."""
        from .i18n import english
        from .models import KnowledgeEntry, KnowledgeEntryTranslation, Language, RedFlagRule, RedFlagRuleTranslation, UiText
        for code in ("si", "ta"):
            lang = Language.objects.get(code=code)
            self.assertEqual(UiText.objects.filter(language=lang).exclude(text="").count(), len(english()), code)
            for e in KnowledgeEntry.objects.filter(is_active=True):
                tr = KnowledgeEntryTranslation.objects.filter(entry=e, language=lang).first()
                self.assertIsNotNone(tr, f"{code}: no translation for '{e.title}'")
                for f in ("title", "summary", "guidance", "seek_care", "level_explanation"):
                    self.assertTrue(getattr(tr, f), f"{code}: '{e.title}' is missing {f}")
            for r in RedFlagRule.objects.filter(is_active=True):
                self.assertTrue(RedFlagRuleTranslation.objects.filter(rule=r, language=lang).exists(), f"{code}: {r.name}")

    def test_no_topic_is_english_only_in_shipped_languages(self):
        for code in ("si", "ta"):
            self.client.post(reverse("triage:set_language"), {"language": code, "next": "/"})
            for text in ("scratchy throat and hoarse voice", "constipation", "una thiyenawa", "papuwe kakkuma", "dizzy"):
                r = chat(self.client, text).json()
                if r["top"]:
                    self.assertFalse(r["top"]["english_only"], f"{code}: {text}")


OSM_SAMPLE = {"elements": [
    {"type": "node", "lat": 7.2100, "lon": 79.8400, "tags": {"amenity": "hospital", "name": "Negombo General Hospital",
                                                              "phone": "+94 31 222 2261; +94 31 000", "opening_hours": "24/7"}},
    {"type": "way", "center": {"lat": 7.2300, "lon": 79.8500}, "tags": {"amenity": "hospital", "name": "Lanka Hospital"}},
    {"type": "node", "lat": 7.2101, "lon": 79.8401, "tags": {"amenity": "hospital"}},          # unnamed: skipped
]}


def fake_post(*args, **kwargs):
    return SimpleNamespace(status_code=200, json=lambda: OSM_SAMPLE)


def fake_geocode(*args, **kwargs):
    return SimpleNamespace(status_code=200, json=lambda: [{"lat": "7.2084", "lon": "79.8358"}])


@override_settings(GOOGLE_PLACES_API_KEY="")
class FindCareTests(TestCase):
    """The nearby search works without any Google key (OpenStreetMap) and returns map-ready data."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_data", verbosity=0)

    def test_location_search_returns_sorted_results_with_coordinates(self):
        with mock.patch("triage.places.requests.post", fake_post):
            r = self.client.get(reverse("triage:api_facilities"), {"lat": "7.2084", "lng": "79.8358", "type": "hospital"})
        data = r.json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(data["source"], "osm")
        self.assertEqual([p["name"] for p in data["results"]], ["Negombo General Hospital", "Lanka Hospital"])
        first = data["results"][0]
        self.assertTrue({"lat", "lng", "distance_km", "maps_url"} <= set(first))
        self.assertEqual(first["phone"], "+94 31 222 2261")
        self.assertLess(first["distance_km"], data["results"][1]["distance_km"])

    def test_area_search_finds_the_place_first(self):
        with mock.patch("triage.places.requests.get", fake_geocode), mock.patch("triage.places.requests.post", fake_post):
            r = self.client.get(reverse("triage:api_facilities"), {"area": "Negombo", "type": "pharmacy"})
        self.assertEqual(r.status_code, 200)
        self.assertAlmostEqual(r.json()["center"]["lat"], 7.2084)

    def test_unknown_area_message_is_in_the_chosen_language(self):
        self.client.post(reverse("triage:set_language"), {"language": "si", "next": "/"})
        with mock.patch("triage.places.requests.get", lambda *a, **k: SimpleNamespace(status_code=200, json=lambda: [])):
            r = self.client.get(reverse("triage:api_facilities"), {"area": "Nowhereville", "type": "hospital"})
        self.assertEqual(r.status_code, 502)
        self.assertIn("ස්ථානය", r.json()["error"])

    def test_map_service_down_gives_a_friendly_error(self):
        def boom(*a, **k):
            raise __import__("requests").RequestException("down")
        with mock.patch("triage.places.requests.post", boom):
            r = self.client.get(reverse("triage:api_facilities"), {"lat": "7.2", "lng": "79.8", "type": "clinic"})
        self.assertEqual(r.status_code, 502)
        self.assertIn("fallback_url", r.json())

    def test_find_care_page_has_map_and_kinds(self):
        r = self.client.get(reverse("triage:find_care"))
        self.assertContains(r, "data-map")
        self.assertContains(r, "leaflet")
        for kind in ("hospital", "clinic", "pharmacy"):
            self.assertContains(r, f'data-kind="{kind}"')


class LandingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_data", verbosity=0)

    def test_front_page_leads_to_chat_and_map(self):
        r = self.client.get(reverse("triage:home"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'href="%s"' % reverse("triage:chat"))
        self.assertContains(r, 'href="%s"' % reverse("triage:find_care"))
        self.assertContains(r, "Not feeling well?")

    def test_front_page_is_translated(self):
        self.client.post(reverse("triage:set_language"), {"language": "ta", "next": "/"})
        self.assertContains(self.client.get(reverse("triage:home")), "உடல்நிலை சரியில்லையா?")
