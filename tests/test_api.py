def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"

def test_restaurants_are_seeded(client):
    response = client.get("/api/restaurants")
    assert response.status_code == 200
    assert len(response.json()) >= 5

def test_menu_endpoint(client):
    response = client.get("/api/restaurants/1/menu")
    assert response.status_code == 200
    assert any(item["name"] == "Butter Chicken Bowl" for item in response.json())

def test_order_create_and_read(client):
    created = client.post("/api/orders", json={"customer_name":"Asha","phone":"9876543210","address":"12 Garden Road, Nashik","items":[{"item_id":1,"quantity":2}]})
    assert created.status_code == 201
    body = created.json()
    assert body["total"] == 578
    order = client.get(f"/api/orders/{body['order_id']}")
    assert order.status_code == 200
    assert order.json()["items"][0]["quantity"] == 2

def test_rejects_invalid_phone(client):
    response = client.post("/api/orders", json={"customer_name":"Asha","phone":"123","address":"12 Garden Road","items":[{"item_id":1,"quantity":1}]})
    assert response.status_code == 422

def test_rejects_unknown_menu_item(client):
    response = client.post("/api/orders", json={"customer_name":"Asha","phone":"9876543210","address":"12 Garden Road","items":[{"item_id":9999,"quantity":1}]})
    assert response.status_code == 422

def test_order_status_update(client):
    created = client.post("/api/orders", json={"customer_name":"Asha","phone":"9876543210","address":"12 Garden Road","items":[{"item_id":1,"quantity":1}]})
    order_id = created.json()["order_id"]
    response = client.patch(f"/api/orders/{order_id}/status?status=Preparing")
    assert response.status_code == 200
    assert response.json()["status"] == "Preparing"

def test_home_page_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Good food" in response.text
