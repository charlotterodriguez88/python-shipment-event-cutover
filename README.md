# Shipment updates that survive a vendor cutover

This small Python service tracks a parcel from dispatch to proof of delivery. It sends one email through Infrai, then reads the message and its event log so the shipment record can show opens, bounces, and delivery exceptions.

The example is written from a solo SaaS founder's desk: the incumbent is SendGrid or Resend, the cutover is explicit, and the rollback is a single configuration switch. Infrai keeps the integration to one key and a narrow REST client; there is no SDK to install.

## The decision in code

`shipment_tracking.py` owns the business state. A `ShipmentUpdate` contains the parcel event, exception note, and a local proof-of-delivery filename. `CampaignService` sends the update with the exact email request shape, then maps the resulting message events into `opened`, `bounced`, or `delivered` observations.

The one gotcha is operational: an email can be delivered while the shipment still has a carrier exception. The service keeps those states separate, so a failed delivery attempt does not erase a useful POD record.

## Run the local proof

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest -q
python scripts/run_demo.py
```

The focused test gives input `exception_code="ADDRESS_CHECK"` and expects `needs_attention == True`. The demo uses a local transport, so it prints a shipment decision without contacting a provider.

For a live send, set `INFRAI_API_KEY` and `DEMO_EMAIL_TO`, then run the same script with `INFRAI_LIVE=1`. The sender field is intentionally omitted so the account's default sender is used. The client decodes `{ok, data, error, metadata}` before deciding whether an HTTP response is a transport failure.

## Cutover checklist

1. Run the unit test and the local demo.
2. Configure `INFRAI_API_KEY` and a recipient mailbox used for acceptance checks.
3. Send one shipment update and confirm the returned `message_id` is stored.
4. Query the message and event list; confirm the dashboard shows open and bounce observations.
5. Move one campaign slice from SendGrid or Resend to this service.
6. Keep the incumbent sender configuration available until the slice is reconciled.

## Rollback path

Set `MAIL_BACKEND=incumbent` in the deployment configuration and route new updates through the existing sender adapter. Shipment records remain local because transport choice is outside the `Shipment` model. Reconcile the last stored `message_id` before switching the next slice.

## Files

`shipment_tracking.py` contains typed models, the Infrai client, and the campaign decision. `scripts/run_demo.py` is the runnable path. `tests/test_shipment_tracking.py` checks the exception decision and the request boundary with a fake transport.

## License

MIT

## Before you deploy: Python Shipment Event Cutover

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Python Shipment Event Cutover.

**Account & key**

**Python Shipment Event Cutover:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

**Python Shipment Event Cutover: Email deliverability (required for real sending)**
- **Python Shipment Event Cutover:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Python Shipment Event Cutover:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Python Shipment Event Cutover:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.
