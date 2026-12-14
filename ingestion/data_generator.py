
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



# ==========================================
# INCREMENTAL DATA GENERATION
# ==========================================

INCREMENTAL_START = datetime(
    2026, 12, 14, 8, 0, tzinfo=UTC
)

ORDERS_PER_HOUR = 50
LOOKBACK_HOURS = 4
LATE_EVENT_RATE = 0.03
LATE_DELAY_MINUTES = 60

EVENT_TO_STATUS = {
    "order_placed": "placed",
    "order_accepted": "accepted",
    "order_ready": "ready",
    "order_picked_up": "picked_up",
    "order_delivered": "delivered",
    "order_cancelled": "cancelled"
}


def parse_timestamp(value):
    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )


def generate_hourly_orders(
    hour_start,
    customers_by_city,
    restaurants_by_city,
    couriers_by_city,
    ingested_at
):
    hour_id = hour_start.strftime("%Y%m%dT%H%M%SZ")
    rng = stable_rng(f"incremental-v1:{hour_id}")

    results = []

    for i in range(1, ORDERS_PER_HOUR + 1):

        city = choose_city(rng)

        customer = rng.choice(customers_by_city[city])
        restaurant = rng.choice(restaurants_by_city[city])
        courier = rng.choice(couriers_by_city[city])

        created_at = hour_start + timedelta(
            seconds=rng.randrange(3600)
        )

        order_id = f"ORD_INC_{hour_id}_{i:04d}"

        order, events = generate_order(
            rng,
            order_id,
            created_at,
            customer,
            restaurant,
            courier,
            ingested_at
        )

        results.append((order, events, courier))

    return results


def get_event_available_time(event):

    event_time = parse_timestamp(event["event_time"])

    if event["event_type"] == "order_placed":
        return event_time

    rng = stable_rng(f"delay-v1:{event['event_id']}")

    if rng.random() < LATE_EVENT_RATE:
        return event_time + timedelta(
            minutes=LATE_DELAY_MINUTES
        )

    return event_time


def generate_incremental(batch_time):

    window_end = batch_time
    window_start = batch_time - timedelta(hours=1)

    ingested_at = utc_string(batch_time)

    customers, restaurants, couriers = generate_dimensions(
        ingested_at
    )

    customers_by_city = group_by_city(customers)
    restaurants_by_city = group_by_city(restaurants)
    couriers_by_city = group_by_city(couriers)

    orders = []
    delivery_events = []

    new_orders = 0
    order_updates = 0
    delayed_events = 0

    # Reconstruct current and recent hourly orders.
    for hours_ago in range(LOOKBACK_HOURS):

        hour_start = window_start - timedelta(
            hours=hours_ago
        )

        if hour_start < INCREMENTAL_START:
            continue

        hourly_orders = generate_hourly_orders(
            hour_start,
            customers_by_city,
            restaurants_by_city,
            couriers_by_city,
            ingested_at
        )

        for final_order, events, courier in hourly_orders:

            for event in events:

                event_time = parse_timestamp(
                    event["event_time"]
                )

                event_type = event["event_type"]

                # Emit order versions when the
                # operational status changes.
                if window_start <= event_time < window_end:

                    order_version = final_order.copy()

                    order_version["status"] = (
                        EVENT_TO_STATUS[event_type]
                    )

                    order_version["updated_at"] = (
                        event["event_time"]
                    )

                    order_version["ingested_at"] = (
                        ingested_at
                    )

                    # Assign the courier at pickup.
                    if event_type in (
                        "order_picked_up",
                        "order_delivered"
                    ):
                        order_version["courier_id"] = (
                            courier["courier_id"]
                        )
                    else:
                        order_version["courier_id"] = None

                    orders.append(order_version)

                    if event_type == "order_placed":
                        new_orders += 1
                    else:
                        order_updates += 1

                # Independently emit lifecycle events
                # according to their availability time.
                available_time = get_event_available_time(
                    event
                )

                if window_start <= available_time < window_end:

                    event_record = event.copy()
                    event_record["ingested_at"] = ingested_at

                    delivery_events.append(event_record)

                    if available_time > event_time:
                        delayed_events += 1

    # Inject duplicate source records.
    rng = stable_rng(f"duplicates-v1:{ingested_at}")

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
        "orders": orders,
        "delivery_events": delivery_events
    }, {
        "new_orders": new_orders,
        "order_updates": order_updates,
        "delayed_events": delayed_events,
        "order_duplicates": len(order_duplicates),
        "event_duplicates": len(event_duplicates)
    }

