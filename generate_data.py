"""
generate_data.py

Генератор синтетических данных для Avito-like product analytics проекта.

Создает CSV:
- data/users.csv
- data/listings.csv
- data/events.csv
- data/contacts.csv
- data/transactions.csv

Запуск:
python generate_data.py
"""

from pathlib import Path
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

np.random.seed(42)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

n_users = 6000
n_listings = 8500
n_views = 22000

cities = ["Москва", "Санкт-Петербург", "Казань", "Екатеринбург", "Новосибирск", "Краснодар"]
categories = ["Электроника", "Авто", "Недвижимость", "Одежда", "Услуги"]
devices = ["mobile", "desktop"]
seller_types = ["private", "professional"]

category_price_params = {
    "Электроника": (25000, 12000),
    "Авто": (950000, 380000),
    "Недвижимость": (8500000, 2500000),
    "Одежда": (3500, 1800),
    "Услуги": (8000, 4500),
}

category_contact_prob = {
    "Электроника": 0.265,
    "Авто": 0.205,
    "Недвижимость": 0.145,
    "Одежда": 0.185,
    "Услуги": 0.235,
}
category_deal_prob_after_contact = {
    "Электроника": 0.305,
    "Авто": 0.145,
    "Недвижимость": 0.075,
    "Одежда": 0.265,
    "Услуги": 0.225,
}
category_favorite_prob = {
    "Электроника": 0.305,
    "Авто": 0.245,
    "Недвижимость": 0.365,
    "Одежда": 0.255,
    "Услуги": 0.135,
}

start_date = datetime(2026, 1, 1)
end_date = datetime(2026, 3, 31)
days_range = (end_date - start_date).days

users = pd.DataFrame({
    "user_id": np.arange(1, n_users + 1),
    "registration_date": [
        start_date - timedelta(days=int(np.random.exponential(scale=90))) 
        for _ in range(n_users)
    ],
    "city": np.random.choice(cities, size=n_users, p=[0.32, 0.2, 0.12, 0.12, 0.12, 0.12]),
    "primary_device": np.random.choice(devices, size=n_users, p=[0.72, 0.28]),
})

listing_categories = np.random.choice(categories, size=n_listings, p=[0.27, 0.18, 0.16, 0.23, 0.16])
prices = []
for cat in listing_categories:
    mean, std = category_price_params[cat]
    prices.append(max(100, np.random.normal(mean, std)))

listings = pd.DataFrame({
    "listing_id": np.arange(1, n_listings + 1),
    "seller_id": np.random.choice(users["user_id"], size=n_listings),
    "created_at": [
        start_date + timedelta(days=int(np.random.randint(0, days_range + 1)),
                               hours=int(np.random.randint(0, 24)),
                               minutes=int(np.random.randint(0, 60)))
        for _ in range(n_listings)
    ],
    "category": listing_categories,
    "city": np.random.choice(cities, size=n_listings, p=[0.32, 0.2, 0.12, 0.12, 0.12, 0.12]),
    "seller_type": np.random.choice(seller_types, size=n_listings, p=[0.78, 0.22]),
    "price": np.round(prices, 2),
})
listings["has_photo"] = np.random.choice([0, 1], size=n_listings, p=[0.12, 0.88])
listings["status"] = np.random.choice(["active", "archived"], size=n_listings, p=[0.84, 0.16])

events = []
event_id = 1
sample_listing_ids = np.random.choice(listings["listing_id"], size=n_views, replace=True)
sample_user_ids = np.random.choice(users["user_id"], size=n_views, replace=True)

listing_lookup = listings.set_index("listing_id").to_dict(orient="index")
user_lookup = users.set_index("user_id").to_dict(orient="index")

