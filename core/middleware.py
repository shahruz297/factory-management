from django.shortcuts import redirect
from django.urls import resolve

# Maps URL name prefixes to section keys
SECTION_URL_MAP = {
    'prikhod': 'prikhod',
    'sklad_syryo': 'sklad_syryo',
    'gotovyy_sklad': 'gotovyy_sklad',
    'optoviki': 'optoviki',
    'sotrudniki': 'sotrudniki',
    'otchet': 'otchet',
    'produkty': 'produkty',
    'roli': 'roli',
    'users': 'users',
}

EXEMPT_PATHS = ['/login/', '/logout/', '/admin/']


class RoleAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Skip for non-authenticated users (handled by views)
        if not request.user.is_authenticated:
            return self.get_response(request)

        # Skip exempt paths
        path = request.path_info
        for exempt in EXEMPT_PATHS:
            if path.startswith(exempt):
                return self.get_response(request)

        # Superusers have full access
        if request.user.is_superuser:
            return self.get_response(request)

        # Determine section from URL name
        try:
            resolved = resolve(path)
            url_name = resolved.url_name or ''
        except Exception:
            return self.get_response(request)

        # Find which section this URL belongs to
        section = None
        for key in SECTION_URL_MAP:
            if url_name.startswith(key) or url_name == key:
                section = SECTION_URL_MAP[key]
                break

        # If section found, check permission
        if section and not request.user.has_section_access(section):
            from django.http import HttpResponseForbidden
            from django.shortcuts import render
            return render(request, '403.html', status=403)

        return self.get_response(request)
