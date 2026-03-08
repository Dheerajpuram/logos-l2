import pandas as pd
from prophet import Prophet
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import os
import uuid
import re
import io
from PyPDF2 import PdfReader
from langchain_google_genai import ChatGoogleGenerativeAI

def _extract_csv_from_text(text: str) -> str:
    """Uses an LLM to find and format time-series data from raw text."""
    llm = ChatGoogleGenerativeAI(model="gemini-2.5-pro", google_api_key=os.getenv("GEMINI_API_KEY"))
    prompt = f"""
    You are a data extraction expert. Your task is to find time-series data within the following text and format it as a CSV with two columns: 'ds' (for dates) and 'y' (for a numeric value).
    The 'ds' column must be in YYYY-MM-DD format.
    If you cannot find any clear time-series data, return an empty string.

    Text:
    ---
    {text}
    ---

    CSV Data:
    """
    try:
        response = llm.invoke(prompt)
        csv_data = response.content.strip()
        # Clean the response to remove markdown
        if csv_data.startswith("```csv"):
            csv_data = csv_data[len("```csv"):].strip()
        if csv_data.endswith("```"):
            csv_data = csv_data[:-len("```")]
        return csv_data
    except Exception as e:
        print(f"--- Error during LLM data extraction: {e} ---")
        return ""

def answer_from_forecast(query: str, file_path: str) -> dict:
    """Generates a forecast from a CSV or PDF file."""
    print(f"--- Forecasting requested for file: {file_path} ---")

    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    temp_plot_dir = os.path.join(BASE_DIR, "temp_plots")

    try:
        if file_path.endswith('.csv'):
            df = pd.read_csv(file_path, encoding='utf-8-sig', sep=',', engine='python')
            print("--- CSV Data Head ---")
            print(df.head())
            print("--- CSV Columns ---")
            print(df.columns)
            print("--- CSV Columns (raw) ---")
            print(repr(df.columns))
            df.columns = df.columns.str.strip()
        elif file_path.endswith('.pdf'):
            print("--- PDF file detected. Attempting experimental data extraction. ---")
            with open(file_path, 'rb') as f:
                reader = PdfReader(f)
                raw_text = ' '.join([page.extract_text() for page in reader.pages])
            
            csv_data = _extract_csv_from_text(raw_text)
            if not csv_data:
                return {"error": "Could not find or parse time-series data from the PDF."}
            
            print("--- AI-extracted CSV data: ---")
            print(csv_data)
            df = pd.read_csv(io.StringIO(csv_data))
        else:
            return {"error": "Unsupported file type for forecasting. Please use a CSV or PDF."}

        df['ds'] = pd.to_datetime(df['ds'])
    except Exception as e:
        return {"error": f"Error reading or parsing the data file: {e}. Please ensure the file is a valid CSV or a PDF with clear time-series data."}

    # Initialize and fit the model
    model = Prophet()
    model.fit(df)

    # Make a future dataframe for 365 days
    future = model.make_future_dataframe(periods=365)
    forecast = model.predict(future)

    # Plot the forecast
    fig = model.plot(forecast)
    plt.title(f"Forecast for {os.path.basename(file_path)}")
    plt.xlabel("Date")
    plt.ylabel("Value")

    # Save the plot to a unique file in the temp_plots directory
    plot_filename = f"forecast_{uuid.uuid4()}.png"
    plot_path_for_backend = os.path.join(temp_plot_dir, plot_filename)
    os.makedirs(temp_plot_dir, exist_ok=True)
    plt.savefig(plot_path_for_backend)
    plt.close(fig)

    # The path accessible by the frontend
    plot_path_for_frontend = f"/api/plots/{plot_filename}"

    # Generate a summary of the forecast
    summary = f"Forecast generated for the next 365 days. The model predicts a value of {forecast['yhat'].iloc[-1]:.2f} on {forecast['ds'].iloc[-1].strftime('%Y-%m-%d')}."

    return {"answer": summary, "image_path": plot_path_for_frontend}
