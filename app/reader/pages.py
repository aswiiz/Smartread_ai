"""HTML pages. Data goes through the JSON API; these views only render templates."""
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def home(request):
    return render(request, "home.html")


@ensure_csrf_cookie
def upload(request):
    return render(request, "reader/upload.html")


@ensure_csrf_cookie
def text(request):
    return render(request, "reader/text.html")


@ensure_csrf_cookie
def settings_page(request):
    return render(request, "reader/settings.html")


def about(request):
    return render(request, "reader/about.html")


def faq(request):
    return render(request, "reader/faq.html")
