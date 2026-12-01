import io
import os
import secrets
from collections import Counter
from contextlib import closing
from urllib.parse import urlencode, urlsplit, urlunsplit

import qrcode
import streamlit as st

from core import PRODUCT_MASTER, PRODUCTS, SCHEMES, SAMPLES, confirm, csv_order, database, dispatch, extract, initialize, load, review

st.set_page_config(page_title="Distributor Order Intelligence", page_icon="📦", layout="wide")
initialize()
st.caption("SALES OPERATIONS  /  SANJIBAN DAS")
st.title("Distributor Order Intelligence")
base_url = os.getenv("PUBLIC_APP_URL", "").strip()


def verification_url(address, order_id):
    try:
        parts = urlsplit(address)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if (
        parts.scheme not in ("http", "https") or not host
        or host in ("localhost", "::1", "0.0.0.0") or host.startswith("127.")
        or parts.username is not None or any(char.isspace() for char in address)
        or port == 0
    ):
        return None
    path = parts.path.split("/~/+/", 1)[0] + "/" if "/~/+/" in parts.path else parts.path
    return urlunsplit((parts.scheme, parts.netloc, path, urlencode({"order": order_id}), ""))


def pick_slip(order_id, show_qr=False):
    record, dispatched = load(order_id)
    if record is None:
        st.error("Order record unavailable on this deployment.")
        return
    lines = record["lines"]
    st.subheader("QR pick slip & dispatch")
    st.caption(f"Order {order_id} · {record['scheme']} · Synthetic data")
    units = sum(line["pick"] for line in lines)
    left, right = st.columns(2)
    left.metric("Pairs to pick", units)
    right.metric("Pairs backordered", sum(line["backorder"] for line in lines))
    st.dataframe(lines, hide_index=True)
    if show_qr:
        browser_url = getattr(st.context, "url", None) or ""
        default_url = next(
            (candidate for candidate in (base_url, browser_url) if verification_url(candidate, order_id)),
            "",
        )
        address = st.text_input(
            "Streamlit app URL", value=default_url,
            placeholder="https://your-app.streamlit.app",
            help="Copy the URL from the browser tab running this app.",
        ).strip()
        url = verification_url(address, order_id)
        if url:
            image = io.BytesIO()
            qrcode.make(url).save(image, format="PNG")
            st.image(image.getvalue(), width=220, caption="Scan to verify packing")
            st.download_button("Download QR pick slip code", image.getvalue(), "pick-slip.png", "image/png")
            st.link_button("Open verification link", url)
            st.code(url, language=None)
        else:
            st.info("Enter your hosted Streamlit app URL, or a reachable LAN URL for local testing.")
    st.download_button("Download order CSV", csv_order(lines), "order-draft.csv", "text/csv")
    if dispatched:
        st.success("Dispatch verified")
        return
    with st.form("packing"):
        packed = [
            int(st.number_input(f"Line {i + 1} · {line['sku']} · pairs packed", min_value=0, max_value=120000, step=1))
            for i, line in enumerate(lines)
        ]
        submitted = st.form_submit_button("Verify and dispatch", type="primary")
    if submitted:
        differences = [
            f"Line {i + 1}: expected {line['pick']} pairs, entered {actual}."
            for i, (line, actual) in enumerate(zip(lines, packed)) if line["pick"] != actual
        ]
        if differences:
            st.error("Dispatch held. " + " ".join(differences))
        elif dispatch(order_id, packed):
            st.rerun()
        else:
            st.info("This order was already updated. Refresh to see its status.")


order_token = st.query_params.get("order")
if order_token:
    pick_slip(order_token)
    st.stop()

st.write("Convert a distributor message into a reviewed order, resolve stock and scheme exceptions, and verify the warehouse pick by QR.")
page = st.sidebar.radio("Workspace", ["Order inbox", "Dispatch", "Intelligence", "Product master"])

if page == "Order inbox":
    sample = st.selectbox("Sample order", list(SAMPLES), on_change=lambda: st.session_state.pop("message", None))
    message = st.text_area("Distributor message", SAMPLES[sample][0], key="message", max_chars=2500, height=120)
    st.caption("Sample messages use preset extraction. Custom messages use AI when enabled or open in manual review.")
    if st.button("Extract order lines", type="primary", disabled=not message.strip()):
        try:
            with st.spinner("Preparing order lines"):
                draft = extract(message, os.getenv("OPENAI_API_KEY", ""), os.getenv("OPENAI_MODEL", ""))
        except (OSError, ValueError, KeyError, StopIteration):
            draft = ([("", 0, "", "")], "", "Manual review")
            st.warning("Live extraction was unavailable. You can enter the order manually.")
        st.session_state.draft = (message, draft, secrets.token_urlsafe(18))
        st.session_state.pop("confirmed", None)
    if "draft" in st.session_state and st.session_state.draft[0] == message:
        _, (lines, requested_scheme, source), request_id = st.session_state.draft
        st.subheader("Exception review")
        st.caption(f"{source} · Scheme requested: {requested_scheme or 'None stated'}")
        if st.session_state.get("confirmed"):
            token = st.session_state.confirmed
            st.success(f"Order confirmed · {token}")
            st.info("Open Dispatch in the sidebar to view the QR pick slip.")
        else:
            scheme_options = ["", *SCHEMES]
            default = scheme_options.index(requested_scheme) if requested_scheme in SCHEMES else 0
            scheme = st.selectbox("Confirmed scheme", scheme_options, index=default, key=f"{request_id}-scheme", format_func=lambda x: x or "Select a scheme")
            count = st.number_input("Order line count", 1, 10, max(1, len(lines)), key=f"{request_id}-count")
            edited = []
            for i in range(count):
                sku, qty, unit, evidence = lines[i] if i < len(lines) else ("", 0, "", "")
                cols = st.columns([2, 1, 1])
                options = ["", *PRODUCTS]
                sku = cols[0].selectbox(f"Line {i+1} SKU", options, index=options.index(sku) if sku in options else 0, key=f"{request_id}-{i}-sku")
                qty = cols[1].number_input(f"Line {i+1} quantity", 0, 10000, max(0, min(10000, qty)), key=f"{request_id}-{i}-qty")
                units = ["", "pairs", "cartons"]
                unit = cols[2].selectbox(f"Line {i+1} unit", units, index=units.index(unit) if unit in units else 0, key=f"{request_id}-{i}-unit")
                if evidence:
                    st.text("Source: " + evidence)
                edited.append((sku, int(qty), unit))
            partial = st.checkbox("Approve partial shipment and backorder remaining pairs", key=f"{request_id}-partial")
            picked, issues, ready = review(edited, scheme, partial)
            for kind, issue in issues:
                st.warning(f"{kind} · {issue}")
            if picked:
                st.dataframe(picked, hide_index=True)
            if st.button("Confirm order and create QR", disabled=not ready):
                token = confirm(picked, scheme, issues, source, request_id)
                st.session_state.confirmed = token
                st.session_state.last_order = token
                st.rerun()

