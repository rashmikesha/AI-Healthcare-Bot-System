# AI Healthcare Bot System
TICT3153 Software Engineering, Individual Project for ICT Expo 5.0
S.A.M.S.R. Jayawardhana, 2022/ICTS/109

A mobile-responsive Django web prototype that gives **general health information and basic triage guidance**
(Low / Moderate / High urgency) from symptoms typed in English or Singlish, with an on-demand nearby
hospital / clinic / pharmacy lookup. It never diagnoses, never recommends medicines, and never stores symptom
text or location.

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # then edit values (see below)
python manage.py makemigrations triage
python manage.py migrate
python manage.py seed_data                             # knowledge base, Singlish map, red flags, 50 test cases
python manage.py createsuperuser                       # the System Administrator account
python manage.py runserver
```
Open http://127.0.0.1:8000/ . Admin: http://127.0.0.1:8000/admin/ . Evaluation (staff only): /evaluation/ .

* **MySQL/MariaDB:** create an empty database first, `CREATE DATABASE healthbot CHARACTER SET utf8mb4;`, then put the credentials in `.env`.
  No MySQL yet? Set `DB_ENGINE=sqlite` in `.env` for a quick local demo (and you can skip `mysqlclient` in requirements).
* **Google Places:** enable *Places API (New)* in Google Cloud, create a key, restrict it, and set `GOOGLE_PLACES_API_KEY`.
  Without a key the page still works and offers an "Open in Google Maps" link instead.
* Browser geolocation only works on `https://` or `http://localhost`.
* Python-only experiments (no Django/DB needed): `python scripts/offline_eval.py` or `python scripts/offline_eval.py "una thiyenawa"`.
* Tests: `python manage.py test`  |  Evaluation from the terminal: `python manage.py evaluate`.

## How it maps to your proposal
| Objective | Where |
|---|---|
| Safe guidance prototype, disclaimers on every screen | `templates/triage/base.html` (top bar, footer, mobile emergency bar), `partials/disclaimer.html`, consent checkbox on the form |
| Explainable English + Singlish NLP (cleaning, dictionary, TF-IDF, cosine) | `triage/nlp/preprocess.py`, `triage/nlp/matcher.py`; dictionary in `triage/data/keyword_mappings.json` / admin |
| Emergency red-flag override | `triage/nlp/safety.py`, `triage/nlp/engine.py` (runs before similarity); rules in admin |
| Google Places lookup, one-time geolocation or manual area | `triage/places.py`, `views.api_facilities`, `static/triage/js/facilities.js` |
| Clinician review + accuracy on 40-50 labelled cases | `clinician_reviewed` flags in admin, `LabelledTestCase` (50 cases), `nlp/evaluation.py`, `/evaluation/` |
| Admin manages KB and keyword mappings | Django admin (`triage/admin.py`) |

## How the urgency decision works
1. Clean text, translate Singlish phrases (longest match first; `v/w` and doubled letters are treated as the same, so `kassa/kasa` and `ridenawa/ridenava` both work), normalise synonyms, drop filler words.
2. **Red-flag rules run first.** Any hit forces **HIGH**, regardless of similarity. There is deliberately no negation handling ("no chest pain" still escalates) because a false alarm is safer than a miss.
3. Otherwise TF-IDF (1-2 grams) + cosine similarity against the knowledge base. The top match sets the urgency.
4. Safety tie-breaks: a vague overlap cannot produce HIGH on its own; a LOW result is raised to MODERATE when a close runner-up is more urgent; if nothing scores above the threshold (0.10) the result is a cautious MODERATE with "could not match".
5. The results page shows the translated words, matched terms and similarity bars, so the reasoning is visible to the user.

## Things you must do before the Expo
* **Clinician review.** All medical content (`triage/data/*.json`, or edit in admin) was drafted as general guidance and is marked *not clinician reviewed*. Have your reviewer check every entry and red-flag rule, then tick `clinician_reviewed`. Also confirm the 1990 and 1926 numbers and the Singlish spellings with native speakers.
* **Honest evaluation.** The 50 starter test cases were written alongside the dictionary, so a near-perfect score on them is expected and does not prove real-world accuracy. For your report, write a separate hold-out set (ask classmates or family to describe symptoms in their own words, with the clinician labelling urgency), report accuracy plus **High-urgency recall and under-triage count**, and discuss failures. Tune only on the first set.
* **Tailwind.** The prototype loads Tailwind from the Play CDN so there is no build step. For production, compile it with the Tailwind CLI.
* **Deployment hardening** (if hosted): set `DJANGO_DEBUG=0`, a real `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, HTTPS, and run `collectstatic`.

## Project layout
```
healthbot/            Django project (settings, urls)
triage/
  models.py           KnowledgeEntry, KeywordMapping, RedFlagRule, LabelledTestCase, EvaluationRun
  nlp/                Pure-Python pipeline (no Django): preprocess, safety, matcher, engine, evaluation
  places.py           Google Places API (New) client
  views.py, urls.py   Pages + /api/facilities/
  services.py         Builds the engine from the DB (auto-refreshes after admin edits)
  data/               Seed JSON (generated by scripts/build_seed.py)
  templates/, static/ Tailwind UI + facility finder JS
scripts/              build_seed.py, offline_eval.py
```