for user_id, listing_id in zip(sample_user_ids, sample_listing_ids):
    listing = listing_lookup[int(listing_id)]
    user = user_lookup[int(user_id)]
    category = listing["category"]
    city = listing["city"]
    device = np.random.choice(devices, p=[0.75, 0.25]) if user["primary_device"] == "mobile" else np.random.choice(devices, p=[0.35, 0.65])
    experiment_group = np.random.choice(["A", "B"])

    base_time = start_date + timedelta(
        days=int(np.random.randint(0, days_range + 1)),
        hours=int(np.random.randint(8, 23)),
        minutes=int(np.random.randint(0, 60))
    )

    common = {
        "user_id": int(user_id),
        "listing_id": int(listing_id),
        "category": category,
        "city": city,
        "device": device,
        "seller_type": listing["seller_type"],
        "price": float(listing["price"]),
        "experiment_group": experiment_group,
    }

    events.append({
        "event_id": event_id,
        "event_time": base_time,
        "event_type": "view_listing",
        **common
    })
    event_id += 1

    fav_prob = category_favorite_prob[category]
    if device == "desktop":
        fav_prob += 0.025
    if listing["has_photo"] == 0:
        fav_prob -= 0.03
    fav_prob = max(0.03, min(0.65, fav_prob))

    has_fav = np.random.rand() < fav_prob
    if has_fav:
        events.append({
            "event_id": event_id,
            "event_time": base_time + timedelta(minutes=int(np.random.randint(1, 20))),
            "event_type": "add_to_favorite",
            **common
        })
        event_id += 1

    contact_prob = category_contact_prob[category]
    if experiment_group == "B":
        contact_prob *= 1.16
    if device == "mobile":
        contact_prob *= 0.91
    if listing["seller_type"] == "professional":
        contact_prob *= 1.09
    if listing["has_photo"] == 0:
        contact_prob *= 0.72
    if has_fav:
        contact_prob *= 1.28
    contact_prob = max(0.015, min(0.75, contact_prob))

    has_contact = np.random.rand() < contact_prob
    if has_contact:
        contact_time = base_time + timedelta(minutes=int(np.random.randint(3, 120)))
        events.append({
            "event_id": event_id,
            "event_time": contact_time,
            "event_type": "contact_seller",
            **common
        })
        event_id += 1

        deal_prob = category_deal_prob_after_contact[category]
        if device == "desktop":
            deal_prob *= 1.18
        if listing["seller_type"] == "professional":
            deal_prob *= 1.11
        if experiment_group == "B":
            deal_prob *= 1.03
        deal_prob = max(0.01, min(0.6, deal_prob))

        if np.random.rand() < deal_prob:
            events.append({
                "event_id": event_id,
                "event_time": contact_time + timedelta(hours=int(np.random.randint(1, 72))),
                "event_type": "deal_completed",
                **common
            })
            event_id += 1

events_df = pd.DataFrame(events)
events_df["event_time"] = pd.to_datetime(events_df["event_time"])

contacts = events_df[events_df["event_type"] == "contact_seller"].copy()
contacts = contacts.rename(columns={"event_id": "contact_id", "event_time": "contact_time"})
contacts["contact_type"] = np.random.choice(["message", "call"], size=len(contacts), p=[0.72, 0.28])
contacts = contacts[[
    "contact_id", "user_id", "listing_id", "contact_time", "category", "city", "device",
    "seller_type", "price", "experiment_group", "contact_type"
]]

transactions = events_df[events_df["event_type"] == "deal_completed"].copy()
transactions = transactions.rename(columns={"event_id": "transaction_id", "event_time": "transaction_time"})
transactions["amount"] = np.round(transactions["price"] * np.random.uniform(0.92, 1.02, len(transactions)), 2)
transactions = transactions[[
    "transaction_id", "user_id", "listing_id", "transaction_time", "category", "city",
    "device", "seller_type", "amount", "experiment_group"
]]

users.to_csv(DATA_DIR / "users.csv", index=False)
listings.to_csv(DATA_DIR / "listings.csv", index=False)
events_df.to_csv(DATA_DIR / "events.csv", index=False)
contacts.to_csv(DATA_DIR / "contacts.csv", index=False)
transactions.to_csv(DATA_DIR / "transactions.csv", index=False)

print("Synthetic data generated successfully.")
print(f"users: {len(users)}")
print(f"listings: {len(listings)}")
print(f"events: {len(events_df)}")
print(f"contacts: {len(contacts)}")
print(f"transactions: {len(transactions)}")
