"""Zippto Night Owl dashboard. Run from the repository root: streamlit run dashboard/app.py"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

DATA = Path(__file__).resolve().parent.parent / "data"
LAUNCH = pd.Timestamp("2026-09-28")
CITY = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru", "mumbai": "Mumbai",
        "bombay": "Mumbai", "gurugram": "Gurugram", "gurgaon": "Gurugram", "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
GROUPS = {"control": "Paid delivery", "free_delivery": "Free delivery"}
COLORS = {"Paid delivery": "#7C8DA6", "Free delivery": "#D98E04", "Day": "#7C8DA6", "Night": "#27366B"}


@st.cache_data(show_spinner="Cleaning order data...")
def load():
    """Same cleaning rules as zippto_order_analysis.ipynb."""
    o = pd.read_csv(DATA / "orders.csv.gz", usecols=[
        "order_id", "customer_id", "store_id", "city", "created_at", "source_system", "status", "gmv",
        "discount", "delivery_fee", "promised_minutes", "delivered_minutes", "is_test"])
    o = o.drop_duplicates("order_id")
    o = o[~o.is_test].copy()
    o["city"] = o.city.str.strip().str.lower().map(CITY)
    ts = pd.to_datetime(o.created_at.str.strip().str.rstrip("Z"), format="mixed")
    o["ts"] = ts + pd.to_timedelta(np.where(o.source_system == "legacy_pos", 330, 0), unit="m")  # UTC to IST
    o["date"] = o.ts.dt.normalize()
    o["daypart"] = np.where(o.ts.dt.hour < 4, "Night", "Day")

    users = pd.read_csv(DATA / "experiment_assignment.csv", usecols=["customer_id", "experiment_group"])
    users = users.merge(pd.read_csv(DATA / "customers.csv", usecols=["customer_id", "city"]), on="customer_id")
    users["group"] = users.experiment_group.map(GROUPS)
    o["group"] = o.customer_id.map(users.set_index("customer_id").group)

    costs = json.loads((DATA / "cost_sheet.json").read_text())
    rider = pd.read_csv(DATA / "cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
    stores = pd.read_csv(DATA / "stores.csv")
    done = o.status == "DELIVERED"
    o["net_revenue"] = np.where(done, costs["gross_margin_on_goods"] * (o.gmv - o.discount) + o.delivery_fee, 0)
    o["rider_cost"] = np.where(done, o.ts.dt.hour.map(rider), 0)
    o["packaging"] = np.where(done, costs["packaging_cost_per_order"], 0)
    o["variable"] = o.net_revenue - o.rider_cost - o.packaging
    night = done & (o.daypart == "Night") & (o.ts >= LAUNCH) & o.store_id.isin(stores.store_id[stores.night_enabled])
    size = o[night].groupby(["store_id", "date"]).order_id.transform("size")
    o["store_cost"] = 0.0
    o.loc[night, "store_cost"] = costs["night_store_cost_per_store_per_night_inr"] / size
    o["contribution"] = o.variable - o.store_cost
    return o.drop(columns=["created_at", "source_system", "is_test"]), users


def chart(fig, where=st):
    fig.update_layout(margin=dict(l=10, r=10, t=50, b=10), legend_title_text="", xaxis_title=None)
    where.plotly_chart(fig, width="stretch")


def cards(items):
    for col, (label, value) in zip(st.columns(len(items)), items):
        col.metric(label, value, border=True)


def money(v):
    sign, v = ("−" if v < 0 else ""), abs(v)
    if v >= 1e7: return f"{sign}₹{v / 1e7:.2f} cr"
    if v >= 1e5: return f"{sign}₹{v / 1e5:.2f} lakh"
    return f"{sign}₹{v:,.2f}"


def bar(df, x, y, title, **kw):
    return px.bar(df, x=x, y=y, title=title, color_discrete_map=COLORS,
                  color_discrete_sequence=["#27366B"], **kw)


st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")
try:
    orders, users = load()
except (FileNotFoundError, KeyError, ValueError) as e:
    st.error(f"Could not load the data from {DATA}. Check that all files are present. Details: {e}")
    st.stop()

st.sidebar.header("Filters")
all_cities = sorted(orders.city.unique())
cities = st.sidebar.multiselect("City", all_cities, default=all_cities)
lo, hi = orders.date.min().date(), orders.date.max().date()
dates = st.sidebar.date_input("Date range", (lo, hi), min_value=lo, max_value=hi)
st.sidebar.caption(f"Night delivery launched {LAUNCH:%d %b %Y}. Test orders are excluded.")
if len(dates) != 2:
    st.info("Choose an end date to continue.")
    st.stop()
start, end = map(pd.Timestamp, dates)
f = orders[orders.city.isin(cities) & orders.date.between(start, end)]
d = f[f.status == "DELIVERED"]
if d.empty:
    st.warning("No delivered orders match. Select a city or widen the date range.")
    st.stop()
late = d.delivered_minutes > d.promised_minutes
refunds = -f.loc[f.status == "REFUNDED", "gmv"].sum()

st.title("Night Owl: is free delivery worth it?")
cards([("Order records", f"{len(f):,}"), ("Delivered orders", f"{len(d):,}"), ("Total GMV", money(d.gmv.sum())),
       ("Average order value", money(d.gmv.mean())), ("Late deliveries", f"{late.mean():.2%}")])
tabs = st.tabs(["Free vs paid delivery", "Overview", "Cities", "Delivery", "Repeat orders", "Financials"])

with tabs[0]:
    begin = max(start, LAUNCH)
    u = users[users.city.isin(cities)].set_index("customer_id")[["group"]].copy()
    if end < LAUNCH or u.group.nunique() < 2:
        st.info("The experiment started on 28 September 2026. Include later dates to compare the groups.")
    else:
        post = d[d.date >= begin]
        night = post[post.daypart == "Night"]
        u["Night orders"] = night.groupby("customer_id").size()
        u["All orders"] = post.groupby("customer_id").size()
        u["Tried night ordering"] = (u["Night orders"] >= 1).astype(float)
        u["2+ night orders"] = (u["Night orders"] >= 2).astype(float)
        u["GMV (₹)"] = post.groupby("customer_id").gmv.sum()
        u["Variable contribution (₹)"] = post.groupby("customer_id").variable.sum()
        u = u.fillna(0)
        stats = u.groupby("group").agg(["mean", "var", "count"])
        rows = []
        for m in u.columns.drop("group"):
            a, b = stats.loc["Paid delivery", m], stats.loc["Free delivery", m]
            gap = b["mean"] - a["mean"]
            half = 1.96 * np.sqrt(a["var"] / a["count"] + b["var"] / b["count"])
            verdict = "Higher" if gap > half else "Lower" if gap < -half else "No clear difference"
            rows.append([m, a["mean"], b["mean"], gap, gap - half, gap + half, verdict])
        res = pd.DataFrame(rows, columns=["Per assigned user", "Paid", "Free", "Difference",
                                          "95% CI low", "95% CI high", "Free vs paid"])
        st.caption(f"All assigned customers, including non-buyers, from {begin:%d %b} to {end:%d %b %Y}. "
                   "Paid users were charged ₹25 on night orders.")
        st.dataframe(res.round(3), hide_index=True, width="stretch")

        week = (night.date - LAUNCH).dt.days // 7 + 1
        wk = night.groupby([week.rename("Week"), "group"]).size().rename("orders").reset_index()
        first = LAUNCH + pd.to_timedelta((wk.Week - 1) * 7, unit="D")
        wk = wk[(first >= begin) & (first + pd.Timedelta(days=6) <= end)]  # complete weeks only
        wk["Night orders per user"] = wk.orders / wk.group.map(u.group.value_counts())
        if wk.empty:
            st.info("Select at least one complete week after launch to see the weekly trend.")
        else:
            fig = px.line(wk, x="Week", y="Night orders per user", color="group", markers=True,
                          color_discrete_map=COLORS, title="Does the lift last? Night orders per user by week")
            fig.update_yaxes(rangemode="tozero")
            chart(fig)
            st.caption("Week numbers count from launch. Lines that meet mean the early lift has faded.")

with tabs[1]:
    daily = d.groupby(["date", "daypart"]).agg(Orders=("order_id", "size"), GMV=("gmv", "sum")).reset_index()
    for col, y in zip(st.columns(2), ["Orders", "GMV"]):
        chart(px.line(daily, x="date", y=y, color="daypart", color_discrete_map=COLORS, title=f"Daily {y}"), col)
    status = f.status.value_counts().rename_axis("Status").reset_index(name="Records")
    chart(bar(status, "Status", "Records", "Order records by status"))

with tabs[2]:
    city = d.assign(late=late * 100).groupby("city").agg(
        Orders=("order_id", "size"), GMV=("gmv", "sum"), AOV=("gmv", "mean"),
        Late=("late", "mean"), Customers=("customer_id", "nunique")).reset_index()
    left, right = st.columns(2)
    chart(bar(city, "city", "Orders", "Delivered orders by city"), left)
    chart(bar(city, "city", "GMV", "GMV by city (₹)"), right)
    st.dataframe(city.rename(columns={"city": "City", "GMV": "GMV (₹)", "AOV": "AOV (₹)", "Late": "Late %"}).round(2),
                 hide_index=True, width="stretch")

with tabs[3]:
    diff = d.delivered_minutes - d.promised_minutes
    cards([("Early", f"{(diff < 0).mean():.2%}"), ("On time", f"{(diff == 0).mean():.2%}"),
           ("Late", f"{(diff > 0).mean():.2%}"), ("Average minutes", f"{d.delivered_minutes.mean():.2f}"),
           ("Average promise", f"{d.promised_minutes.mean():.2f}")])
    x = d.assign(Late=late * 100, Week=d.date.dt.to_period("W").dt.start_time)
    left, right = st.columns(2)
    chart(bar(x.groupby("city", as_index=False).Late.mean(), "city", "Late", "Late % by city"), left)
    chart(px.line(x.groupby(["Week", "daypart"], as_index=False).Late.mean(), x="Week", y="Late",
                  color="daypart", color_discrete_map=COLORS, title="Weekly late %"), right)

with tabs[4]:
    n = d.groupby("customer_id").size()
    cards([("Customers", f"{len(n):,}"), ("Repeat customers (2+ orders)", f"{(n >= 2).sum():,}"),
           ("Repeat rate", f"{(n >= 2).mean():.2%}"), ("Orders per customer", f"{n.mean():.2f}")])
    bands = pd.cut(n, [0, 1, 3, 6, 10, np.inf], labels=["1", "2–3", "4–6", "7–10", "11+"])
    dist = bands.value_counts(sort=False).rename_axis("Orders").reset_index(name="Customers")
    chart(bar(dist, "Orders", "Customers", "Customers by number of delivered orders"))
    rows = []
    for (part, group), x in d.groupby(["daypart", "group"]):
        c = x.groupby("customer_id").size()
        rows.append([part, group, (c >= 2).mean() * 100])
    rep = pd.DataFrame(rows, columns=["Time", "Group", "Repeat rate %"])
    chart(bar(rep, "Time", "Repeat rate %", "Repeat rate among buyers", color="Group", barmode="group"))
    st.caption("Buyers chose to order, so group differences here are descriptive. "
               "Use the first tab for the randomised comparison. Repeat rates depend on the length of the date range.")

with tabs[5]:
    before = d.contribution.sum()
    cards([("Net revenue", money(d.net_revenue.sum())), ("Discounts", money(d.discount.sum())),
           ("Delivery fees", money(d.delivery_fee.sum())), ("Refunds", money(refunds))])
    cards([("Contribution before refunds", money(before)), ("After deducting refunds in full", money(before - refunds)),
           ("Per delivered order, before refunds", money(before / len(d)))])
    cols = {"net_revenue": "Net revenue", "rider_cost": "Rider", "packaging": "Packaging",
            "store_cost": "Night store", "contribution": "Contribution"}
    unit = d.groupby(["daypart", "group"])[list(cols)].mean().rename(columns=cols).reset_index()
    chart(bar(unit, "daypart", "Contribution", "Contribution per delivered order (₹)", color="group", barmode="group"))
    st.dataframe(unit.rename(columns={"daypart": "Time", "group": "Group"}).round(2), hide_index=True, width="stretch")
    st.caption("Net revenue = 22% × (GMV − discount) + delivery fee. Contribution subtracts rider cost, ₹7 packaging "
               "and ₹2,300 per night store per night. It is not profit: overheads and cancellation costs are not in the data.")
