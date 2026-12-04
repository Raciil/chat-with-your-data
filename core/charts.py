"""
charts.py
Automatic chart selection: look at the shape of a result and draw a Plotly chart.
"""

import pandas as pd
import plotly.express as px

MAX_BARS = 30


def _split_columns(df: pd.DataFrame):
    """Sort the columns into numeric, date and category columns."""
    numeric, dates, categories = [], [], []
    for col in df.columns:
        series = df[col]
        if pd.api.types.is_bool_dtype(series):
            categories.append(col)
        elif pd.api.types.is_numeric_dtype(series):
            numeric.append(col)
        elif pd.api.types.is_datetime64_any_dtype(series):
            dates.append(col)
        else:
            categories.append(col)
    return numeric, dates, categories


def auto_chart(df: pd.DataFrame):
    """Return a Plotly figure suited to the result, or None if no chart fits."""
    if df is None or len(df) < 2:
        return None

    numeric, dates, categories = _split_columns(df)

    # Time series: date + number
    if dates and numeric:
        data = df.sort_values(dates[0])
        return px.line(data, x=dates[0], y=numeric[0], markers=True,
                       title=f"{numeric[0]} over {dates[0]}")

    # Comparison: category + number
    if categories and numeric:
        cat, num = categories[0], numeric[0]
        title = f"{num} by {cat}"
        if len(df) > MAX_BARS:
            title += f" (first {MAX_BARS})"
        return px.bar(df.head(MAX_BARS), x=cat, y=num, title=title)

    # Relationship: two numbers
    if len(numeric) >= 2:
        return px.scatter(df, x=numeric[0], y=numeric[1],
                          title=f"{numeric[1]} vs {numeric[0]}")

    # Distribution: one number column
    if len(numeric) == 1:
        return px.histogram(df, x=numeric[0], title=f"Distribution of {numeric[0]}")

    return None