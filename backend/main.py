import os
import shutil
import time
from typing import List, Dict, Any, Union
from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from router import route_query
from csv_handler import answer_from_csv
from rag_handler import answer_from_rag
from sql_handler import answer_from_sql
from utils import detect_plotting_intent, detect_dashboard_intent, generate_forecast_plot, extract_forecast_period, extract_chart_type
from fastapi.staticfiles import StaticFiles
import pandas as pd
import io

load_dotenv()

app = FastAPI(
    title="LOGOS - A Business Intelligence Framework",
    description="A conversational business intelligence agent that can query and analyze data from multiple sources.",
    version="1.0.0",
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows all origins
    allow_credentials=True,
    allow_methods=["*"],  # Allows all methods
    allow_headers=["*"],  # Allows all headers
)

# Pydantic model for partial plot data
class PartialPlotData(BaseModel):
    csv_data: str
    file_name: str

# --- Pydantic Models ---
class Query(BaseModel):
    query: str
    selected_files: list[str] = []

class UploadResponse(BaseModel):
    filename: str
    path: str

class AskResponse(BaseModel):
    source: str
    answer: Union[str, List[Dict[str, Any]], Dict[str, Any], None] = None
    query: str | None = None
    image_path: str | None = None
    dashboard_images: List[str] | None = None

# --- API Endpoints ---
@app.get("/", tags=["General"], summary="Root endpoint")
def read_root():
    """Returns a simple hello world message."""
    return {"Hello": "World"}

# Get the directory of the current file
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")
PLOTS_DIR = os.path.join(BASE_DIR, "temp_plots")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(PLOTS_DIR, exist_ok=True)

# Mount static files directory for plots
app.mount("/api/plots", StaticFiles(directory=PLOTS_DIR), name="plots")

@app.get("/api/files", tags=["Data"], summary="List files in the data directory")
def list_files():
    """Lists all files in the data directory."""
    files = [f for f in os.listdir(DATA_DIR) if os.path.isfile(os.path.join(DATA_DIR, f))]
    return {"files": files}

@app.get("/api/key", tags=["Debugging"], summary="Get Gemini API Key")
def get_key():
    """Returns the configured Gemini API key (for debugging purposes)."""
    return {"api_key": os.getenv("GEMINI_API_KEY")}

@app.post("/api/upload", response_model=UploadResponse, tags=["Data"], summary="Upload a file")
async def upload_file(file: UploadFile = File(...)):
    """Uploads a file to the data directory."""
    file_path = os.path.join(DATA_DIR, file.filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    return {"filename": file.filename, "path": file_path}

@app.post("/api/plot-partial", response_model=AskResponse, tags=["AI"], summary="Generate plot from partial CSV data")
def plot_partial(data: PartialPlotData):
    """Generates a plot from partially extracted CSV data."""
    print(f"--- Received request to plot partial data for: {data.file_name} ---")
    try:
        df = pd.read_csv(io.StringIO(data.csv_data))
        forecast_result = generate_forecast_plot(df, data.file_name)
        if "error" in forecast_result:
            return {"error": forecast_result["error"]}
        return {"source": "RAG (Partial)", "answer": forecast_result["answer"], "image_path": forecast_result["image_path"]}
    except Exception as e:
        return {"error": f"Error generating plot from partial data: {e}"}

@app.post("/api/ask", response_model=AskResponse, tags=["AI"], summary="Ask a question")
def ask(query: Query):
    """Routes a natural language query to the appropriate data source and returns an answer."""
    start_time = time.time()
    print(f"--- Received query: {query.query} ---")
    print(f"--- Selected files: {query.selected_files} ---")
    
    plotting_intent = detect_plotting_intent(query.query)
    dashboard_intent = detect_dashboard_intent(query.query)
    
    # Get the raw routing result
    raw_source = route_query(query.query, query.selected_files)
    
    # Sanitize the source to handle verbose or slightly incorrect model outputs
    source = raw_source.split()[0].strip().upper()
    # Remove any non-alphabetic characters
    source = ''.join(filter(str.isalpha, source))

    periods = extract_forecast_period(query.query) if plotting_intent else 365
    chart_type = extract_chart_type(query.query) if plotting_intent else 'line'
    
    print(f"--- Routed to: {source} (Raw: '{raw_source}') ---")
    print(f"--- Plotting intent detected: {plotting_intent} ---")
    print(f"--- Dashboard intent detected: {dashboard_intent} ---")

    result = {}
    if source == "CSV":
        result = answer_from_csv(query.query, query.selected_files, plotting_intent, dashboard_intent, periods, chart_type)
    elif source == "RAG":
        result = answer_from_rag(query.query, query.selected_files, plotting_intent)
    elif source == "SQL":
        result = {"answer": answer_from_sql(query.query)} # SQL handler has a different return format
    else:
        result = {"answer": "Could not determine the data source for this query."}

    # Final response assembly
    response = {"source": source, "query": query.query, "answer": None, "image_path": None, "dashboard_images": None}
    if "error" in result:
        response["answer"] = {"error": result["error"]}
    else:
        response["answer"] = result.get("answer")
        response["image_path"] = result.get("image_path")
        response["dashboard_images"] = result.get("dashboard_images")
        
    end_time = time.time()
    duration = end_time - start_time
    print(f"--- Query processed in: {duration:.2f} seconds ---")
        
    return response
