
import random
import hashlib
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


UTC = timezone.utc
ISRAEL_TZ = ZoneInfo("Asia/Jerusalem")

CITIES = [
    "Nazareth",
    "Umm al-Fahm",
    "Kafr Qasim",
    "Tayibe",
    "Sakhnin",
    "Tamra",
    "Baqa al-Gharbiyye"
]

CITY_WEIGHTS = [25, 20, 15, 15, 10, 10, 5]

CUISINES = [
    "Pizza", "Burgers", "Arabic",
    "Asian", "Bakery", "Grill", "Desserts"
]

HOUR_WEIGHTS = [
    8, 3, 1, 1, 0, 0,
    2, 5, 8, 12, 18, 30,
    50, 65, 50, 30, 25, 40,
    55, 75, 80, 55, 35, 19
]


def utc_string(dt):
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def stable_rng(value):
    seed = int(
        hashlib.sha256(value.encode()).hexdigest()[:16],
        16
    )
    return random.Random(seed)


def choose_city(rng):
    return rng.choices(
        CITIES,
        weights=CITY_WEIGHTS,
        k=1
    )[0]


def generate_dimensions(ingested_at):
    rng = stable_rng("delivery-dimensions-v1")
    base = datetime(2025, 1, 1, tzinfo=UTC)

    customers = []
    restaurants = []
    couriers = []

    for i in range(1, 2001):
        customers.append({
            "customer_id": i,
            "city": choose_city(rng),
            "created_at": utc_string(
                base + timedelta(days=rng.randint(0, 300))
            ),
            "ingested_at": ingested_at
        })

    for i in range(1, 101):
        cuisine = rng.choice(CUISINES)

        restaurants.append({
            "restaurant_id": i,
            "restaurant_name": f"{cuisine} House {i}",
            "city": (
                CITIES[i - 1]
                if i <= len(CITIES)
                else choose_city(rng)
            ),
            "cuisine_type": cuisine,
            "commission_rate": rng.choice([
                0.10, 0.12, 0.15, 0.18, 0.20
            ]),
            "created_at": utc_string(
                base + timedelta(days=rng.randint(0, 300))
            ),
            "ingested_at": ingested_at
        })

    for i in range(1, 201):
        couriers.append({
            "courier_id": i,
            "city": (
                CITIES[i - 1]
                if i <= len(CITIES)
                else choose_city(rng)
            ),
            "vehicle_type": rng.choice([
                "Car", "Motorcycle", "Scooter"
            ]),
            "created_at": utc_string(
                base + timedelta(days=rng.randint(0, 300))
            ),
            "ingested_at": ingested_at
        })

    return customers, restaurants, couriers


def group_by_city(records):
    groups = {city: [] for city in CITIES}

    for record in records:
        groups[record["city"]].append(record)

    return groups


def generate_order(
    rng,
    order_id,
    created_at,
    customer,
    restaurant,
    courier,
    ingested_at
):
    events = []
    current_time = created_at

    def add_event(event_type, minutes=0):
        nonlocal current_time

        current_time += timedelta(minutes=minutes)

        events.append({
            "event_id": f"{order_id}_E{len(events) + 1:02d}",
            "order_id": order_id,
            "event_type": event_type,
            "event_time": utc_string(current_time),
            "ingested_at": ingested_at
        })

    add_event("order_placed")
    add_event("order_accepted", rng.randint(1, 5))

    cancelled = rng.random() < 0.05

    if cancelled:
        add_event("order_cancelled", rng.randint(1, 10))
        status = "cancelled"
        courier_id = None

    else:
        preparation = rng.randint(10, 35)

        if rng.random() < 0.10:
            preparation += rng.randint(15, 30)

        add_event("order_ready", preparation)
        add_event("order_picked_up", rng.randint(1, 10))
        add_event("order_delivered", rng.randint(5, 30))

        status = "delivered"
        courier_id = courier["courier_id"]

    order = {
        "order_id": order_id,
        "customer_id": customer["customer_id"],
        "restaurant_id": restaurant["restaurant_id"],
        "courier_id": courier_id,
        "city": customer["city"],
        "order_amount": rng.randint(3000, 25000) / 100,
        "delivery_fee": rng.randint(800, 2500) / 100,
        "commission_rate": restaurant["commission_rate"],
        "status": status,
        "created_at": utc_string(created_at),
        "updated_at": utc_string(current_time),
        "ingested_at": ingested_at
    }

    return order, events


def generate_backfill(
    batch_id,
    start_date,
    days,
    num_orders,
    ingested_at
):
    rng = stable_rng(f"backfill-v1:{batch_id}")

    customers, restaurants, couriers = generate_dimensions(
        ingested_at
    )

    customers_by_city = group_by_city(customers)
    restaurants_by_city = group_by_city(restaurants)
    couriers_by_city = group_by_city(couriers)

    start = datetime.fromisoformat(start_date).replace(
        tzinfo=ISRAEL_TZ
    )

    orders = []
    delivery_events = []

    for i in range(1, num_orders + 1):
        day = rng.randrange(days)

        hour = rng.choices(
            range(24),
            weights=HOUR_WEIGHTS,
            k=1
        )[0]

        created_at = start + timedelta(
            days=day,
            hours=hour,
            minutes=rng.randint(0, 59),
            seconds=rng.randint(0, 59)
        )

        city = choose_city(rng)

        customer = rng.choice(customers_by_city[city])
        restaurant = rng.choice(restaurants_by_city[city])
        courier = rng.choice(couriers_by_city[city])

        order_id = f"ORD_{batch_id}_{i:06d}"

        order, events = generate_order(
            rng,
            order_id,
            created_at,
            customer,
            restaurant,
            courier,
            ingested_at
        )

        orders.append(order)
        delivery_events.extend(events)

    # Simulate duplicate source records.
    order_duplicates = rng.sample(
        orders,
        int(len(orders) * 0.02)
    )

    event_duplicates = rng.sample(
        delivery_events,
        int(len(delivery_events) * 0.02)
    )

    orders.extend(order_duplicates)
    delivery_events.extend(event_duplicates)

    rng.shuffle(orders)
    rng.shuffle(delivery_events)

    return {
        "customers": customers,
        "restaurants": restaurants,
        "couriers": couriers,
        "orders": orders,
        "delivery_events": delivery_events
    }
