import pytest

from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpRequest
from django.middleware.csrf import get_token
from django.test import Client
from django.urls import reverse


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["clinic_staff", "doctor"])
@pytest.mark.parametrize(
    "url",
    [
        "/api/patients/",
        "/api/procedures/",
        "/api/protocols/",
    ],
)
def test_staff_write_api_requires_csrf(role, url):
    User = get_user_model()

    user = User.objects.create_user(
        username="csrf-test-staff",
        password="synthetic-test-password",
    )

    StaffProfile = User._meta.get_field(
        "staff_profile"
    ).related_model

    StaffProfile.objects.update_or_create(
        user=user,
        defaults={
            "role": role,
            "phone_number": "0000000000",
        },
    )

    client = Client(enforce_csrf_checks=True)
    client.force_login(user)

    response = client.post(
        url,
        data="{}",
        content_type="application/json",
        secure=True,
        HTTP_REFERER="https://testserver/",
    )

    assert response.status_code == 403

    token_request = HttpRequest()
    token = get_token(token_request)

    client.cookies[settings.CSRF_COOKIE_NAME] = (
        token_request.META["CSRF_COOKIE"]
    )

    response = client.post(
        url,
        data="{}",
        content_type="application/json",
        secure=True,
        HTTP_REFERER="https://testserver/",
        HTTP_X_CSRFTOKEN=token,
    )

    # Valid CSRF must reach normal payload validation.
    assert response.status_code == 400


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["clinic_staff", "doctor"])
def test_public_registration_cannot_grant_staff_role(role):
    User = get_user_model()

    StaffProfile = User._meta.get_field(
        "staff_profile"
    ).related_model

    before_users = User.objects.count()
    before_profiles = StaffProfile.objects.count()

    client = Client()

    response = client.post(
        reverse("register"),
        data={
            "name": "Synthetic Test User",
            "email": "registration-test@example.invalid",
            "phone_number": "0000000000",
            "role": role,
            "specialty": "Radiology",
            "password": "synthetic-test-password",
            "confirm_password": "synthetic-test-password",
        },
    )

    assert response.status_code == 403
    assert User.objects.count() == before_users
    assert StaffProfile.objects.count() == before_profiles


@pytest.mark.django_db
def test_public_registration_page_redirects_to_login():
    response = Client().get(reverse("register"))

    assert response.status_code == 302
    assert response.url == reverse("login")
