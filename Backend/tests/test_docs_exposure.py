"""Production hygiene: interactive docs and the raw schema stay private."""
from main import app


def test_interactive_docs_and_schema_are_disabled_outside_development(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_openapi_metadata_is_off():
    assert app.docs_url is None
    assert app.redoc_url is None
    assert app.openapi_url is None


def test_admin_only_legacy_routes_stay_out_of_the_schema():
    paths = app.openapi()["paths"]
    assert paths
    assert not any(path.startswith("/legacy") for path in paths)
