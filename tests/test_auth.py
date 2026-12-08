"""Phase 9/10 Authentication & Authorization tests."""

from tests.conftest import extract_csrf


def test_unauthorized_redirects_to_login(client):
    for path in ["/dashboard/", "/transactions/", "/trackers/", "/budgets/", "/reports/", "/settings/"]:
        res = client.get(path, follow_redirects=False)
        assert res.status_code == 302
        assert "/auth/login" in res.headers["Location"]


def test_valid_and_invalid_login_and_logout(client):
    res = client.get("/auth/login")
    token = extract_csrf(res.data)

    # Invalid password
    bad = client.post(
        "/auth/login",
        data={"username": "testuser", "password": "WrongPassword1", "csrf_token": token},
        follow_redirects=True,
    )
    assert b"Invalid username or password" in bad.data

    # Valid login
    good = client.post(
        "/auth/login",
        data={"username": "testuser", "password": "StrongPass123!", "csrf_token": token},
        follow_redirects=True,
    )
    assert good.status_code == 200
    assert b"Financial Dashboard" in good.data

    # Logout
    dash_token = extract_csrf(good.data)
    out = client.post("/auth/logout", data={"csrf_token": dash_token}, follow_redirects=True)
    assert b"signed out" in out.data

    # Protected route blocked again
    after = client.get("/dashboard/", follow_redirects=False)
    assert after.status_code == 302


def test_password_change_flow(auth_client):
    res = auth_client.get("/settings/")
    token = extract_csrf(res.data)
    upd = auth_client.post(
        "/auth/change-password",
        data={
            "csrf_token": token,
            "current_password": "StrongPass123!",
            "new_password": "NewSecurePass99!",
            "confirm_password": "NewSecurePass99!",
        },
        follow_redirects=True,
    )
    assert b"Password updated successfully" in upd.data