elif page == "Dispatch":
    token = st.text_input("Order reference", st.session_state.get("last_order", ""))
    if token.strip():
        pick_slip(token.strip(), show_qr=True)
    else:
        st.info("Confirm an order in the inbox or enter an existing reference.")

elif page == "Intelligence":
    with st.expander("How to use this dashboard and run the demo", expanded=True):
        st.markdown("""
1. **Order inbox** — Choose **Stock shortage** and click **Extract order lines**.
   Review the SKU, original message, carton quantity and approved scheme.
2. **Resolve the exception** — The order requests 90 pairs and 80 are available.
   Approve a partial shipment to allocate 80 and backorder 10, then confirm.
3. **Dispatch** — Open the pick slip and check that **Streamlit app URL** points
   to this deployed app. Open the verification link or scan the new QR.
4. **Verify packing** — Enter 70 pairs to see the dispatch hold. Enter 80 to
   verify dispatch. The order CSV is available in Dispatch.
5. **Return to Intelligence** — Read the deployment totals, then review the
   latest order’s pending pairs, exceptions and next action.
6. **Product master** — Search by SKU or model, or filter by category, colour
   and UK size. Download the catalogue to explore it in Excel.
        """)
    with closing(database()) as db:
        count, dispatched = db.execute("SELECT COUNT(*), COALESCE(SUM(dispatched),0) FROM orders").fetchone()
    st.caption("Exception and backlog analysis shows the latest order confirmed in this session.")
    record, complete = load(st.session_state.get("last_order", ""))
    columns = st.columns(3)
    columns[0].metric("Confirmed on this deployment", count)
    columns[1].metric("Dispatch verified on this deployment", dispatched)
    columns[2].metric("Pairs pending dispatch · latest order", sum(line["pick"] for line in record["lines"]) if record and not complete else 0)
    if record:
        reasons = Counter(kind for kind, _ in record["issues"])
        st.subheader("Exceptions at confirmation · latest order")
        if reasons:
            st.bar_chart({"Exception": list(reasons), "Count": list(reasons.values())}, x="Exception", y="Count")
        else:
            st.info("The latest order had no outstanding exceptions at confirmation.")
        backorder = sum(line["backorder"] for line in record["lines"])
        st.write(f"Backordered pairs: **{backorder}**")
        st.write("Next action: confirm replenishment for backordered lines." if backorder else "Next action: verify packing and dispatch." if not complete else "Dispatch verification is complete.")
    else:
        st.info("Confirm a sample order to see its operational impact.")

else:
    st.subheader("Product master")
    st.caption("Synthetic footwear catalogue · Prices per pair before tax")
    categories = sorted({row["category"] for row in PRODUCT_MASTER})
    colors = sorted({row["colour"] for row in PRODUCT_MASTER})
    sizes = sorted({int(row["size_uk"]) for row in PRODUCT_MASTER})
    search = st.text_input("Search SKU or model").strip().casefold()
    cols = st.columns(3)
    category = cols[0].multiselect("Category", categories)
    color = cols[1].multiselect("Colour", colors)
    size = cols[2].multiselect("UK size", sizes)
    filtered = [
        {
            "SKU": row["sku"], "Model": row["model"], "Category": row["category"],
            "Colour": row["colour"], "UK size": int(row["size_uk"]),
            "Pairs per carton": int(row["pairs_per_carton"]),
            "Price per pair (INR)": int(row["price_inr"]),
            "Available pairs": int(row["stock_pairs"]),
        }
        for row in PRODUCT_MASTER
        if search in (row["sku"] + " " + row["model"]).casefold()
        and (not category or row["category"] in category)
        and (not color or row["colour"] in color)
        and (not size or int(row["size_uk"]) in size)
    ]
    st.metric("Matching SKUs", f"{len(filtered)} of {len(PRODUCT_MASTER)}")
    if filtered:
        st.dataframe(filtered, hide_index=True, height=520)
        st.download_button("Download filtered product master", csv_order(filtered), "product-master.csv", "text/csv")
    else:
        st.info("No SKUs match these filters.")
    st.caption("Sample stock is evaluated per order. This demo does not reserve stock across orders.")
