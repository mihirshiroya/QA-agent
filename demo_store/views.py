from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import path


def store(request: HttpRequest) -> HttpResponse:
    flags = settings.VARIANTS
    state = request.session
    item = request.POST.get("action")
    qty = int(state.get("qty", 0))
    message = ""
    if item == "login":
        if (request.POST.get("user"), request.POST.get("code")) in {
            ("alice", "demo-a"),
            ("bob", "demo-b"),
        }:
            state["user"] = request.POST["user"]
        else:
            message = "Invalid sign-in"
    if item == "add":
        qty += 1
    elif item == "update":
        n = request.POST.get("qty", "")
        if n.isascii() and n.isdecimal() and len(n) <= 2 and int(n) > 0:
            qty = int(n)
        else:
            message = "Enter 1 to 99"
    elif item == "remove" and "removal" not in flags:
        qty = 0
    elif item == "checkout" and qty:
        if not request.POST.get("address", "").strip() and "validation" not in flags:
            message = "Address required"
        else:
            message = "Order confirmed"
            qty = 0
    if item:
        state["qty"] = qty
        state["notice"] = message
        state["fresh"] = True
        return redirect("/cart/" if item != "login" else "/")
    if request.path == "/cart/" and not state.pop("fresh", False) and "lost" in flags:
        qty = state["qty"] = 0
    return render(
        request,
        "index.html",
        dict(
            build=settings.BUILD,
            user=state.get("user"),
            notice=state.pop("notice", ""),
            qty=qty,
            total=qty * (6 if "total" in flags else 5),
            cart=request.path == "/cart/",
            pen="filters" in flags or request.GET.get("category") != "paper",
            width=36 if "clip" in flags else 160,
            offset=24 if "price" in flags else 0,
        ),
    )


urlpatterns = [path("", store), path("cart/", store)]
