from django import template
from desk.labels import user_label

register = template.Library()

@register.filter
def display_user(user):
    return user_label(user)
