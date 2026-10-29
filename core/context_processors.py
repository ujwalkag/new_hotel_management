# -*- coding: utf-8 -*-
"""
Global template context — injects hotel settings, language, and auth info.
"""
from .models import HotelSettings
from django.conf import settings


def language_for_request(request):
    for language in (
        request.session.get('app_language'),
        request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME),
        HotelSettings.get('default_language', settings.LANGUAGE_CODE),
    ):
        if language in ('hi', 'en'):
            return language
    return settings.LANGUAGE_CODE


def global_context(request):
    lang = language_for_request(request)
    hotel_name = HotelSettings.get('hotel_name', 'Hotel Restaurant')
    
    return {
        'current_language': lang,
        'hotel_name': hotel_name,
        'hotel_name_hi': HotelSettings.get('hotel_name_hi', '') or hotel_name,
        'is_authenticated': request.session.get('is_authenticated', False),
        'is_admin': request.session.get('is_admin', False),
        'user_role': request.session.get('user_role', ''),
    }
