# Billing

Plans are paid for through Stripe. Stripe holds the card, takes the payment,
writes the invoice and retries a failed charge. CADVisor sends people to
Stripe's pages and then believes only what Stripe says about the subscription.

Nothing here runs until it is switched on. With `BILLING_PROVIDER=mock` (the
default) the subscription page changes the plan without payment in
development, and refuses to in production.

## Plans

| Plan | In the code | Paid through |
| --- | --- | --- |
| Trial | 14 days (`DEFAULT_TRIAL_DAYS`), then new work is refused | nothing |
| Professional (`pro`) | limits in `app/services/subscription.py` | `STRIPE_PRICE_PRO` |
| Enterprise (`enterprise`) | limits in the same place | `STRIPE_PRICE_ENTERPRISE` |

The amount charged is the Stripe price. The `price_monthly` figures in the
code are only what the app displays: keep the two the same.

## Switching it on

In the Stripe dashboard (test mode first):

1. Create a product for each paid plan with one **recurring monthly price**.
   Copy each price id (`price_…`).
2. Turn on the **customer portal** (Settings → Billing → Customer portal) and
   allow: update payment method, cancel, switch between the two prices,
   invoice history.
3. Add a **webhook endpoint** at `https://<api host>/api/v1/billing/webhook`
   for these events: `checkout.session.completed`,
   `customer.subscription.created`, `customer.subscription.updated`,
   `customer.subscription.deleted`, `invoice.payment_failed`, `invoice.paid`.
   Copy its signing secret (`whsec_…`).
4. For Romanian invoices, set the company details and tax settings in Stripe.
   Checkout asks the buyer for a billing address and a tax number (CUI / VAT id).

In `.env`:

```
BILLING_PROVIDER=stripe
STRIPE_SECRET_KEY=sk_test_…
STRIPE_WEBHOOK_SECRET=whsec_…
STRIPE_PRICE_PRO=price_…
STRIPE_PRICE_ENTERPRISE=price_…
BILLING_GRACE_DAYS=7
```

Then recreate the API container so it reads them (`docker compose up -d api`).

On a development machine Stripe cannot reach `localhost`. Either forward
events with the Stripe CLI
(`stripe listen --forward-to localhost:8000/api/v1/billing/webhook`, which
prints the `whsec_…` to use), or rely on the sync below: the page asks Stripe
directly when someone comes back from paying, so a first purchase works without
a webhook. Failed payments and renewals do need the webhook.

Test card: Stripe's `4242 4242 4242 4242`, any future date, any CVC.

## What happens

**Buying a plan.** An owner presses "Upgrade to …". `POST /billing/checkout`
creates the organization's Stripe customer on first use (only the
organization's name and id are sent, no person's details) and returns the
address of Stripe's payment page. The plan does not change yet.

**Stripe confirms.** `checkout.session.completed` arrives at the webhook; the
subscription is read from Stripe and written onto ours: plan, limits, status,
paid period. The audit trail records `plan.changed` "by payment provider".
Coming back to the subscription page also calls `POST /billing/sync`, which
asks Stripe the same question, so a late webhook does not leave the page stale.

**Changing or cancelling.** An organization that already pays has "Manage
subscription": `POST /billing/portal` returns Stripe's portal, where the card,
the plan and cancellation are handled and every invoice can be found. A second
checkout is refused (409) so nobody ends up with two subscriptions.
`POST /billing/cancel` stops the renewal at Stripe; the plan stays until the
paid period ends.

**Moving between plans, up or down.** `POST /billing/upgrade` {tier} changes
the plan in either direction (the name is historical). With Stripe and a paid
subscription, the subscription's price is changed at Stripe and the difference
for the rest of the period is credited or charged on the next invoice; the
free trial is not a plan to move to there (cancel instead). In development the
plan changes at once, and moving to the trial starts a fresh trial period.
Moving down deletes nothing: where the organization already uses more than the
lower plan allows, everything stays and only new work of that kind is refused.
The answer's `over_limit` names those quantities, and the page says so.

