from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def t(context, key):
    """{% t "nav.chat" %} -> the string in the visitor's language (English if not translated)."""
    return (context.get("UI") or {}).get(key, key)
