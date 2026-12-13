# Delivery Analytics — Data Model

## Source Entities

| Entity | Primary Key | Initial Volume |
|---|---|---:|
| Customers | customer_id | 2,000 |
| Restaurants | restaurant_id | 100 |
| Couriers | courier_id | 200 |
| Orders | order_id | 20,000 |
| Delivery Events | event_id | ~100,000 |

## Order Lifecycle

order_placed → order_accepted → order_ready → order_picked_up → order_delivered

An order may alternatively be cancelled before delivery.

## Data Generation

- Backfill: 30 days of historical delivery activity.
- Incremental: new orders, order updates and delivery events.
- Deterministic generation and batch identifiers.
- Realistic geographic distribution and peak ordering hours.
- Simulated duplicates, cancellations, delays and late-arriving events.

## Data Contract

- All persisted timestamps use UTC.
- Business reporting uses Asia/Jerusalem.
- Monetary amounts are represented in ILS.
- Raw files use JSON Lines.
- Raw S3 objects are immutable by application convention.
- Order updates are stored as additional raw records.
- Delivery event identifiers remain stable across retries.
- The analytical fact_orders grain is one row per order.

## Engineering Guarantees

- Conditional S3 writes prevent accidental overwrites.
- dbt performs record-level deduplication.
- Incremental MERGE handles order updates.
- Late-arriving events trigger recalculation of affected orders and business metrics.

All generated data and business distributions are synthetic.
