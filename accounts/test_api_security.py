import pytest

from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpRequest
from django.middleware.csrf import get_token
from django.test import Client

from accounts.models import UserSettings


def create_user(username, role=None):
    User = get_user_model()

    user = User.objects.create_user(
        username=username,
        password="synthetic-test-password",
    )

    if role is not None:
        StaffProfile = User._meta.get_field(
            "staff_profile"
        ).related_model

        StaffProfile.objects.update_or_create(
            user=user,
            defaults={"role": role},
        )

    return user


@pytest.mark.django_db
@pytest.mark.parametrize("authenticated", [False, True])
@pytest.mark.parametrize("method", ["get", "put"])
@pytest.mark.parametrize(
    "url",
    ["/api/settings/", "/api/doctor-profile/"],
)
def test_account_api_requires_staff(
    authenticated, method, url
):
    client = Client()

    if authenticated:
        client.force_login(
            create_user("nonstaff-account")
        )

    if method == "put":
        response = client.put(
            url,
            data="{}",
            content_type="application/json",
        )
    else:
        response = client.get(url)

    assert response.status_code == (
        403 if authenticated else 401
    )


@pytest.mark.django_db
def test_settings_are_isolated_between_staff_accounts():
    first = create_user("first-staff", "doctor")
    second = create_user("second-staff", "clinic_staff")

    UserSettings.objects.update_or_create(
        user=first,
        defaults={
            "refresh_interval": 10,
            "retry_attempts": 1,
        },
    )

    UserSettings.objects.update_or_create(
        user=second,
        defaults={
            "refresh_interval": 30,
            "retry_attempts": 2,
        },
    )

    client = Client()
    client.force_login(second)

    response = client.get("/api/settings/")

    assert response.status_code == 200
    assert response.json()["refresh_interval"] == 30

    response = client.put(
        "/api/settings/",
        data='{"refresh_interval":60}',
        content_type="application/json",
    )

    assert response.status_code == 200

    assert UserSettings.objects.get(
        user=first
    ).refresh_interval == 10

    assert UserSettings.objects.get(
        user=second
    ).refresh_interval == 60


@pytest.mark.django_db
@pytest.mark.parametrize("authenticated", [False, True])
def test_reminder_confirmation_rejects_nonstaff(authenticated):
    client = Client()

    if authenticated:
        client.force_login(
            create_user("nonstaff-reminder")
        )

    response = client.post(
        "/api/reminders/synthetic-invalid-token/confirm/"
    )

    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["clinic_staff", "doctor"])
def test_reminder_confirmation_requires_csrf(role):
    client = Client(enforce_csrf_checks=True)

    client.force_login(
        create_user("reminder-staff", role)
    )

    url = "/api/reminders/synthetic-invalid-token/confirm/"

    response = client.post(
        url,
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
        secure=True,
        HTTP_REFERER="https://testserver/",
        HTTP_X_CSRFTOKEN=token,
    )

    # Authorized request reaches the token lookup.
    assert response.status_code == 404
