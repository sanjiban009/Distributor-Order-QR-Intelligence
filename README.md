# Distributor Order Intelligence

A Streamlit portfolio app for reviewing a footwear distributor order, generating
a QR pick slip, and verifying dispatch from a second device.

## Run it

Python 3.10+.

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Publish the extracted project in a GitHub repository and deploy **app.py**
on a Python host such as Streamlit Community Cloud. Add the hosted Streamlit
URL to your portfolio. Set the environment variable `PUBLIC_APP_URL` to the
deployed base URL to override automatic URL detection, or edit **Streamlit
app URL** in Dispatch. Use the URL of the app itself. Generate a new QR after
changing the address. For local phone testing, run Streamlit on
`--server.address 0.0.0.0` and enter your computer's LAN IP and port while
both devices are on the same network.

## Demo flow

1. Select **Stock shortage** and extract the preset order.
2. Review 9 cartons × 10 pairs. The 90-pair request exceeds the 80 available.
3. Approve the partial shipment and confirm. The order has 80 to pick and 10
   backordered. Open **Dispatch**, then scan the QR or open the verification link.
4. Enter 70 packed pairs to see dispatch held. Enter 80 to verify dispatch.
5. Open **Intelligence** to see totals and the latest order’s exception and next action.

## Modes and data

Preset examples and manual review need no API key. Optional live extraction
of custom messages uses server environment variables `OPENAI_API_KEY` and
`OPENAI_MODEL` (a model with Responses API Structured Outputs support). Enable
live extraction on a private deployment or add authentication, quotas and
usage monitoring before enabling it on a public deployment. When live
extraction is enabled, custom text is sent to OpenAI. Use synthetic orders.

SQLite stores confirmed orders and dispatch status across browser sessions.
Use a persistent writable volume and optionally set `ORDER_DB` to its file
path. QR links work across devices on the same deployment. The random order
link is a bearer link for synthetic demo records; anyone with the link can
verify that sample dispatch. Sample stock is evaluated per order and the
CSV is a generic export, suitable for mapping to an ERP import template.

## Catalogue and in-app guide

Open **Product master** to search and filter the synthetic catalogue or
export the filtered view. Edit product_master.csv to maintain the catalogue.
Use unique SKUs and integer size, carton pack, price and stock values.
The order-processing rules and optional AI use the same product master.

Open **Intelligence → How to use this dashboard and run the demo** for a
walkthrough from order intake to QR-based dispatch and KPI review.
