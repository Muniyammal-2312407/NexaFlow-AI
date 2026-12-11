"""Shared Pandas/NumPy/Plotly tabular analysis logic for CSV and Excel analyzers."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px

from safety.validator import scan_untrusted_document_text
from utils.helpers import to_json_safe

_REVENUE_CANDIDATES = ("revenue", "total_revenue", "sales", "total_sales", "amount", "total")
_QTY_CANDIDATES = ("quantity", "qty", "units", "units_sold", "count")
_PRICE_CANDIDATES = ("unit_price", "price", "rate")
_PRODUCT_CANDIDATES = ("product", "product_name", "item", "item_name", "sku")
_CATEGORY_CANDIDATES = ("category", "department", "segment", "region")
_DATE_CANDIDATES = ("date", "order_date", "sale_date", "timestamp", "month")


def find_matching_column(columns: list[str], candidates: tuple[str, ...]) -> str | None:
    lower_map = {str(c).lower().strip(): str(c) for c in columns}
    for cand in candidates:
        if cand in lower_map:
            return lower_map[cand]
    for col in columns:
        col_low = str(col).lower().strip()
        if any(cand in col_low for cand in candidates):
            return str(col)
    return None


def analyze_dataframe(
    df: pd.DataFrame,
    source_name: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Run complete profiling, anomaly detection, sales metrics, and Plotly charts on a DataFrame."""
    row_count, col_count = df.shape

    # Scan string cells for untrusted embedded instructions
    text_sample = " ".join(
        str(val)
        for col in df.select_dtypes(include=["object", "string"]).columns
        for val in df[col].dropna().head(200).tolist()
    )
    security_scan = scan_untrusted_document_text(text_sample, source_name=source_name)

    # Missing values
    missing_series = df.isna().sum()
    missing_by_col = {str(col): int(cnt) for col, cnt in missing_series.items() if int(cnt) > 0}
    total_missing = int(missing_series.sum())
    rows_with_missing = int(df.isna().any(axis=1).sum())

    # Duplicates
    dup_mask = df.duplicated()
    duplicate_count = int(dup_mask.sum())
    duplicate_rows = df[dup_mask].head(10).to_dict(orient="records")

    # Descriptive statistics
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    descriptive_stats: dict[str, Any] = {}
    if numeric_cols:
        desc_df = df[numeric_cols].describe().round(4)
        descriptive_stats = to_json_safe(desc_df.to_dict())

    # Domain metrics (Sales / Revenue detection)
    cols = [str(c) for c in df.columns.tolist()]
    revenue_col = find_matching_column(cols, _REVENUE_CANDIDATES)
    qty_col = find_matching_column(cols, _QTY_CANDIDATES)
    price_col = find_matching_column(cols, _PRICE_CANDIDATES)
    product_col = find_matching_column(cols, _PRODUCT_CANDIDATES)
    category_col = find_matching_column(cols, _CATEGORY_CANDIDATES)
    date_col = find_matching_column(cols, _DATE_CANDIDATES)

    working_df = df.copy()
    computed_revenue_col = revenue_col

    if revenue_col is not None:
        working_df[revenue_col] = pd.to_numeric(working_df[revenue_col], errors="coerce")
        if qty_col and price_col:
            qty_num = pd.to_numeric(working_df[qty_col], errors="coerce")
            price_num = pd.to_numeric(working_df[price_col], errors="coerce")
            working_df["_effective_revenue"] = working_df[revenue_col].fillna(qty_num * price_num)
            computed_revenue_col = "_effective_revenue"
    elif qty_col and price_col:
        working_df["_effective_revenue"] = (
            pd.to_numeric(working_df[qty_col], errors="coerce")
            * pd.to_numeric(working_df[price_col], errors="coerce")
        )
        computed_revenue_col = "_effective_revenue"

    sales_metrics: dict[str, Any] = {}
    charts: list[dict[str, Any]] = []

    if computed_revenue_col and computed_revenue_col in working_df.columns:
        rev_series = working_df[computed_revenue_col].dropna()
        raw_rev_series = (
            working_df[revenue_col].dropna()
            if revenue_col and revenue_col in working_df.columns
            else rev_series
        )
        sales_metrics["revenue_column"] = revenue_col or "derived (quantity * unit_price)"
        sales_metrics["total_revenue"] = round(float(raw_rev_series.sum()), 2)
        sales_metrics["effective_total_revenue_with_derived"] = round(float(rev_series.sum()), 2)
        sales_metrics["average_sales"] = round(float(raw_rev_series.mean()), 2) if len(raw_rev_series) else 0.0
        sales_metrics["median_sales"] = round(float(raw_rev_series.median()), 2) if len(raw_rev_series) else 0.0
        sales_metrics["max_single_sale"] = round(float(raw_rev_series.max()), 2) if len(raw_rev_series) else 0.0
        sales_metrics["min_single_sale"] = round(float(raw_rev_series.min()), 2) if len(raw_rev_series) else 0.0

    if product_col:
        agg_dict: dict[str, tuple[str, str]] = {}
        if revenue_col and revenue_col in working_df.columns:
            agg_dict["total_revenue"] = (revenue_col, "sum")
        elif computed_revenue_col and computed_revenue_col in working_df.columns:
            agg_dict["total_revenue"] = (computed_revenue_col, "sum")
        if qty_col and qty_col in working_df.columns:
            working_df[qty_col] = pd.to_numeric(working_df[qty_col], errors="coerce")
            agg_dict["total_units"] = (qty_col, "sum")
        agg_dict["transactions"] = (product_col, "count")

        prod_grouped = (
            working_df.dropna(subset=[product_col])
            .groupby(product_col, as_index=False)
            .agg(**agg_dict)
        )
        sort_col = "total_revenue" if "total_revenue" in prod_grouped.columns else "transactions"
        prod_grouped = prod_grouped.sort_values(by=sort_col, ascending=False).reset_index(drop=True)

        if not prod_grouped.empty:
            top_row = prod_grouped.iloc[0].to_dict()
            sales_metrics["top_selling_product"] = {
                "product": str(top_row[product_col]),
                "revenue": round(float(top_row.get("total_revenue", 0.0)), 2),
                "units": int(top_row.get("total_units", 0)) if pd.notna(top_row.get("total_units")) else None,
                "transactions": int(top_row.get("transactions", 0)),
            }
            if "total_units" in prod_grouped.columns:
                by_units = prod_grouped.sort_values(by="total_units", ascending=False).iloc[0]
                sales_metrics["top_product_by_units"] = {
                    "product": str(by_units[product_col]),
                    "units": int(by_units["total_units"]),
                }
            sales_metrics["product_breakdown"] = to_json_safe(prod_grouped.to_dict(orient="records"))

            y_field = "total_revenue" if "total_revenue" in prod_grouped.columns else "transactions"
            fig_prod = px.bar(
                prod_grouped.head(10),
                x=product_col,
                y=y_field,
                color=y_field,
                title=f"Top Products by {y_field.replace('_', ' ').title()}",
                color_continuous_scale="Blues",
            )
            fig_prod.update_layout(
                paper_bgcolor="white",
                plot_bgcolor="#F8FAFC",
                font={"color": "#202938"},
                margin=dict(l=20, r=20, t=50, b=20),
            )
            charts.append({"title": "Top Products Breakdown", "plotly_json": fig_prod.to_json()})

    if category_col and (revenue_col or (computed_revenue_col and computed_revenue_col in working_df.columns)):
        rev_field = revenue_col if (revenue_col and revenue_col in working_df.columns) else computed_revenue_col
        cat_df = (
            working_df.dropna(subset=[category_col])
            .groupby(category_col, as_index=False)[rev_field]
            .sum()
            .sort_values(by=rev_field, ascending=False)
        )
        if not cat_df.empty:
            sales_metrics["category_breakdown"] = to_json_safe(cat_df.to_dict(orient="records"))
            fig_cat = px.pie(
                cat_df,
                names=category_col,
                values=rev_field,
                title=f"Revenue Share by {category_col.title()}",
                hole=0.4,
            )
            fig_cat.update_layout(paper_bgcolor="white", font={"color": "#202938"})
            charts.append({"title": f"Revenue by {category_col.title()}", "plotly_json": fig_cat.to_json()})

    if date_col and (revenue_col or (computed_revenue_col and computed_revenue_col in working_df.columns)):
        rev_field = revenue_col if (revenue_col and revenue_col in working_df.columns) else computed_revenue_col
        parsed_dates = pd.to_datetime(working_df[date_col], errors="coerce")
        trend_df = working_df.assign(_parsed_date=parsed_dates).dropna(subset=["_parsed_date", rev_field])
        if not trend_df.empty:
            trend_grouped = (
                trend_df.groupby("_parsed_date", as_index=False)[rev_field]
                .sum()
                .sort_values("_parsed_date")
            )
            fig_trend = px.line(
                trend_grouped,
                x="_parsed_date",
                y=rev_field,
                markers=True,
                title="Sales Revenue Trend Over Time",
                labels={"_parsed_date": date_col.title(), rev_field: "Revenue"},
            )
            fig_trend.update_traces(line_color="#243B64")
            fig_trend.update_layout(paper_bgcolor="white", plot_bgcolor="#F8FAFC", font={"color": "#202938"})
            charts.append({"title": "Sales Trend", "plotly_json": fig_trend.to_json()})

    if total_missing > 0:
        miss_df = pd.DataFrame(
            [{"column": col, "missing_count": cnt} for col, cnt in missing_by_col.items()]
        )
        fig_miss = px.bar(
            miss_df,
            x="column",
            y="missing_count",
            title="Missing Values by Column",
            color_discrete_sequence=["#E6A23C"],
        )
        fig_miss.update_layout(paper_bgcolor="white", plot_bgcolor="#F8FAFC", font={"color": "#202938"})
        charts.append({"title": "Missing Values Breakdown", "plotly_json": fig_miss.to_json()})

    data = to_json_safe(
        {
            "row_count": row_count,
            "column_count": col_count,
            "columns": cols,
            "dtypes": {str(col): str(dtype) for col, dtype in df.dtypes.items()},
            "total_missing_values": total_missing,
            "rows_with_missing": rows_with_missing,
            "missing_by_column": missing_by_col,
            "duplicate_count": duplicate_count,
            "duplicate_rows_sample": duplicate_rows,
            "descriptive_stats": descriptive_stats,
            "sales_metrics": sales_metrics,
            "preview_rows": df.head(15).to_dict(orient="records"),
            "untrusted_content_scan": security_scan,
        }
    )
    return data, charts
