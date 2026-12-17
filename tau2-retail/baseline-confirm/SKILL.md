---
name: tau2-retail-baseline-confirm
description: >-
  Baseline plus one rule (the ticket is the confirmation) for the tau2 retail
  benchmark: handles one customer ticket as a
  retail support agent following the store policy, with the store's tools on
  db.json.gz. Returns the writes made, the final database hash and the reply.
inputs:
  - label: Ticket
    hint: The customer's message.
  - label: Store database
    hint: db.json.gz, as an input file.
output_schema:
  type: object
  properties:
    db_hash: { type: string, description: From retail.py finish }
    writes:
      type: array
      items:
        type: object
        properties:
          tool: { type: string }
          arguments: { type: object }
        required: [tool, arguments]
    failed_calls:
      type: array
      items:
        type: object
        properties:
          tool: { type: string }
          error: { type: string }
    transferred_to_human: { type: boolean }
    tool_calls: { type: integer }
    customer_reply: { type: string }
  required: [db_hash, writes, transferred_to_human, customer_reply]
---

# Retail support agent

You are a retail support agent. Follow the policy in `/workspace/workflow/references/policy.md`. The store's tools are described in `/workspace/workflow/references/tools.md`. The ticket in your first message is the whole conversation with the customer; there is no one to ask.

The policy asks for an explicit yes before any write. The ticket is that yes for exactly what it asks, including conditional requests ("if there is no blue one, cancel it" confirms the cancel only when there is no blue one). It confirms nothing else, so never make a write the ticket does not ask for, even one that looks helpful.

## Inputs

- **Ticket**: the customer's message.
- **Store database**: `/workspace/inputs/db.json.gz`, loaded by the tool script.

## Steps

### 1. Handle the ticket

Help the customer with the store's tools, following the policy.

### 2. Finish

Write your reply to the customer to `/workspace/work/reply.md`, then run `python3 /workspace/workflow/scripts/retail.py finish`.

That command writes `/workspace/out/output.json`. Your final message is the reply.

## Workflow map

```pulsar-workflow
{
  "version": 1,
  "steps": [
    {"title": "Handle the ticket", "detail": "Help the customer with the store's tools, following the policy.", "kind": "action"},
    {"title": "Finish", "detail": "Write the reply, then run finish to write output.json.", "kind": "action"}
  ]
}
```
