import React, { useState, useEffect } from 'react';
import axios from 'axios';
import ReactMarkdown from 'react-markdown';
import './App.css';
import { Bar } from 'react-chartjs-2';
import { Chart as ChartJS, CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend } from 'chart.js';

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend);

const API_BASE_URL = "http://localhost:8000";

function App() {
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [files, setFiles] = useState([]);
  const [selectedFiles, setSelectedFiles] = useState([]);

  // State for different response types
  const [error, setError] = useState(null);
  const [textAnswer, setTextAnswer] = useState(null);
  const [chartData, setChartData] = useState(null);
  const [imagePath, setImagePath] = useState(null);
  const [plottingWarning, setPlottingWarning] = useState(null);
  const [partialPlotData, setPartialPlotData] = useState(null);

  useEffect(() => {
    const fetchFiles = async () => {
      try {
        const res = await axios.get(`${API_BASE_URL}/api/files`);
        setFiles(res.data.files);
      } catch (error) {
        console.error('Error fetching files:', error);
      }
    };
    fetchFiles();
  }, []);

  const handleQuerySubmit = async (e) => {
    e.preventDefault();
    e.stopPropagation();
    
    if (!query.trim()) {
      return;
    }
    
    setLoading(true);
    // Reset all response states
    setError(null);
    setTextAnswer(null);
    setChartData(null);
    setImagePath(null);
    setPlottingWarning(null);
    setPartialPlotData(null);

    console.log("--- Sending selected files:", selectedFiles);

    try {
      const res = await axios.post(`${API_BASE_URL}/api/ask`, { query, selected_files: selectedFiles });
      const responseData = res.data;

      // Handle errors first
      if (responseData.answer && responseData.answer.error) {
        setError(responseData.answer.error);
      } else if (responseData.error) {
        setError(responseData.error);
      } 
      // Handle successful responses
      else {
        if (responseData.plotting_warning) {
          setPlottingWarning(responseData.plotting_warning);
          setPartialPlotData(responseData.partial_plot_data);
          // Do NOT set imagePath or chartData here if there's a warning, 
          // let the 'Plot Graph Anyway' button handle it.
        } else if (responseData.image_path) {
          console.log("--- Plotting image with path:", responseData.image_path);
          setImagePath(responseData.image_path);
          if (responseData.answer && typeof responseData.answer === 'string') {
            setTextAnswer(responseData.answer);
          }
        } else if (Array.isArray(responseData.answer)) {
          const data = {
            labels: responseData.answer.map(item => item.label),
            datasets: [
              {
                label: 'Results',
                data: responseData.answer.map(item => item.value),
                backgroundColor: 'rgba(75, 192, 192, 0.6)',
              },
            ],
          };
          setChartData(data);
          setTextAnswer(`Query: ${responseData.query || query}`);
        } else if (typeof responseData.answer === 'string' && responseData.answer) {
          setTextAnswer(responseData.answer);
        } else if (responseData.answer) {
          setTextAnswer(JSON.stringify(responseData.answer, null, 2));
        }
      }
    } catch (err) {
      console.error('Error fetching data:', err);
      setError('Failed to fetch data. See console for details.');
    } finally {
      setLoading(false);
      setQuery(''); // Clear the query input after submission
    }
  };

  const handleFileChange = (e) => {
    setFile(e.target.files[0]);
  };

  const handleFileUpload = async () => {
    if (!file) return;
    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);

    try {
      await axios.post(`${API_BASE_URL}/api/upload`, formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });
      alert('File uploaded successfully');
      // Refresh file list after upload
      const res = await axios.get(`${API_BASE_URL}/api/files`);
      setFiles(res.data.files);
    } catch (error) {
      console.error('Error uploading file:', error);
      alert('Failed to upload file');
    }
    setUploading(false);
  };

  const handleCheckboxChange = (e) => {
    const { name, checked } = e.target;
    if (checked) {
      setSelectedFiles([...selectedFiles, name]);
    }
    else {
      setSelectedFiles(selectedFiles.filter(file => file !== name));
    }
  };

  const handlePlotAnyway = async () => {
    setLoading(true);
    setError(null);
    setImagePath(null);
    setChartData(null); // Clear previous chart if any
    setPlottingWarning(null); // Clear the warning
    
    try {
      const res = await axios.post(`${API_BASE_URL}/api/plot-partial`, {
        csv_data: partialPlotData,
        file_name: selectedFiles.length > 0 ? selectedFiles[0] : "extracted_data.csv", // Use first selected file name or a default
      });
      const responseData = res.data;

      if (responseData.error) {
        setError(responseData.error);
      } else if (responseData.image_path) {
        setImagePath(responseData.image_path);
        setTextAnswer(responseData.answer); // Display the summary text
      } else {
        setError("Failed to generate plot from partial data.");
      }
    } catch (err) {
      console.error('Error plotting partial data:', err);
      setError('Failed to plot graph. See console for details.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="App">
      <header className="App-header">
        <h1>LOGOS</h1>
        <h3>A BUSINESS INTELLIGENCE FRAMEWORK</h3>
      </header>
      <main>
        <div className="upload-section">
          <h2>Upload a File</h2>
          <input type="file" onChange={handleFileChange} />
          <button onClick={handleFileUpload} disabled={!file || uploading}>
            {uploading ? 'Uploading...' : 'Upload'}
          </button>
        </div>
        <div className="file-list-section">
          <h2>Available Files</h2>
          <div className="file-list">
            {files.map(file => (
              <div key={file}>
                <input
                  type="checkbox"
                  name={file}
                  onChange={handleCheckboxChange}
                />
                <label>{file}</label>
              </div>
            ))}
          </div>
        </div>
        <div className="query-section">
          <h2>Ask a Question</h2>
          <form onSubmit={handleQuerySubmit} noValidate>
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask a question..."
              disabled={loading}
            />
            <button type="submit" disabled={loading || !query.trim()}>
              {loading ? 'Loading...' : 'Ask'}
            </button>
          </form>
        </div>

        {/* --- Response Section (Text Answers) --- */}
        <div className="response-section">
          <h2>Response</h2>
          {loading && <div className="response loading">Loading...</div>}
          {error && <div className="response error"><p>{error}</p></div>}
          {!loading && !error && textAnswer && (
            <div className="response">
              <ReactMarkdown>{textAnswer}</ReactMarkdown>
            </div>
          )}
          {!loading && !error && !textAnswer && !imagePath && !chartData && (
            <div className="response placeholder">No response yet. Ask a question above.</div>
          )}
        </div>

        {/* --- Plotting/Visualization Section (Separate) --- */}
        <div className="plotting-section">
          <h2>Visualizations</h2>
          {loading && <div className="plot-response loading">Generating visualization...</div>}
          {plottingWarning && partialPlotData && !loading && (
            <div className="plot-warning">
              <p>{plottingWarning}</p>
              <button onClick={handlePlotAnyway} disabled={loading}>
                Plot Graph Anyway
              </button>
            </div>
          )}
          {!loading && imagePath && (
            <div className="plot-response">
              <img 
                src={`${imagePath}?t=${Date.now()}`}
                alt="Forecast Plot" 
                onError={(e) => {
                  console.error('Failed to load image:', imagePath);
                  // Try without cache-busting parameter first
                  const originalSrc = e.target.src.split('?')[0];
                  if (e.target.src.includes('?t=')) {
                    e.target.src = originalSrc;
                  } else {
                    // If it still fails, clear the image path from state
                    setImagePath(null);
                    e.target.style.display = 'none';
                    console.error('Image path that failed:', originalSrc);
                  }
                }}
                onLoad={() => console.log('Image loaded successfully:', imagePath)}
              />
            </div>
          )}
          {!loading && chartData && (
            <div className="plot-response">
              <Bar data={chartData} options={{ responsive: true, maintainAspectRatio: true }} />
            </div>
          )}
          {!loading && !imagePath && !chartData && !plottingWarning && (
            <div className="plot-response placeholder">No visualizations yet. Ask to plot, forecast, or query data.</div>
          )}
        </div>

      </main>
    </div>
  );
}

export default App;
