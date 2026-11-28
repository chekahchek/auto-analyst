from app.main import app


def test_openapi_includes_brief_api_documentation():
    schema = app.openapi()

    assert schema["info"]["title"] == "Auto Analyst API"
    assert "/sessions" in schema["paths"]
    sessions_operation = schema["paths"]["/sessions"]["get"]
    assert sessions_operation["summary"] == "List sessions"
    assert "most recently active" in sessions_operation["description"]
    assert "/sessions/{session_id}" in schema["paths"]
    detail_properties = schema["components"]["schemas"]["SessionDetailResponse"][
        "properties"
    ]
    assert "has_dashboard" in detail_properties
    dashboard_operation = schema["paths"]["/sessions/{session_id}/dashboard"]["get"]
    assert dashboard_operation["summary"] == "Get a session dashboard"
    dashboard_schema = dashboard_operation["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    assert dashboard_schema["type"] == "object"
