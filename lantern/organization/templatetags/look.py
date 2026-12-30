"""Small pieces of the visual identity, used by the pages of every module."""

from typing import Any

from django import template
from django.template import Context
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.safestring import SafeString

register = template.Library()
AVATAR_COLOURS = 5


@register.simple_tag
def icon(name: str) -> SafeString:
    """Decoration only: the text beside it says the same."""
    return format_html(
        '<svg class="icon" aria-hidden="true"><use href="{}#{}"/></svg>',
        static("vendor/icons.svg"),
        name,
    )


@register.simple_tag(takes_context=True)
def nav_link(context: Context, page: str, text: str, picture: str) -> SafeString:
    address = reverse(page)
    here = context["request"].path.startswith(address)
    current = SafeString(' aria-current="page"') if here else ""
    return format_html('<a href="{}"{}>{}{}</a>', address, current, icon(picture), text)


@register.simple_tag
def avatar(person: Any) -> SafeString:
    """The initials in a circle. Its colour says nothing: it only helps the eye."""
    words = str(person).split()
    initials = "".join(word[0] for word in (words[:1] + words[1:][-1:])).upper()
    colour = (person.pk or 0) % AVATAR_COLOURS
    return format_html(
        '<span class="avatar colour-{}" aria-hidden="true">{}</span>', colour, initials
    )


@register.simple_tag
def greeting() -> str:
    hour = timezone.localtime().hour
    if 5 <= hour < 12:
        return "Good morning"
    return "Good afternoon" if 12 <= hour < 18 else "Good evening"
