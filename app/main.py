import json
import logging
import os
import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from prometheus_fastapi_instrumentator import Instrumentator
from prometheus_client import Counter, Gauge

from .database import get_connection, init_db

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("quickbite")
BASE_DIR = Path(__file__).resolve().parent
ORDERS_CREATED = Counter("quickbite_orders_created_total", "Number of successfully created orders")
ACTIVE_MENU_ITEMS = Gauge("quickbite_menu_items", "Number of available menu items")

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with get_connection() as db:
        ACTIVE_MENU_ITEMS.set(db.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0])
    yield

app = FastAPI(title="QuickBite API", version=os.getenv("APP_VERSION", "1.0.0"), lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

class OrderLine(BaseModel):
    item_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=20)

class CreateOrder(BaseModel):
    customer_name: str = Field(min_length=2, max_length=80)
    phone: str = Field(min_length=10, max_length=15)
    address: str = Field(min_length=8, max_length=300)
    items: list[OrderLine] = Field(min_length=1, max_length=30)

@app.get("/", response_class=HTMLResponse)
def home(request: Request, q: str = "", cuisine: str = "All"):
    with get_connection() as db:
        sql = "SELECT * FROM restaurants WHERE (name LIKE ? OR cuisine LIKE ?)"
        params = [f"%{q}%", f"%{q}%"]
        if cuisine != "All":
            sql += " AND cuisine LIKE ?"
            params.append(f"%{cuisine}%")
        restaurants = db.execute(sql + " ORDER BY featured DESC, rating DESC", params).fetchall()
    return templates.TemplateResponse(request, "index.html", {"restaurants": restaurants, "q": q, "cuisine": cuisine})

@app.get("/restaurant/{restaurant_id}", response_class=HTMLResponse)
def restaurant_page(request: Request, restaurant_id: int):
    with get_connection() as db:
        restaurant = db.execute("SELECT * FROM restaurants WHERE id=?", (restaurant_id,)).fetchone()
        if not restaurant:
            raise HTTPException(404, "Restaurant not found")
        items = db.execute("SELECT * FROM menu_items WHERE restaurant_id=? ORDER BY popular DESC, id", (restaurant_id,)).fetchall()
    return templates.TemplateResponse(request, "restaurant.html", {"restaurant": restaurant, "items": items})

@app.get("/orders/{order_id}", response_class=HTMLResponse)
def order_page(request: Request, order_id: int):
    with get_connection() as db:
        order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        raise HTTPException(404, "Order not found")
    return templates.TemplateResponse(request, "order.html", {"order": order, "items": json.loads(order["items_json"])})

@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request):
    with get_connection() as db:
        orders = [dict(row) for row in db.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 50").fetchall()]
        for order in orders:
            order["items_count"] = sum(item.get("quantity", 0) for item in json.loads(order["items_json"]))
        total = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        revenue = db.execute("SELECT COALESCE(SUM(total),0) FROM orders").fetchone()[0]
    return templates.TemplateResponse(request, "admin.html", {"orders": orders, "total": total, "revenue": revenue})

@app.get("/api/health")
def health():
    try:
        with get_connection() as db:
            db.execute("SELECT 1")
        return {"status": "ok", "database": "connected", "version": app.version}
    except sqlite3.Error:
        raise HTTPException(503, "Database unavailable")

@app.get("/api/restaurants")
def list_restaurants(q: str = ""):
    with get_connection() as db:
        rows = db.execute("SELECT * FROM restaurants WHERE name LIKE ? OR cuisine LIKE ? ORDER BY rating DESC", (f"%{q}%", f"%{q}%")).fetchall()
    return [dict(r) for r in rows]

@app.get("/api/restaurants/{restaurant_id}/menu")
def restaurant_menu(restaurant_id: int):
    with get_connection() as db:
        rows = db.execute("SELECT * FROM menu_items WHERE restaurant_id=?", (restaurant_id,)).fetchall()
    return [dict(r) for r in rows]

@app.post("/api/orders", status_code=201)
def create_order(payload: CreateOrder):
    phone = re.sub(r"[\s+()-]", "", payload.phone)
    if not phone.isdigit() or not 10 <= len(phone) <= 13:
        raise HTTPException(422, "Enter a valid phone number")
    ids = [line.item_id for line in payload.items]
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "Duplicate cart items are not allowed")
    with get_connection() as db:
        rows = db.execute(
            "SELECT m.*, r.name AS restaurant_name FROM menu_items m JOIN restaurants r ON r.id=m.restaurant_id "
            "WHERE m.id IN (SELECT value FROM json_each(?))",
            (json.dumps(ids),),
        ).fetchall()
        by_id = {r["id"]: r for r in rows}
        if len(by_id) != len(ids):
            raise HTTPException(422, "One or more menu items no longer exist")
        order_items, total = [], 0
        for line in payload.items:
            item = by_id[line.item_id]
            subtotal = item["price"] * line.quantity
            total += subtotal
            order_items.append({"item_id": line.item_id, "name": item["name"], "restaurant": item["restaurant_name"], "quantity": line.quantity, "price": item["price"], "subtotal": subtotal})
        cur = db.execute("INSERT INTO orders(customer_name,phone,address,items_json,total) VALUES(?,?,?,?,?)", (payload.customer_name.strip(), phone, payload.address.strip(), json.dumps(order_items), total))
        order_id = cur.lastrowid
    ORDERS_CREATED.inc()
    log.info("Order created id=%s total=%s", order_id, total)
    return {"order_id": order_id, "total": total, "status": "Received", "tracking_url": f"/orders/{order_id}"}

@app.get("/api/orders/{order_id}")
def get_order(order_id: int):
    with get_connection() as db:
        row = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Order not found")
    result = dict(row)
    result["items"] = json.loads(result.pop("items_json"))
    result.pop("phone", None)
    result.pop("address", None)
    return result

@app.patch("/api/orders/{order_id}/status")
def update_order_status(order_id: int, status: str):
    allowed = {"Received", "Preparing", "Out for delivery", "Delivered", "Cancelled"}
    if status not in allowed:
        raise HTTPException(422, "Invalid order status")
    with get_connection() as db:
        cur = db.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Order not found")
    return {"order_id": order_id, "status": status}
