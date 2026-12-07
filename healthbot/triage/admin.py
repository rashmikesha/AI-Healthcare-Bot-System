from django.contrib import admin, messages

from .i18n import english
from .models import (EvaluationRun, KeywordMapping, KnowledgeEntry, KnowledgeEntryTranslation, Language,
                     LabelledTestCase, RedFlagRule, RedFlagRuleTranslation, UiText)
from .services import run_evaluation


class EntryTranslationInline(admin.StackedInline):
    model = KnowledgeEntryTranslation
    extra = 0


class RuleTranslationInline(admin.StackedInline):
    model = RedFlagRuleTranslation
    extra = 0


@admin.register(Language)
class LanguageAdmin(admin.ModelAdmin):
    list_display = ("native_name", "name", "code", "is_active", "sort_order", "ui_progress", "entry_progress")
    list_editable = ("is_active", "sort_order")

    @admin.display(description="Interface strings")
    def ui_progress(self, obj):
        return f"{obj.ui_texts.exclude(text='').count()} / {len(english())}"

    @admin.display(description="Health topics")
    def entry_progress(self, obj):
        return f"{KnowledgeEntryTranslation.objects.filter(language=obj).count()} / {KnowledgeEntry.objects.filter(is_active=True).count()}"


@admin.register(UiText)
class UiTextAdmin(admin.ModelAdmin):
    list_display = ("language", "key", "text")
    list_filter = ("language",)
    search_fields = ("key", "text")


@admin.register(KnowledgeEntry)
class KnowledgeEntryAdmin(admin.ModelAdmin):
    inlines = [EntryTranslationInline]
    list_display = ("title", "urgency", "clinician_reviewed", "is_active", "updated_at")
    list_filter = ("urgency", "clinician_reviewed", "is_active")
    search_fields = ("title", "keywords", "summary")
    actions = ["mark_reviewed", "deactivate"]

    @admin.action(description="Mark selected entries as clinician-reviewed")
    def mark_reviewed(self, request, queryset):
        self.message_user(request, f"{queryset.update(clinician_reviewed=True)} entries marked as reviewed.")

    @admin.action(description="Deactivate selected entries")
    def deactivate(self, request, queryset):
        self.message_user(request, f"{queryset.update(is_active=False)} entries deactivated.")


@admin.register(KeywordMapping)
class KeywordMappingAdmin(admin.ModelAdmin):
    list_display = ("term", "english", "kind", "language", "is_active")
    list_filter = ("kind", "language", "is_active")
    search_fields = ("term", "english")
    list_editable = ("english", "is_active")


@admin.register(RedFlagRule)
class RedFlagRuleAdmin(admin.ModelAdmin):
    inlines = [RuleTranslationInline]
    list_display = ("name", "clinician_reviewed", "is_active", "updated_at")
    list_filter = ("clinician_reviewed", "is_active")
    search_fields = ("name", "patterns")


@admin.register(LabelledTestCase)
class LabelledTestCaseAdmin(admin.ModelAdmin):
    list_display = ("query_text", "expected_urgency", "expected_topic")
    list_filter = ("expected_urgency",)
    search_fields = ("query_text",)
    actions = ["run_eval"]

    @admin.action(description="Run accuracy evaluation on ALL test cases")
    def run_eval(self, request, queryset):
        run = run_evaluation()
        self.message_user(request, f"Accuracy {run.accuracy:.1%} on {run.total} cases. See the Evaluation page.",
                          level=messages.SUCCESS)


@admin.register(EvaluationRun)
class EvaluationRunAdmin(admin.ModelAdmin):
    list_display = ("created_at", "total", "correct", "accuracy", "high_recall")
    readonly_fields = ("created_at", "total", "correct", "accuracy", "high_recall", "report")

    def has_add_permission(self, request):
        return False
