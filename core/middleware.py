"""
PIN-based authentication middleware for Hotel Management System.

Two roles:
- Admin: full access (menu CRUD, GST CRUD, bill edit/delete, settings, PIN management)
- Staff: billing, order taking, kitchen display, bill history (view only)
- Kitchen Display: no auth needed (public URL for TV screens)
"""
from django.shortcuts import redirect
from django.urls import reverse
from django.http import JsonResponse
from django.utils.translation import gettext
import re


# URLs that don't require login
PUBLIC_URLS = [
    '/auth/login/',
    '/kitchen/display/',   # Kitchen TV display is open access
    '/api/orders/',         # Kitchen display polls this
    '/jsi18n/',
    '/api/set-language/',
]


class DesktopLanguageMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.utils.translation import override
        from .context_processors import language_for_request
        language = language_for_request(request)
        request.LANGUAGE_CODE = language
        with override(language):
            response = self.get_response(request)
        response.headers.setdefault('Content-Language', language)
        return response

# URLs that require admin role
ADMIN_URLS = [
    '/manage/',
    '/api/menu/category/',
    '/api/menu/item/',
    '/api/gst/',
    '/api/settings/',
    '/billing/edit/',
    '/billing/delete/',
    '/auth/change-pin/',
    '/rooms/types/',
    '/party/halls/',
    '/party/accessories/',
]


class PinAuthMiddleware:
    """Check session for authenticated user and enforce role-based access."""
    
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        path = request.path
        
        # Allow static files
        if path.startswith('/static/'):
            return self.get_response(request)
        
        # Allow public URLs (kitchen display, login)
        for public in PUBLIC_URLS:
            if path.startswith(public):
                return self.get_response(request)
        
        # Check if user is authenticated
        if not request.session.get('is_authenticated'):
            if path.startswith('/api/'):
                return JsonResponse({'success': False, 'error': gettext('Please sign in again.')}, status=401)
            return redirect('/auth/login/')
        
        # Check admin-only URLs
        is_admin = request.session.get('is_admin', False)
        protected_api = re.fullmatch(r'/api/bill/\d+/(update|delete)/', path)
        managed_api = (
            request.method != 'GET'
            and path.startswith(('/api/room-types/', '/api/rooms/', '/api/halls/', '/api/accessories/'))
        )
        if not is_admin and (protected_api or managed_api):
            return JsonResponse({'success': False, 'error': gettext('Admin access required')}, status=403)
        for admin_url in ADMIN_URLS:
            if path.startswith(admin_url):
                if not is_admin:
                    if path.startswith('/api/'):
                        return JsonResponse({
                            'success': False,
                            'error': gettext('Admin access required')
                        }, status=403)
                    return redirect('/')
        
        # Inject role info into request for templates
        request.is_admin = is_admin
        request.user_role = 'admin' if is_admin else 'staff'
        
        return self.get_response(request)
