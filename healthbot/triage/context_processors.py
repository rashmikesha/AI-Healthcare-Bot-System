from django.conf import settings

from .i18n import active_languages, get_lang_code, strings_for


def site(request):
    code = get_lang_code(request)
    langs = active_languages()
    current = next((l for l in langs if l.code == code), None)
    return {
        "EMERGENCY_NUMBER": settings.EMERGENCY_NUMBER, "HELPLINE": settings.MENTAL_HEALTH_HELPLINE,
        "LANG": code, "LANG_DIR": "rtl" if current and current.is_rtl else "ltr",
        "LANGUAGES": langs, "UI": strings_for(code),
    }
