
import pytest
import app as kasir_app


@pytest.fixture
def client(tmp_path):
    kasir_app.DATABASE = str(tmp_path / "test.db")
    kasir_app.app.config["TESTING"] = True
    kasir_app.app.config["SECRET_KEY"] = "test-secret"

    kasir_app.init_db()

    with kasir_app.app.test_client() as client:
        yield client


def login(client, username, password):
    return client.post(
        "/login",
        data={
            "username": username,
            "password": password
        },
        follow_redirects=True
    )


def test_login_admin(client):
    response = login(client, "admin", "admin123")
    assert response.status_code == 200
    assert b"admin" in response.data


def test_login_kasir(client):
    response = login(client, "kasir", "kasir123")
    assert response.status_code == 200
    assert b"kasir" in response.data


def test_login_salah(client):
    response = client.post(
        "/login",
        data={
            "username": "admin",
            "password": "salah"
        }
    )
    assert b"Username atau password salah!" in response.data


def test_kasir_tidak_bisa_tambah_menu(client):
    login(client, "kasir", "kasir123")

    response = client.post(
        "/product",
        data={"name": "Sate Ayam", "price": 20000},
        follow_redirects=True
    )

    assert b"Akses ditolak" in response.data


def test_kasir_tidak_bisa_hapus_menu(client):
    login(client, "kasir", "kasir123")

    response = client.post(
        "/delete/1",
        follow_redirects=True
    )

    assert b"Akses ditolak" in response.data


def test_admin_bisa_tambah_menu(client):
    login(client, "admin", "admin123")

    response = client.post(
        "/product",
        data={"name": "Sate Ayam", "price": 20000},
        follow_redirects=True
    )

    assert b"Sate Ayam" in response.data


def test_admin_bisa_melihat_riwayat(client):
    login(client, "admin", "admin123")

    response = client.get("/history")

    assert response.status_code == 200
    assert b"Riwayat Transaksi" in response.data
