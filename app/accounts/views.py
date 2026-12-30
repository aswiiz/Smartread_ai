from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from .models import UserPreference


@require_http_methods(["GET", "POST"])
def register(request):
    form = UserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        UserPreference.objects.create(user=user)
        login(request, user)
        return redirect("dashboard")
    return render(request, "accounts/register.html", {"form": form})
