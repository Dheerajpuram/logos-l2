import pandas as pd
from prophet import Prophet
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import os
import uuid
import re

def detect_plotting_intent(query: str) -> bool:
    """
    Returns True only when the user explicitly wants a single plot/chart/forecast —
    NOT when the query is a detailed analytical/calculation request.
    """
    q = query.lower()

    # If the query is clearly asking for calculations/analysis → NOT a plot
    analytical_overrides = [
        "calculate", "what was", "what is the", "identify", "conduct",
        "correlation", "moving average", "rsi", "relative strength",
        "cumulative return", "ytd", "year-to-date", "percentage change",
        "sharpe", "drawdown", "regression", "statistical", "compare stocks",
        "performance metric", "volatility analysis", "risk analysis",
    ]
    if any(kw in q for kw in analytical_overrides):
        return False

    # Single-chart plotting triggers
    plotting_keywords = [
        "plot", "graph", "visualize", "bar chart", "pie chart",
        "line chart", "scatter", "chart for", "plot for",
        "forecast", "predict", "project",
    ]
    # "trend" alone should NOT trigger — only combined with explicit chart request
    return any(kw in q for kw in plotting_keywords)

def detect_dashboard_intent(query: str) -> bool:
    """
    Returns True when the user wants a multi-chart dashboard.

    Triggers on:
      - Explicit dashboard keywords ("dashboard", "overview", "full report"…)
      - Broad visualization requests ("show me", "explore", "compare") that are NOT
        asking for a single specific answer (no "what is", "top N", "total", etc.)
    """
    q = query.lower()

    # ── Hard triggers ──────────────────────────────────────────────────────────
    explicit_triggers = [
        "dashboard", "overview", "full report", "all charts", "multiple charts",
        "multi chart", "multi-chart", "summarize data", "data summary",
        "visualize data", "analyse data", "analyze data", "give me insights",
        "get insights", "explore data", "explore the data", "explore this",
        "generate a dashboard", "create a dashboard", "show a dashboard",
    ]
    if any(kw in q for kw in explicit_triggers):
        return True

    # ── Soft triggers: broad exploration phrases ────────────────────────────────
    exploratory = ["show me", "give me", "how is", "summarize", "breakdown",
                   "break down", "explore", "compare", "visualize"]

    # ── Single-answer escape hatch: user wants ONE specific fact/chart ─────────
    single_answer = [
        "forecast", "predict", "bar chart", "pie chart", "line chart",
        "scatter", "plot for", "chart for", "what is", "what are",
        "which", "how many", "total", "average", "mean", "median",
        "max", "min", "top ", "bottom ", "list ", "count ", "sum ",
    ]

    has_exploratory  = any(ph in q for ph in exploratory)
    has_single_focus = any(kw in q for kw in single_answer)

    return has_exploratory and not has_single_focus


def extract_forecast_period(query: str) -> int:
    """Extracts the forecast period in days from the user's query using regex."""
    print("--- Extracting forecast period using deterministic logic... ---")
    query = query.lower()

    # Regex to find a number followed by a time unit
    match = re.search(r'(\d+)\s*(day|week|month|year)', query)

    if match:
        num = int(match.group(1))
        unit = match.group(2)

        if 'day' in unit:
            print(f"--- Found period: {num} days ---")
            return num
        elif 'week' in unit:
            print(f"--- Found period: {num} weeks -> {num * 7} days ---")
            return num * 7
        elif 'month' in unit:
            print(f"--- Found period: {num} months -> {num * 30} days ---")
            return num * 30
        elif 'year' in unit:
            print(f"--- Found period: {num} years -> {num * 365} days ---")
            return num * 365

    # Default if no period is found
    print("--- No specific period found. Defaulting to 365 days. ---")
    return 365

def extract_chart_type(query: str) -> str:
    """Extracts the chart type from the user's query using keyword matching."""
    print("--- Extracting chart type using deterministic logic... ---")
    query = query.lower()
    if 'bar' in query:
        return 'bar'
    if 'pie' in query:
        return 'pie'
    # Default to line chart
    return 'line'

def generate_forecast_plot(df: pd.DataFrame, file_name: str, periods: int = 365) -> dict:
    """Generates a forecast plot from a DataFrame and returns the image path and summary."""
    try:
        df.columns = df.columns.str.strip()

        if 'ds' not in df.columns or 'y' not in df.columns:
            return {"error": "Required columns 'ds' and 'y' not found in the data."}

        # Attempt to convert 'ds' to datetime, handling errors
        try:
            df['ds'] = pd.to_datetime(df['ds'])
        except Exception as e:
            return {"error": f"Failed to convert 'ds' column to datetime. Ensure dates are in a recognizable format: {e}"}

        # Attempt to convert 'y' to numeric, coercing errors to NaN
        df['y'] = pd.to_numeric(df['y'], errors='coerce')
        df.dropna(subset=['y'], inplace=True)

        if df.empty:
            return {"error": "No valid numeric data found in the 'y' column after cleaning."}

        # Ensure enough data points for Prophet. Prophet usually needs at least two non-null values.
        if len(df) < 2:
            return {"error": "Insufficient data points for forecasting. At least two data points with dates and values are required."}

    except Exception as e:
        return {"error": f"Failed to preprocess data for forecasting: {e}"}

    # --- Forecasting Logic ---
    # If data is sufficient, try to run Prophet
    model_trained = False
    forecast = None
    summary = ""
    try:
        model = Prophet()
        model.fit(df)
        future = model.make_future_dataframe(periods=periods)
        forecast = model.predict(future)
        model_trained = True
        summary = f"Forecast generated for the next {periods} days. The model predicts a value of {forecast['yhat'].iloc[-1]:.2f} on {forecast['ds'].iloc[-1].strftime('%Y-%m-%d')}."
    except Exception as e:
        summary = f"Could not generate a full forecast using Prophet due to data issues: {e}. Displaying available historical data only."
        print(f"--- Prophet forecasting failed: {e} ---")

    # --- Plotting Logic (always attempt to plot available data) ---
    try:
        fig, ax = plt.subplots(figsize=(12, 6))
        if model_trained and forecast is not None:
            # Plot forecast if model was trained successfully
            fig = model.plot(forecast, ax=ax)
            ax.set_title(f"Forecast for {file_name}", fontsize=14, fontweight='bold')
            ax.set_xlabel("Date", fontsize=12)
            ax.set_ylabel("Value", fontsize=12)
        else:
            # Plot only historical data if forecasting failed
            ax.plot(df['ds'], df['y'], 'o-', label='Historical Data')
            ax.set_title(f"Historical Data for {file_name}", fontsize=14, fontweight='bold')
            ax.set_xlabel("Date", fontsize=12)
            ax.set_ylabel("Value", fontsize=12)
            ax.legend()

        plt.tight_layout()

        plot_filename = f"forecast_{uuid.uuid4()}.png"
        BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        temp_plot_dir = os.path.join(BASE_DIR, "temp_plots")
        plot_path_for_backend = os.path.join(temp_plot_dir, plot_filename)

        os.makedirs(os.path.dirname(plot_path_for_backend), exist_ok=True)

        plt.savefig(plot_path_for_backend, dpi=100, bbox_inches='tight')
        plt.close(fig)

        if not os.path.exists(plot_path_for_backend):
            return {"error": "Failed to save plot image file."}

        plot_path_for_frontend = f"/api/plots/{plot_filename}"

        return {"answer": summary, "image_path": plot_path_for_frontend}
    except Exception as e:
        plt.close('all')
        return {"error": f"Failed to generate or save plot: {e}"}