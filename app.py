from flask import Flask, render_template, request
from datetime import datetime
import csv
import os
import io
import base64

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from dotenv import load_dotenv

from webservice import extract_time_series, filter_data

load_dotenv()

app = Flask(__name__)


def load_stock_symbols(csv_path="stocks.csv"):
    """Load stock symbols and names from a CSV file."""
    symbols = []
    if not os.path.exists(csv_path):
        return symbols

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            symbol = row.get("Symbol") or row.get("symbol") or row.get("Ticker")
            name = row.get("Name") or row.get("name") or row.get("Security")
            if symbol:
                symbols.append({
                    "symbol": symbol.strip(),
                    "name": (name or "").strip()
                })
    symbols.sort(key=lambda s: s["symbol"])
    return symbols


STOCK_SYMBOLS = load_stock_symbols()


def get_api_data(symbol, function):
    """Query Alpha Vantage API for the given symbol & function."""
    import requests

    api_key = os.getenv("ALPHAVANTAGE_API_KEY")
    if not api_key:
        raise RuntimeError("ALPHAVANTAGE_API_KEY not set in environment/.env")

    if function == "TIME_SERIES_INTRADAY":
        interval = "5min"
        url = (
            f"https://www.alphavantage.co/query?"
            f"function={function}&symbol={symbol}&interval={interval}&apikey={api_key}"
        )
    else:
        url = (
            f"https://www.alphavantage.co/query?"
            f"function={function}&symbol={symbol}&apikey={api_key}"
        )

    response = requests.get(url, timeout=15)
    response.raise_for_status()
    return response.json()


def create_chart_image(filtered_data, symbol, chart_type):
    """Return a base64-encoded PNG image of the chart."""
    dates = list(filtered_data.keys())
    prices = list(filtered_data.values())

    fig, ax = plt.subplots(figsize=(10, 5))

    if chart_type == "bar":
        ax.bar(dates, prices)
    else:
        ax.plot(dates, prices)

    ax.set_title(f"{symbol} Stock Prices")
    ax.set_xlabel("Date")
    ax.set_ylabel("Closing Price (USD)")
    fig.autofmt_xdate()

    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)

    img_base64 = base64.b64encode(buf.read()).decode("ascii")
    return img_base64


TIME_SERIES_OPTIONS = {
    "intraday": "TIME_SERIES_INTRADAY",
    "daily": "TIME_SERIES_DAILY",
    "weekly": "TIME_SERIES_WEEKLY",
    "monthly": "TIME_SERIES_MONTHLY",
}


@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    chart_image = None
    selected_symbol = None

    form_values = {
        "chart_type": "line",
        "time_series": "daily",
        "start_date": "",
        "end_date": "",
    }

    if request.method == "POST":
        selected_symbol = request.form.get("symbol", "").upper().strip()
        chart_type = request.form.get("chart_type", "line")
        time_series_key = request.form.get("time_series", "daily")
        start_input = request.form.get("start_date", "")
        end_input = request.form.get("end_date", "")

        form_values.update({
            "chart_type": chart_type,
            "time_series": time_series_key,
            "start_date": start_input,
            "end_date": end_input,
        })

        if not selected_symbol:
            error = "Please choose a stock symbol."
        elif time_series_key not in TIME_SERIES_OPTIONS:
            error = "Invalid time series selection."
        elif not start_input or not end_input:
            error = "Please provide both start and end dates."
        else:
            try:
                start_date = datetime.strptime(start_input, "%Y-%m-%d")
                end_date = datetime.strptime(end_input, "%Y-%m-%d")
                if end_date < start_date:
                    error = "End date cannot be before start date."
                else:
                    api_function = TIME_SERIES_OPTIONS[time_series_key]
                    data = get_api_data(selected_symbol, api_function)
                    time_series = extract_time_series(data)
                    if not time_series:
                        error = ("Could not retrieve time series data. "
                                 "Check the symbol or try again later.")
                    else:
                        filtered_data = filter_data(time_series, start_date, end_date)
                        if not filtered_data:
                            error = "No data available for the selected date range."
                        else:
                            chart_image = create_chart_image(
                                filtered_data,
                                selected_symbol,
                                chart_type
                            )
            except ValueError:
                error = "Invalid date format. Use YYYY-MM-DD."
            except Exception as e:
                error = f"Error retrieving data: {e}"

    return render_template(
        "index.html",
        symbols=STOCK_SYMBOLS,
        chart_image=chart_image,
        selected_symbol=selected_symbol,
        error=error,
        form_values=form_values,
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)