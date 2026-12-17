"""Load the demo shop and its 27 busy-season orders into the deployed DynamoDB tables.

    python scripts/seed_demo.py            # adds/overwrites demo orders, keeps your own
    python scripts/seed_demo.py --reset    # also deletes every other order and draft

Deploy with -c demoToday=2026-12-17 so the Lambdas use the demo date (the demo story needs it).
"""

import argparse

import _bootstrap  # noqa: F401
import boto3
from aws_helpers import stack_output
from seasonrush import config
from seasonrush.seed import demo_orders, demo_shop
from seasonrush.store import DynamoStore, order_to_dict


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="delete all other orders and drafts first")
    args = ap.parse_args()
    ddb = boto3.resource("dynamodb", region_name=config.AWS_REGION)
    orders_table = ddb.Table(stack_output("OrdersTable"))
    store = DynamoStore(ddb.Table(stack_output("ShopsTable")), orders_table)
    demo = demo_orders()
    if args.reset:
        keep = {o.id for o in demo}
        gone = [r["orderId"] for r in store.list_records() if r["orderId"] not in keep]
        with orders_table.batch_writer() as batch:
            for oid in gone:
                batch.delete_item(Key={"shopId": store.shop_id, "orderId": oid})
        print(f"deleted {len(gone)} other orders/drafts")
    store.put_shop(demo_shop())
    for o in demo:
        store.put_record(order_to_dict(o))
    print(f"seeded shop '{demo_shop().name}' and {len(demo)} orders into {orders_table.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
