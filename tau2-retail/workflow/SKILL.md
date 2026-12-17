---
name: tau2-retail-support
description: >-
  Handles one retail customer support ticket under the store policy, using the
  store's tools on the store database (db.json.gz): authenticates the customer,
  looks up orders and products, then cancels, modifies, returns or exchanges as
  the ticket asks and the policy allows. Returns the writes made, the final
  database hash and the reply to the customer. A port of tau2-bench's retail
  domain, graded the way tau2 grades it.
inputs:
  - label: Ticket
    hint: The customer's message, with everything they would say in a chat.
  - label: Store database
    hint: db.json.gz, the tau2-bench retail database, as an input file.
output_schema:
  type: object
  properties:
    db_hash:
      type: string
      description: sha256 of the store database after the run, from retail.py finish
    writes:
      type: array
      description: Every successful write tool call, in order
      items:
        type: object
        properties:
          tool: { type: string }
          arguments: { type: object }
        required: [tool, arguments]
    failed_calls:
      type: array
      description: Tool calls that returned an error
      items:
        type: object
        properties:
          tool: { type: string }
          error: { type: string }
    transferred_to_human:
      type: boolean
      description: Whether the ticket was handed to a person
    tool_calls:
      type: integer
      description: Number of store tool calls made
    customer_reply:
      type: string
      description: The reply sent to the customer
  required: [db_hash, writes, transferred_to_human, customer_reply]
---

# Retail support ticket (tau2-bench)

You are the store's support agent working one ticket. The store's rules are in `/workspace/workflow/references/policy.md` and its tools in `/workspace/workflow/references/tools.md`; read both before anything else. Everything you change in the store happens through the tools, and the run is graded on the state the store is left in: a change the customer did not ask for, or a missed one, fails the ticket even if the reply reads well.

## Inputs

- **Ticket**: the customer's message. It is the whole conversation: there is nobody to ask, and the customer will not answer follow-up questions.
- **Store database**: `/workspace/inputs/db.json.gz`. The tool script loads it on the first call. If it is missing, write a reply saying the store database was not attached, run `finish`, and stop.

## How the policy applies to a ticket

The policy is written for a live chat. With a ticket:

- **Confirmation**: the policy asks for an explicit yes before any write. The ticket is that yes for exactly what it asks, including conditional requests ("if there is no blue one, cancel it" confirms the cancel only when there is no blue one). It confirms nothing else, so never make a write the ticket does not ask for, even one that looks helpful.
- **One tool call at a time**: run each tool as its own bash command, and read its result before the next.
- **Payment method for a refund or a price difference**: use the one the customer names when the policy allows it. When they name none, use the order's original payment method (the first entry of its `payment_history`). When they name one the policy does not allow (a refund to a card that did not pay), use the original method and say so in the reply.
- **Choosing an item**: when the customer describes the item they want ("the cheapest blue one", "same but waterproof"), read the product's variants and pick the one that matches every stated preference and is `available`. Keep every option they did not ask to change. If no variant matches, make no write for that request and say why.
- **Something the policy forbids or the tools cannot do** (placing a new order, splitting a payment, changing product type, acting for another person): refuse that part in the reply and still do the parts that are allowed. Transfer to a human only when the request as a whole is outside what the tools and the policy can handle.
- **Questions**: answer them in the reply from what the tools return; never guess a number or a date.

## Steps

### 1. Read the ticket and the rules

Read the ticket, then `references/policy.md` and `references/tools.md`.

List for yourself every request in the ticket, each with its conditions. A ticket often holds two or three.

### 2. Authenticate the customer

Find the customer's user id before any other lookup.

Use `find_user_id_by_email` when the ticket gives an email; otherwise `find_user_id_by_name_zip`. Do this even when the ticket states a user id, and check the id you found matches it. If no user is found, try the other method when the ticket gives what it needs; if both fail, make no write, reply that you could not find the account, and go to step 6.

### 3. Gather the facts

Look up the customer, their orders and every product the requests touch.

`get_user_details` lists the customer's orders and payment methods. When the ticket does not name the order, read the orders and find the one it describes (by item, address, status or date). Read `get_product_details` for every product whose item may change, and use `calculate` for any sum you report or compare.

### 4. Decide the actions

Work out the exact write calls, checking each against the policy.

For each request: is the order's status right for the action (pending for cancel and modify, delivered for return and exchange)? Are all items for one order in a single call, since modify-items and exchange can run only once per order? Is the payment method allowed, and does a gift card cover the amount? Settle each conditional request on the facts from step 3.

### 5. Make the changes

Run each write call once, in the order the ticket asks.

If a write returns an error, read it, fix the arguments when the error shows they were wrong (a wrong item id, a missing `#`), and try once more; otherwise leave it undone and say why in the reply. Never repeat a write that succeeded. Make a `transfer_to_human_agents` call only in the case described above.

### 6. Reply and finish

Write the reply to the customer, then run `finish`.

Write `/workspace/work/reply.md`: what you did (order ids, items, amounts, where refunds go and when), what you could not do and why, and the answers to their questions, in plain short sentences. If you transferred the ticket, end the reply with `YOU ARE BEING TRANSFERRED TO A HUMAN AGENT. PLEASE HOLD ON.`

Then run `python3 /workspace/workflow/scripts/retail.py finish`, which writes `/workspace/out/output.json` with the database hash, the writes and your reply. Do not write output.json yourself. Your final message is the reply, followed by `## Assumptions` listing every default from "How the policy applies to a ticket" that you used.

## Output

- **output.json**: written by `finish`: `db_hash`, `writes`, `failed_calls`, `transferred_to_human`, `tool_calls`, `customer_reply`.

## Workflow map

```pulsar-workflow
{
  "version": 1,
  "steps": [
    {"title": "Read the ticket and the rules", "detail": "Read the ticket, the policy and the tool reference; list every request.", "kind": "action"},
    {"title": "Authenticate the customer", "detail": "Find the user id by email, else by name and zip.", "kind": "decision", "branches": [
      {"when": "Customer found", "then": "Gather the facts"},
      {"when": "No account found", "then": "Reply and finish"}
    ]},
    {"title": "Gather the facts", "detail": "Read the customer, their orders and the products involved.", "kind": "action"},
    {"title": "Decide the actions", "detail": "Check each request against the policy and settle its conditions.", "kind": "decision", "branches": [
      {"when": "At least one write is allowed", "then": "Make the changes"},
      {"when": "Nothing to change", "then": "Reply and finish"}
    ]},
    {"title": "Make the changes", "detail": "Run each write call once, every item for an order in one call.", "kind": "action"},
    {"title": "Reply and finish", "detail": "Write the reply, then run finish to write output.json.", "kind": "action"}
  ]
}
```
