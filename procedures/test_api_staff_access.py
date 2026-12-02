from types import SimpleNamespace
from unittest.mock import patch

import pytest

from django.contrib.auth.models import AnonymousUser
from django.http import Http404
from django.test import RequestFactory

from procedures.api_views import procedure_timeline
from protocols.views import protocol_list


def make_user(identity):
    if identity == "anonymous":
        return AnonymousUser()

    if identity == "no_profile":
        return SimpleNamespace(
            is_authenticated=True,
            staff_profile=None,
        )

    return SimpleNamespace(
        is_authenticated=True,
        staff_profile=SimpleNamespace(role=identity),
    )


@pytest.mark.parametrize(
    "identity, expected",
    [
        ("anonymous", 401),
        ("no_profile", 403),
        ("patient", 403),
    ],
)
@pytest.mark.parametrize(
    "operation",
    [
        "timeline",
        "protocol_get",
        "protocol_post",
        "protocol_delete",
    ],
)
def test_unauthorized_api_access(
    identity, expected, operation
):
    factory = RequestFactory()

    if operation == "timeline":
        request = factory.get(
            "/api/procedures/999999/timeline/"
        )
        request.user = make_user(identity)

        with patch(
            "procedures.api_views.get_object_or_404"
        ) as lookup:
            response = procedure_timeline(
                request, 999999
            )
            lookup.assert_not_called()

    else:
        method = operation.removeprefix("protocol_")

        request = getattr(factory, method)(
            "/api/protocols/"
        )
        request.user = make_user(identity)

        response = protocol_list(request)

    assert response.status_code == expected


@pytest.mark.parametrize(
    "role", ["clinic_staff", "doctor"]
)
def test_authorized_staff_can_access_protocol_list(role):
    request = RequestFactory().get("/api/protocols/")
    request.user = make_user(role)

    with patch(
        "protocols.views.PrepProtocol.objects.prefetch_related"
    ) as records:
        records.return_value.order_by.return_value = []

        response = protocol_list(request)

    assert response.status_code == 200


@pytest.mark.parametrize(
    "role", ["clinic_staff", "doctor"]
)
def test_authorized_staff_can_reach_timeline_lookup(role):
    request = RequestFactory().get(
        "/api/procedures/999999/timeline/"
    )
    request.user = make_user(role)

    with patch(
        "procedures.api_views.get_object_or_404",
        side_effect=Http404,
    ) as lookup:
        with pytest.raises(Http404):
            procedure_timeline(request, 999999)

        lookup.assert_called_once()


@pytest.mark.parametrize(
    "role", ["clinic_staff", "doctor"]
)
def test_authorized_staff_can_reach_protocol_validation(role):
    request = RequestFactory().post(
        "/api/protocols/",
        data="{}",
        content_type="application/json",
    )
    request.user = make_user(role)

    response = protocol_list(request)

    assert response.status_code == 400


@pytest.mark.parametrize(
    "identity, expected",
    [
        ("anonymous", 401),
        ("no_profile", 403),
        ("patient", 403),
    ],
)
@pytest.mark.parametrize(
    "operation",
    [
        "patient_get",
        "patient_post",
        "procedure_post",
        "procedure_create",
    ],
)
def test_additional_unauthorized_api_access(
    identity, expected, operation
):
    from patients.api_views import patients_list
    from procedures.api_views import (
        procedures_list,
        create_procedure,
    )

    factory = RequestFactory()

    operations = {
        "patient_get": (
            factory.get("/api/patients/"),
            patients_list,
        ),
        "patient_post": (
            factory.post("/api/patients/"),
            patients_list,
        ),
        "procedure_post": (
            factory.post("/api/procedures/"),
            procedures_list,
        ),
        "procedure_create": (
            factory.post("/api/procedures/"),
            create_procedure,
        ),
    }

    request, view = operations[operation]
    request.user = make_user(identity)

    response = view(request)

    assert response.status_code == expected
