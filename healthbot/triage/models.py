from django.conf import settings
from django.db import models


class Urgency(models.TextChoices):
    LOW = "LOW", "Low"
    MODERATE = "MODERATE", "Moderate"
    HIGH = "HIGH", "High"


class KnowledgeEntry(models.Model):
    """One curated guidance topic (adapted from public health resources such as WHO fact sheets)."""
    title = models.CharField(max_length=150, unique=True)
    urgency = models.CharField(max_length=10, choices=Urgency.choices, db_index=True)
    keywords = models.TextField(help_text="Comma-separated symptom phrases used for TF-IDF matching (English).")
    summary = models.TextField(help_text="Plain-language general information. No diagnosis.")
    guidance = models.TextField(help_text="General self-care / what to do now. Never name medicines or doses.")
    seek_care = models.TextField(help_text="When to see a doctor or go to hospital.")
    level_explanation = models.TextField(blank=True, default="", help_text="Why this urgency level fits THIS condition. "
                                         "Shown in the coloured band instead of a generic sentence.")
    source_note = models.CharField(max_length=255, blank=True,
                                   default="Adapted from general public health information (e.g. WHO fact sheets).")
    clinician_reviewed = models.BooleanField(default=False, help_text="Tick once a clinician has verified this entry.")
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["urgency", "title"]
        verbose_name_plural = "knowledge entries"

    def __str__(self):
        return f"{self.title} [{self.urgency}]"


class KeywordMapping(models.Model):
    """Singlish -> English symptom term (or English synonym normalisation)."""
    KIND = [("singlish", "Singlish term (romanised Sinhala)"), ("native", "Native-script term (Sinhala, Tamil, ...)"),
            ("synonym", "English synonym")]
    term = models.CharField(max_length=100, unique=True, help_text="e.g. oluwa ridenawa")
    english = models.CharField(max_length=100, help_text="e.g. headache")
    kind = models.CharField(max_length=10, choices=KIND, default="singlish")
    language = models.CharField(max_length=10, blank=True, default="", help_text="Optional language code, e.g. si, ta.")
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["kind", "term"]

    def __str__(self):
        return f"{self.term} -> {self.english}"


class RedFlagRule(models.Model):
    """Emergency rule. If any pattern matches, urgency is forced to HIGH regardless of similarity."""
    name = models.CharField(max_length=100, unique=True)
    patterns = models.TextField(help_text="One pattern per line. Use & to require several terms close together, "
                                          "e.g. fever&stiff neck. Singlish and synonyms are understood.")
    message = models.TextField(help_text="Shown to the user, e.g. 'Call 1990 or go to the nearest emergency unit.'")
    topic = models.ForeignKey(KnowledgeEntry, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                              help_text="Health topic explained to the patient when this rule fires.")
    clinician_reviewed = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class LabelledTestCase(models.Model):
    """Labelled symptom case used for accuracy evaluation (target: 40-50 cases)."""
    query_text = models.CharField(max_length=300)
    expected_urgency = models.CharField(max_length=10, choices=Urgency.choices)
    expected_topic = models.CharField(max_length=150, blank=True, help_text="Optional: expected knowledge entry title.")
    notes = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"{self.query_text[:60]} -> {self.expected_urgency}"


class EvaluationRun(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    total = models.PositiveIntegerField()
    correct = models.PositiveIntegerField()
    accuracy = models.FloatField()
    high_recall = models.FloatField(null=True, blank=True)
    report = models.JSONField()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} - {self.accuracy:.1%}"


class Language(models.Model):
    """A language the site can be shown in. Add a row (or import a language pack) to add a language."""
    code = models.SlugField(max_length=10, unique=True, help_text="Short code, e.g. en, si, ta, hi")
    name = models.CharField(max_length=100, help_text="English name, e.g. Sinhala")
    native_name = models.CharField(max_length=100, help_text="Name in its own script, shown in the menu, e.g. සිංහල")
    is_rtl = models.BooleanField(default=False, help_text="Right-to-left script (Arabic, Urdu, ...)")
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=10)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return f"{self.native_name} ({self.code})"


class UiText(models.Model):
    """Translation of one interface string (keys are listed in triage/data/ui_en.json)."""
    language = models.ForeignKey(Language, on_delete=models.CASCADE, related_name="ui_texts")
    key = models.CharField(max_length=80, db_index=True)
    text = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("language", "key")
        ordering = ["language", "key"]

    def __str__(self):
        return f"{self.language.code}:{self.key}"


class KnowledgeEntryTranslation(models.Model):
    entry = models.ForeignKey(KnowledgeEntry, on_delete=models.CASCADE, related_name="translations")
    language = models.ForeignKey(Language, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    summary = models.TextField()
    guidance = models.TextField()
    seek_care = models.TextField()
    level_explanation = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("entry", "language")

    def __str__(self):
        return f"{self.entry.title} [{self.language.code}]"


class RedFlagRuleTranslation(models.Model):
    rule = models.ForeignKey(RedFlagRule, on_delete=models.CASCADE, related_name="translations")
    language = models.ForeignKey(Language, on_delete=models.CASCADE)
    message = models.TextField()

    class Meta:
        unique_together = ("rule", "language")

    def __str__(self):
        return f"{self.rule.name} [{self.language.code}]"

class TriageHistory(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="triage_histories")
    query_text = models.TextField()
    matched_topic = models.CharField(max_length=150, blank=True, default="")
    urgency = models.CharField(max_length=10, choices=Urgency.choices, default=Urgency.LOW)
    language_code = models.CharField(max_length=10, default="en")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} - {self.matched_topic or self.query_text[:30]}"