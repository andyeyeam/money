import os
import json
import hashlib
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from parser import load_file, categorise, CATEGORIES

CACHE_FILE = "transactions.parquet"
IMPORTED_FILES_LOG = "imported_files.json"


def load_imported_log() -> dict:
    if os.path.exists(IMPORTED_FILES_LOG):
        with open(IMPORTED_FILES_LOG) as f:
            return json.load(f)
    return {}


def save_imported_log(log: dict):
    with open(IMPORTED_FILES_LOG, "w") as f:
        json.dump(log, f, indent=2)


def file_hash(uploaded_file) -> str:
    uploaded_file.seek(0)
    digest = hashlib.md5(uploaded_file.read()).hexdigest()
    uploaded_file.seek(0)
    return digest

st.set_page_config(
    page_title="Money - Transaction Analyser",
    page_icon="£",
    layout="wide",
)

# ── Styles ───────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .metric-card {
        background: #1e1e2e;
        border-radius: 12px;
        padding: 20px;
        border: 1px solid #313244;
    }
    .stDataFrame { font-size: 13px; }
</style>
""", unsafe_allow_html=True)


# ── Session state ────────────────────────────────────────────────────────────
_rules_hash = hashlib.md5(json.dumps(CATEGORIES, sort_keys=True).encode()).hexdigest()

if "transactions" not in st.session_state:
    if os.path.exists(CACHE_FILE):
        st.session_state.transactions = pd.read_parquet(CACHE_FILE)
    else:
        st.session_state.transactions = pd.DataFrame()
    st.session_state.rules_hash = None  # force re-categorise on first load

if st.session_state.get("rules_hash") != _rules_hash and not st.session_state.transactions.empty:
    st.session_state.transactions["category"] = st.session_state.transactions["description"].apply(categorise)
    st.session_state.transactions.to_parquet(CACHE_FILE, index=False)
    st.session_state.rules_hash = _rules_hash


# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("Money")
    st.caption("Bank Transaction Analyser")
    st.divider()

    uploaded = st.file_uploader(
        "Upload bank statement",
        type=["pdf", "csv", "xlsx", "xls"],
        accept_multiple_files=True,
        help="Supports PDF bank statements and CSV/Excel exports",
    )

    if uploaded:
        imported_log = load_imported_log()
        frames = []
        for f in uploaded:
            fhash = file_hash(f)
            if fhash in imported_log:
                st.info(f"{f.name}: already imported — skipped")
                continue
            with st.spinner(f"Parsing {f.name}..."):
                parsed = load_file(f)
            if not parsed.empty:
                frames.append(parsed)
                imported_log[fhash] = f.name
                st.success(f"{f.name}: {len(parsed):,} transactions")
            else:
                st.warning(f"{f.name}: no transactions found")

        if frames:
            existing = st.session_state.transactions
            all_frames = ([existing] if not existing.empty else []) + frames
            combined = pd.concat(all_frames, ignore_index=True)
            combined = combined.drop_duplicates(subset=["date", "description", "amount"])
            combined = combined.sort_values("date").reset_index(drop=True)
            st.session_state.transactions = combined
            combined.to_parquet(CACHE_FILE, index=False)
            save_imported_log(imported_log)
            st.success(f"Saved — {len(combined):,} transactions total")

    st.divider()

    if not st.session_state.transactions.empty:
        df_all = st.session_state.transactions
        min_date = df_all["date"].min().date()
        max_date = df_all["date"].max().date()

        date_range = st.date_input(
            "Date range",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )

        account_types = st.multiselect(
            "Show",
            options=["Income", "Spending"],
            default=["Income", "Spending"],
        )

        include_transfers = st.toggle("Include Transfers", value=False)
        exclude_outliers = st.toggle("Exclude Outliers (>£15,000)", value=True)

        all_cats = sorted(df_all["category"].unique().tolist())
        selected_cats = st.multiselect(
            "Categories",
            options=all_cats,
            default=all_cats,
        )

        st.divider()
        st.caption(f"Total: {len(df_all):,} transactions")
        if st.button("Clear all data", type="secondary"):
            st.session_state.transactions = pd.DataFrame()
            for f in (CACHE_FILE, IMPORTED_FILES_LOG):
                if os.path.exists(f):
                    os.remove(f)
            st.rerun()


# ── Main content ─────────────────────────────────────────────────────────────
if st.session_state.transactions.empty:
    st.title("Money — Transaction Analyser")
    st.info("Upload a bank statement PDF or CSV using the sidebar to get started.")
    st.stop()


# Apply filters
df = st.session_state.transactions.copy()

if len(date_range) == 2:
    start, end = date_range
    df = df[(df["date"].dt.date >= start) & (df["date"].dt.date <= end)]

if "Income" not in account_types:
    df = df[df["direction"] != "In"]
if "Spending" not in account_types:
    df = df[df["direction"] != "Out"]

df = df[df["category"].isin(selected_cats)]

if not include_transfers:
    df = df[df["category"] != "Transfers"]

OUTLIER_THRESHOLD = 15_000
outliers = df[df["amount"].abs() >= OUTLIER_THRESHOLD]
if exclude_outliers:
    df = df[df["amount"].abs() < OUTLIER_THRESHOLD]

if df.empty:
    st.warning("No transactions match your current filters.")
    st.stop()


# ── KPI row ──────────────────────────────────────────────────────────────────
total_in = df[df["amount"] > 0]["amount"].sum()
total_out = df[df["amount"] < 0]["amount"].sum()
net = total_in + total_out

months = max(1, (df["date"].max() - df["date"].min()).days / 30.44)
avg_monthly_in = total_in / months
avg_monthly_out = abs(total_out) / months

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Total Income", f"£{total_in:,.2f}")
col2.metric("Total Spending", f"£{abs(total_out):,.2f}")
col3.metric("Net", f"£{net:,.2f}", delta=f"£{net:,.2f}")
col4.metric("Avg Monthly In", f"£{avg_monthly_in:,.2f}")
col5.metric("Avg Monthly Out", f"£{avg_monthly_out:,.2f}")

st.divider()


# ── Monthly overview ─────────────────────────────────────────────────────────
df["month"] = df["date"].dt.to_period("M").dt.to_timestamp()

monthly = df.groupby("month").apply(
    lambda g: pd.Series({
        "income": g[g["amount"] > 0]["amount"].sum(),
        "spending": abs(g[g["amount"] < 0]["amount"].sum()),
        "net": g["amount"].sum(),
    }),
    include_groups=False,
).reset_index()

outlier_label = f"Outliers ({len(outliers)})" if not outliers.empty else "Outliers"
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["Monthly Overview", "Spending by Category", "Transactions", "Trends", outlier_label, "Drill Down"])

with tab1:
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Bar(x=monthly["month"], y=monthly["income"], name="Income", marker_color="#4ade80", opacity=0.8),
        secondary_y=False,
    )
    fig.add_trace(
        go.Bar(x=monthly["month"], y=monthly["spending"], name="Spending", marker_color="#f87171", opacity=0.8),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(x=monthly["month"], y=monthly["net"], name="Net", line=dict(color="#60a5fa", width=2), mode="lines+markers"),
        secondary_y=True,
    )
    fig.update_layout(
        title="Monthly Income vs Spending",
        barmode="group",
        height=450,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        yaxis_title="Amount (£)",
        yaxis2_title="Net (£)",
    )
    st.plotly_chart(fig, use_container_width=True)

    col_a, col_b = st.columns(2)
    with col_a:
        fig2 = px.line(monthly, x="month", y="net", title="Net Cashflow Over Time",
                       color_discrete_sequence=["#60a5fa"])
        fig2.add_hline(y=0, line_dash="dash", line_color="gray")
        fig2.update_layout(height=300, yaxis_title="Net (£)")
        st.plotly_chart(fig2, use_container_width=True)

    with col_b:
        fig3 = px.bar(monthly.tail(12), x="month", y=["income", "spending"],
                      title="Last 12 Months",
                      barmode="group",
                      color_discrete_map={"income": "#4ade80", "spending": "#f87171"})
        fig3.update_layout(height=300, yaxis_title="Amount (£)")
        st.plotly_chart(fig3, use_container_width=True)


with tab2:
    spending = df[df["amount"] < 0].copy()
    spending["abs_amount"] = spending["amount"].abs()

    cat_totals = spending.groupby("category")["abs_amount"].sum().sort_values(ascending=False).reset_index()
    cat_totals.columns = ["category", "total"]

    col_a, col_b = st.columns(2)
    with col_a:
        fig4 = px.pie(cat_totals, values="total", names="category",
                      title="Spending by Category (all time)",
                      hole=0.4,
                      color_discrete_sequence=px.colors.qualitative.Set3)
        fig4.update_layout(height=400)
        st.plotly_chart(fig4, use_container_width=True)

    with col_b:
        fig5 = px.bar(cat_totals, x="total", y="category", orientation="h",
                      title="Total Spending per Category",
                      color="total",
                      color_continuous_scale="Reds_r")
        fig5.update_layout(height=400, yaxis={"categoryorder": "total ascending"},
                           xaxis_title="Amount (£)", yaxis_title="",
                           coloraxis_showscale=False)
        st.plotly_chart(fig5, use_container_width=True)

    # Monthly category breakdown
    cat_monthly = spending.groupby(["month", "category"])["abs_amount"].sum().reset_index()
    fig6 = px.bar(cat_monthly, x="month", y="abs_amount", color="category",
                  title="Monthly Spending by Category",
                  color_discrete_sequence=px.colors.qualitative.Set3)
    fig6.update_layout(height=400, yaxis_title="Amount (£)", xaxis_title="")
    st.plotly_chart(fig6, use_container_width=True)

    # Top merchants
    st.subheader("Top Merchants")
    top_merchants = (
        spending.groupby("description")["abs_amount"]
        .agg(["sum", "count"])
        .sort_values("sum", ascending=False)
        .head(20)
        .reset_index()
    )
    top_merchants.columns = ["Merchant", "Total Spent (£)", "Transactions"]
    top_merchants["Total Spent (£)"] = top_merchants["Total Spent (£)"].map("£{:,.2f}".format)
    st.dataframe(top_merchants, use_container_width=True, hide_index=True)


with tab3:
    st.subheader(f"Transactions ({len(df):,})")

    search = st.text_input("Search description", placeholder="e.g. Waitrose, Netflix...")
    if search:
        mask = df["description"].str.contains(search, case=False, na=False)
        df_view = df[mask]
    else:
        df_view = df

    # Category re-assignment
    col_a, col_b = st.columns([3, 1])
    with col_b:
        if st.button("Recategorise selected"):
            st.info("Select rows and choose a category below to reassign.")

    display = df_view[["date", "description", "amount", "direction", "category"]].copy()
    display["date"] = display["date"].dt.strftime("%d/%m/%Y")
    display["amount"] = display["amount"].map(lambda x: f"£{x:,.2f}" if x > 0 else f"-£{abs(x):,.2f}")

    st.dataframe(
        display,
        use_container_width=True,
        hide_index=True,
        column_config={
            "date": st.column_config.TextColumn("Date", width="small"),
            "description": st.column_config.TextColumn("Description", width="large"),
            "amount": st.column_config.TextColumn("Amount", width="small"),
            "direction": st.column_config.TextColumn("In/Out", width="small"),
            "category": st.column_config.TextColumn("Category", width="medium"),
        },
    )


with tab4:
    # Rolling 3-month average spending
    monthly_spend = monthly.set_index("month")["spending"]
    rolling = monthly_spend.rolling(3, min_periods=1).mean().reset_index()
    rolling.columns = ["month", "rolling_avg"]

    fig7 = go.Figure()
    fig7.add_trace(go.Bar(x=monthly["month"], y=monthly["spending"], name="Monthly Spending",
                          marker_color="#f87171", opacity=0.6))
    fig7.add_trace(go.Scatter(x=rolling["month"], y=rolling["rolling_avg"],
                              name="3-month avg", line=dict(color="#fbbf24", width=2)))
    fig7.update_layout(title="Spending Trend (3-month rolling average)",
                       height=350, yaxis_title="Amount (£)")
    st.plotly_chart(fig7, use_container_width=True)

    # Income sources
    income = df[df["amount"] > 0].copy()
    if not income.empty:
        income_sources = income.groupby("description")["amount"].sum().sort_values(ascending=False).head(15).reset_index()
        income_sources.columns = ["Source", "Total (£)"]
        fig8 = px.bar(income_sources, x="Total (£)", y="Source", orientation="h",
                      title="Top Income Sources",
                      color="Total (£)", color_continuous_scale="Greens")
        fig8.update_layout(height=350, yaxis={"categoryorder": "total ascending"},
                           yaxis_title="", coloraxis_showscale=False)
        st.plotly_chart(fig8, use_container_width=True)

    # Day of week spending
    df["weekday"] = df["date"].dt.day_name()
    weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    dow = (
        df[df["amount"] < 0]
        .groupby("weekday")["amount"]
        .apply(lambda x: abs(x.sum()))
        .reindex(weekday_order)
        .reset_index()
    )
    dow.columns = ["Day", "Total Spent"]
    fig9 = px.bar(dow, x="Day", y="Total Spent", title="Total Spending by Day of Week",
                  color="Total Spent", color_continuous_scale="Blues_r")
    fig9.update_layout(height=300, coloraxis_showscale=False)
    st.plotly_chart(fig9, use_container_width=True)


with tab5:
    if outliers.empty:
        st.info("No outlier transactions found (threshold: £15,000).")
    else:
        st.subheader(f"Transactions >= £15,000 ({len(outliers):,})")
        if exclude_outliers:
            st.caption("These transactions are currently excluded from all charts and totals.")
        else:
            st.caption("These transactions are currently included in all charts and totals.")

        out_in = outliers[outliers["amount"] > 0]["amount"].sum()
        out_spend = outliers[outliers["amount"] < 0]["amount"].sum()
        c1, c2, c3 = st.columns(3)
        c1.metric("Outlier Income", f"£{out_in:,.2f}")
        c2.metric("Outlier Spending", f"£{abs(out_spend):,.2f}")
        c3.metric("Outlier Net", f"£{out_in + out_spend:,.2f}")

        display_out = outliers[["date", "description", "amount", "direction", "category"]].copy()
        display_out = display_out.sort_values("amount", key=lambda s: s.abs(), ascending=False)
        display_out["date"] = display_out["date"].dt.strftime("%d/%m/%Y")
        display_out["amount"] = display_out["amount"].map(lambda x: f"£{x:,.2f}" if x > 0 else f"-£{abs(x):,.2f}")
        st.dataframe(
            display_out,
            use_container_width=True,
            hide_index=True,
            column_config={
                "date": st.column_config.TextColumn("Date", width="small"),
                "description": st.column_config.TextColumn("Description", width="large"),
                "amount": st.column_config.TextColumn("Amount", width="small"),
                "direction": st.column_config.TextColumn("In/Out", width="small"),
                "category": st.column_config.TextColumn("Category", width="medium"),
            },
        )


with tab6:
    spending_only = df[df["amount"] < 0].copy()
    spending_only["abs_amount"] = spending_only["amount"].abs()
    spending_only["month"] = spending_only["date"].dt.to_period("M").dt.to_timestamp()
    spending_only["month_label"] = spending_only["date"].dt.strftime("%b %Y")

    # ── Level 1: monthly totals ───────────────────────────────────────────────
    monthly_drill = (
        spending_only.groupby(["month", "month_label"])["abs_amount"]
        .sum()
        .reset_index()
        .sort_values("month")
    )

    fig_drill = px.bar(
        monthly_drill,
        x="month_label",
        y="abs_amount",
        title="Monthly Spending — select a month to drill in",
        color="abs_amount",
        color_continuous_scale="Reds_r",
        labels={"abs_amount": "Spending (£)", "month_label": "Month"},
    )
    fig_drill.update_layout(height=350, coloraxis_showscale=False, xaxis_title="")
    st.plotly_chart(fig_drill, use_container_width=True)

    # ── Month selector ────────────────────────────────────────────────────────
    month_options = monthly_drill["month_label"].tolist()
    default_month_idx = len(month_options) - 1  # most recent

    selected_month_label = st.selectbox(
        "Select month",
        options=month_options,
        index=default_month_idx,
    )

    month_data = spending_only[spending_only["month_label"] == selected_month_label]
    month_total = month_data["abs_amount"].sum()

    st.markdown(f"### {selected_month_label} — £{month_total:,.2f} total spending")

    # ── Level 2: category breakdown for selected month ────────────────────────
    cat_drill = (
        month_data.groupby("category")["abs_amount"]
        .agg(total="sum", count="count")
        .sort_values("total", ascending=False)
        .reset_index()
    )
    cat_drill["pct"] = (cat_drill["total"] / month_total * 100).round(1)

    col_a, col_b = st.columns(2)
    with col_a:
        fig_cat = px.pie(
            cat_drill,
            values="total",
            names="category",
            hole=0.4,
            color_discrete_sequence=px.colors.qualitative.Set3,
        )
        fig_cat.update_layout(height=320, margin=dict(t=20, b=20))
        st.plotly_chart(fig_cat, use_container_width=True)

    with col_b:
        display_cat = cat_drill.copy()
        display_cat["total"] = display_cat["total"].map("£{:,.2f}".format)
        display_cat["pct"] = display_cat["pct"].map("{:.1f}%".format)
        display_cat.columns = ["Category", "Total", "Transactions", "% of Month"]
        st.dataframe(display_cat, use_container_width=True, hide_index=True)

    # ── Level 3: transactions for selected month + category ───────────────────
    st.markdown("#### Drill into a category")
    cat_options = ["All categories"] + cat_drill["category"].tolist()
    selected_cat = st.selectbox("Select category", options=cat_options, label_visibility="collapsed")

    if selected_cat == "All categories":
        txn_data = month_data
    else:
        txn_data = month_data[month_data["category"] == selected_cat]

    st.caption(f"{len(txn_data)} transactions · £{txn_data['abs_amount'].sum():,.2f}")

    display_txn = txn_data[["date", "description", "abs_amount", "category"]].copy()
    display_txn = display_txn.sort_values("abs_amount", ascending=False)
    display_txn["date"] = display_txn["date"].dt.strftime("%d/%m/%Y")
    display_txn["abs_amount"] = display_txn["abs_amount"].map("£{:,.2f}".format)
    display_txn.columns = ["Date", "Description", "Amount", "Category"]
    st.dataframe(display_txn, use_container_width=True, hide_index=True)