**Analytics.** `GET /billing/analytics?days=7..90&tz=<IANA zone>` returns, for
each day, analyses run, findings reported, model cost in US dollars,
submissions created, files uploaded and megabytes uploaded, with totals. It is
counted from the rows themselves; days are in the given time zone (UTC when
the name is unknown). Everyone in the organization may read it.

**A payment fails.** The subscription becomes `past_due` and
`past_due_since` is set. For `BILLING_GRACE_DAYS` nothing else changes: Stripe
retries the charge and the card can be changed in the portal. The people who
manage billing (owners) get one email in their language, and the page shows a
banner with the date. After the grace period, creating projects, submissions
and analyses answers 402 until the payment is made; everything already there
stays readable. `invoice.paid` puts it back to `active`.

**The subscription ends** (cancelled, or Stripe gave up on the payment):
status `cancelled`. Data is kept and readable, new work is refused, and a plan
can be bought again.

**Invoices.** `GET /billing/invoices` lists them from Stripe, newest first,
with a link to Stripe's copy and PDF. Nothing about invoices is stored here.

## Trusting the webhook

`POST /api/v1/billing/webhook` takes no sign-in. A body is believed only if
its `Stripe-Signature` header is a valid HMAC-SHA256 of the timestamp and body
under `STRIPE_WEBHOOK_SECRET`, no older than five minutes. Anything else is a
400. Each event id is stored in `billing_events` and handled once. An event
about a customer that is not ours is acknowledged and ignored. If Stripe cannot
be asked while handling an event, the answer is 503 so Stripe delivers it again.

The route answers 404 unless Stripe is switched on.

## Who may do what

Checkout, portal, sync, cancel, changing the plan and invoices need `org:manage_billing`, which
only an owner has. Everyone in the organization can read the plan and usage.

## The page

`/billing` has four tabs, under any notice from Stripe and the failed-payment
banner:

- **Plan**: the current plan and when it renews or ends, the three plans side
  by side with their limits and a button to move up or down (moving down asks
  first), "Manage subscription" for a paying organization, and a line saying
  how plans are paid for on this installation (Stripe test, Stripe live,
  development, or not at all).
- **Usage**: each limited quantity against the plan, with a warning from 80%
  (`near_limit` in `GET /billing/usage`). A limit of -1 means no limit and is
  shown as "Unlimited", without a bar.
- **Analytics**: totals and one bar chart per measure for the last 7, 30 or 90
  days (`billing/daily-bars.tsx`), each with the same numbers as a table.
- **Invoices**: from Stripe, with a link to each PDF.

There is no payment page inside the app: paying happens on Stripe's hosted
checkout, and Stripe itself is configured in its dashboard and in `.env`
(above), not on a screen here.

## Code

- `app/services/stripe_billing.py`: every call to Stripe (plain HTTPS with
  httpx; no payment library is installed), signature check, and the mapping
  from Stripe's subscription to ours.
- `app/api/v1/endpoints/billing.py`: the routes.
- `app/services/subscription.py`: limits, and the grace period in `check_limit`.
- Migration `20261230_billing`: `subscriptions.past_due_since`, `billing_events`.
- Tests: `tests/test_api_billing.py`, against a stand-in for Stripe. No test
  reaches Stripe.

## Not done yet

- Not tried against a real Stripe account: the calls follow Stripe's API as
  documented, but the first test payment is still to be made.
- `docker-compose.prod.yml` does not pass the `STRIPE_*` settings through yet.
- No email before a trial ends, and none when a plan is bought (Stripe sends
  its own receipt if that is turned on in its settings).
- Prices on screen come from the code, not from Stripe.
- Usage is counted (projects, submissions, analyses, storage, members,
  regulations) but model spend per organization is not a limit.
- Only owners can manage billing; there is no separate billing contact.
