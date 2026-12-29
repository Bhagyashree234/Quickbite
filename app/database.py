import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

# Containers set DATABASE_PATH=/data/quickbite.db; local runs default to <project>/data.
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "quickbite.db"
DB_PATH = os.getenv("DATABASE_PATH", str(DEFAULT_DB_PATH))

@contextmanager
def get_connection():
    """Yield a connection; commit on success, roll back on error, always close."""
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        with conn:  # sqlite3's own context manager commits/rolls back but does not close
            yield conn
    finally:
        conn.close()

def init_db():
    with get_connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS restaurants (
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, cuisine TEXT NOT NULL,
          rating REAL NOT NULL, delivery_mins INTEGER NOT NULL, price_for_two INTEGER NOT NULL,
          image TEXT NOT NULL, featured INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS menu_items (
          id INTEGER PRIMARY KEY, restaurant_id INTEGER NOT NULL REFERENCES restaurants(id),
          name TEXT NOT NULL, description TEXT NOT NULL, price INTEGER NOT NULL,
          category TEXT NOT NULL, vegetarian INTEGER NOT NULL DEFAULT 0, popular INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS orders (
          id INTEGER PRIMARY KEY AUTOINCREMENT, customer_name TEXT NOT NULL,
          phone TEXT NOT NULL, address TEXT NOT NULL, items_json TEXT NOT NULL,
          total INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Received',
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)
        if db.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0] == 0:
            restaurants = [
             (1,'The Bombay Canteen','Indian • Modern',4.8,25,450,'https://images.unsplash.com/photo-1546833999-b9f581a1996d?w=900',1),
             (2,'Napoli Pizza Co.','Italian • Pizza',4.6,30,500,'https://images.unsplash.com/photo- pizza-?w=900'.replace('photo- pizza-','photo-157 pizza-'),0),
             (3,'Wok This Way','Asian • Chinese',4.7,22,400,'https://images.unsplash.com/photo-1512058564366-18510be2db19?w=900',1),
             (4,'Green Bowl','Healthy • Salads',4.5,18,350,'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?w=900',0),
             (5,'Dosa District','South Indian',4.7,20,250,'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?w=900',0),
             (6,'Sweet Truth','Desserts • Bakery',4.4,28,300,'https://images.unsplash.com/photo-1551024506-0 all?'.replace(' all?',''),0),
            ]
            # Replace malformed demo image URLs with stable Unsplash source URLs.
            restaurants[1] = (2,'Napoli Pizza Co.','Italian • Pizza',4.6,30,500,'https://images.unsplash.com/photo-157 pizza?w=900'.replace('photo-157 pizza','photo-1571407970349-bc81e7e96d47'),0)
            restaurants[5] = (6,'Sweet Truth','Desserts • Bakery',4.4,28,300,'https://images.unsplash.com/photo-1551024601-bec78aea704b?w=900',0)
            db.executemany("INSERT INTO restaurants VALUES (?,?,?,?,?,?,?,?)", restaurants)
            menu = [
             (1,1,'Butter Chicken Bowl','Slow-cooked tomato gravy, basmati rice, fresh herbs',289,'Signature',0,1),
             (2,1,'Paneer Tikka Wrap','Smoky paneer, mint chutney, crunchy onions',219,'Mains',1,1),
             (3,1,'Masala Fries','Crispy fries tossed in house spice blend',129,'Sides',1,0),
             (4,2,'Margherita Pizza','San Marzano tomato, mozzarella, basil',329,'Pizza',1,1),
             (5,2,'Farmhouse Pizza','Roasted peppers, mushrooms, olives, mozzarella',399,'Pizza',1,0),
             (6,3,'Chilli Garlic Noodles','Wok-tossed noodles, vegetables, chilli oil',249,'Noodles',1,1),
             (7,3,'Crispy Honey Chicken','Golden chicken bites with sesame honey glaze',319,'Mains',0,0),
             (8,4,'Rainbow Buddha Bowl','Quinoa, avocado, greens, citrus tahini',299,'Bowls',1,1),
             (9,4,'Protein Power Salad','Chickpeas, cucumber, feta, lemon dressing',269,'Salads',1,0),
             (10,5,'Classic Masala Dosa','Golden dosa, potato masala, sambar',159,'Dosa',1,1),
             (11,5,'Ghee Podi Idli','Soft idlis tossed with ghee podi',139,'Sides',1,0),
             (12,6,'Chocolate Lava Cake','Warm chocolate cake with molten centre',149,'Desserts',1,1),
            ]
            db.executemany("INSERT INTO menu_items VALUES (?,?,?,?,?,?,?,?)", menu)
