# Store tools

Call each tool as one bash command, arguments as one JSON object in single quotes:

```bash
python3 /workspace/workflow/scripts/retail.py get_order_details '{"order_id": "#W2378156"}'
```

It prints the result as JSON, or `Error: <reason>` with exit code 1. A failed call changes nothing. Order ids start with `#W`. Product ids and item ids are different things: an item id names one variant of a product.

## Read tools

| Tool | Arguments | Returns |
|---|---|---|
| `find_user_id_by_email` | `email` | the user id |
| `find_user_id_by_name_zip` | `first_name`, `last_name`, `zip` | the user id (use only when there is no email) |
| `get_user_details` | `user_id` | profile, address, payment methods (gift card balances), order ids |
| `get_order_details` | `order_id` | status, address, items (item id, product id, price, options), fulfillments, payment history |
| `get_product_details` | `product_id` | every variant: item id, options, available, price |
| `get_item_details` | `item_id` | one variant |
| `list_all_product_types` | none | product name to product id |
| `calculate` | `expression` (digits, `+ - * / ( )`) | the result, rounded to 2 places |

## Write tools

Each changes the store at once. Call each at most once per order, with every item in one list.

| Tool | Arguments | When |
|---|---|---|
| `cancel_pending_order` | `order_id`, `reason` (`no longer needed` or `ordered by mistake`) | status is exactly `pending` |
| `modify_pending_order_address` | `order_id`, `address1`, `address2`, `city`, `state`, `country`, `zip` | status contains `pending` |
| `modify_pending_order_payment` | `order_id`, `payment_method_id` | status contains `pending`, one payment so far |
| `modify_pending_order_items` | `order_id`, `item_ids`, `new_item_ids`, `payment_method_id` | status is exactly `pending`; same product, other options; only once |
| `return_delivered_order_items` | `order_id`, `item_ids`, `payment_method_id` (original method or a gift card) | status is `delivered` |
| `exchange_delivered_order_items` | `order_id`, `item_ids`, `new_item_ids`, `payment_method_id` | status is `delivered`; same product, other options; only once |
| `modify_user_address` | `user_id`, `address1`, `address2`, `city`, `state`, `country`, `zip` | any authenticated user |

`item_ids` and `new_item_ids` are lists matched by position; repeat an id for a quantity above one.

## Other

| Tool | Arguments | What |
|---|---|---|
| `transfer_to_human_agents` | `summary` | hands the ticket to a person; only when the request is outside what these tools and the policy allow |
| `finish` | none | writes `/workspace/out/output.json` (last call of the run) |
