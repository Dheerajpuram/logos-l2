import React, { useState, useEffect } from 'react';
import axios from 'axios';
import ReactMarkdown from 'react-markdown';
import './App.css';
import { Bar } from 'react-chartjs-2';
import { Chart as ChartJS, CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend } from 'chart.js';

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend);

const API_BASE_URL = "http://localhost:8000";

const Table = ({ data }) => {
  if (!data || data.length === 0) return null;
  const headers = Object.keys(data[0]);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left border-collapse">
        <thead>
          <tr className="bg-white/10 text-white font-bold uppercase text-xs">
            {headers.map(header => <th key={header} className="p-3 border border-white/10">{header}</th>)}
          </tr>
        </thead>
        <tbody>
          {data.map((row, index) => (
            <tr key={index} className="hover:bg-white/5 transition-colors border-b border-white/5">
              {headers.map(header => <td key={header} className="p-3 text-sm text-white/80">{String(row[header])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

function App() {
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [files, setFiles] = useState([]);
  const [selectedFiles, setSelectedFiles] = useState([]);
  const [error, setError] = useState(null);
  const [textAnswer, setTextAnswer] = useState(null);
  const [chartData, setChartData] = useState(null);
  const [tableData, setTableData] = useState(null);
  const [imagePath, setImagePath] = useState(null);
  const [plottingWarning, setPlottingWarning] = useState(null);
  const [partialPlotData, setPartialPlotData] = useState(null);
  const [dashboardImages, setDashboardImages] = useState(null);
  const [selectedImage, setSelectedImage] = useState(null);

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
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    setTextAnswer(null);
    setChartData(null);
    setTableData(null);
    setImagePath(null);
    setPlottingWarning(null);
    setPartialPlotData(null);
    setDashboardImages(null);
    setSelectedImage(null);

    try {
      const res = await axios.post(`${API_BASE_URL}/api/ask`, { query, selected_files: selectedFiles });
      const responseData = res.data;
      
      if (responseData.answer && responseData.answer.error) {
        setError(responseData.answer.error);
      } else if (responseData.error) {
        setError(responseData.error);
      } else {
        if (responseData.dashboard_images) {
          setDashboardImages(responseData.dashboard_images);
        }
        
        if (responseData.image_path) {
          setImagePath(responseData.image_path);
        }
        
        if (Array.isArray(responseData.answer)) {
          if (responseData.answer.length > 0 && responseData.answer[0].hasOwnProperty('label') && responseData.answer[0].hasOwnProperty('value')) {
            const data = {
              labels: responseData.answer.map(item => item.label),
              datasets: [{ 
                label: 'Results', 
                data: responseData.answer.map(item => item.value), 
                backgroundColor: 'rgba(99, 102, 241, 0.6)' 
              }]
            };
            setChartData(data);
          } else {
            setTableData(responseData.answer);
          }
        }
        
        if (responseData.answer && typeof responseData.answer === 'string') {
          setTextAnswer(responseData.answer);
        } else if (responseData.answer && !Array.isArray(responseData.answer) && typeof responseData.answer !== 'object') {
          setTextAnswer(String(responseData.answer));
        }
      }
    } catch (err) {
      setError('Failed to fetch data.');
    } finally {
      setLoading(false);
    }
  };

  const handleFileUpload = async () => {
    if (!file) return;
    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    try {
      await axios.post(`${API_BASE_URL}/api/upload`, formData, { headers: { 'Content-Type': 'multipart/form-data' } });
      const res = await axios.get(`${API_BASE_URL}/api/files`);
      setFiles(res.data.files);
      setFile(null);
      alert('Upload successful');
    } catch (error) {
      alert('Upload failed');
    }
    setUploading(false);
  };

  const handleCheckboxChange = (e) => {
    const { name, checked } = e.target;
    if (checked) setSelectedFiles([...selectedFiles, name]);
    else setSelectedFiles(selectedFiles.filter(f => f !== name));
  };

  return (
    <div className="min-h-screen bg-gray-900 text-white font-sans selection:bg-indigo-500/30">
      <header className="text-center py-12">
        <h1 className="text-6xl font-black tracking-tighter bg-clip-text text-transparent bg-gradient-to-r from-indigo-400 to-sky-400">LOGOS</h1>
        <h3 className="text-sm font-bold text-white/40 uppercase tracking-[0.5em] mt-2">Business Intelligence Framework</h3>
      </header>

      <main className="max-w-7xl mx-auto px-6 pb-24">
        <div className="grid grid-cols-1 gap-8">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            {/* File Management Section */}
            <div className="bg-white/5 backdrop-blur-xl rounded-3xl p-8 border border-white/10 shadow-2xl">
              <h2 className="text-2xl font-bold text-white mb-6 flex items-center gap-3">
                <span className="w-8 h-8 rounded-lg bg-indigo-500 flex items-center justify-center text-sm">01</span>
                Data Sources
              </h2>
              <div className="space-y-8">
                <div className="p-6 rounded-2xl bg-white/5 border border-white/5 hover:border-indigo-500/30 transition-colors">
                  <h3 className="text-xs font-black text-indigo-400 mb-4 uppercase tracking-widest">Import New Dataset</h3>
                  <input type="file" id="f-up" className="hidden" onChange={(e) => setFile(e.target.files[0])} />
                  <label htmlFor="f-up" className="block cursor-pointer p-8 border-2 border-dashed border-white/10 rounded-2xl hover:bg-white/5 hover:border-white/20 transition-all text-center group">
                    <div className="text-3xl mb-2 opacity-50 group-hover:scale-110 transition-transform">📄</div>
                    <div className="font-medium text-white/60 group-hover:text-white transition-colors">
                      {file ? file.name : "Drop CSV/Excel here or click to browse"}
                    </div>
                  </label>
                  <button 
                    onClick={handleFileUpload} 
                    disabled={!file || uploading} 
                    className="mt-4 w-full py-4 bg-indigo-600 hover:bg-indigo-500 disabled:bg-white/10 disabled:text-white/20 rounded-xl font-bold transition-all shadow-lg shadow-indigo-600/20"
                  >
                    {uploading ? "Uploading..." : "Import File"}
                  </button>
                </div>
                
                <div className="p-6 rounded-2xl bg-white/5 border border-white/5">
                  <h3 className="text-xs font-black text-sky-400 mb-4 uppercase tracking-widest">Active Repository</h3>
                  <div className="space-y-2 max-h-[300px] overflow-y-auto pr-2 custom-scrollbar">
                    {files.map(f => (
                      <div key={f} className="flex items-center justify-between p-3 hover:bg-white/5 rounded-xl transition-all group">
                        <label className="flex items-center cursor-pointer flex-1">
                          <input 
                            type="checkbox" 
                            name={f} 
                            checked={selectedFiles.includes(f)} 
                            onChange={handleCheckboxChange} 
                            className="w-5 h-5 rounded border-white/20 bg-black/40 text-indigo-500 focus:ring-indigo-500/50" 
                          />
                          <span className="ml-3 text-sm font-medium text-white/70 group-hover:text-white">{f}</span>
                        </label>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            {/* Query Interface Section */}
            <div className="bg-white/5 backdrop-blur-xl rounded-3xl p-8 border border-white/10 shadow-2xl">
              <h2 className="text-2xl font-bold text-white mb-6 flex items-center gap-3">
                <span className="w-8 h-8 rounded-lg bg-sky-500 flex items-center justify-center text-sm">02</span>
                Analyze Logic
              </h2>
              <form onSubmit={handleQuerySubmit} className="space-y-4">
                <div className="relative group">
                  <textarea 
                    value={query} 
                    onChange={(e) => setQuery(e.target.value)} 
                    placeholder="e.g., 'What are the top 5 regions by sales?' or 'Generate a dashboard for this data'" 
                    className="w-full p-6 bg-black/40 border border-white/10 rounded-2xl text-white placeholder-white/20 focus:ring-2 focus:ring-indigo-500 focus:border-transparent focus:outline-none h-[280px] transition-all resize-none shadow-inner" 
                  />
                  <div className="absolute bottom-4 right-4 text-[10px] font-bold text-white/20 uppercase tracking-widest group-focus-within:text-indigo-500/50">Natural Language Interface</div>
                </div>
                <button 
                  type="submit" 
                  disabled={loading || !query.trim()} 
                  className="w-full py-5 bg-gradient-to-r from-indigo-600 to-sky-600 hover:from-indigo-500 hover:to-sky-500 font-black rounded-2xl transition-all uppercase tracking-[0.2em] shadow-xl shadow-indigo-600/20 active:scale-[0.99]"
                >
                  {loading ? "Analyzing..." : "Execute Intelligence"}
                </button>
              </form>
            </div>
          </div>

          {/* Results Section */}
          {(error || textAnswer || tableData || imagePath || chartData || dashboardImages) && (
            <div className="bg-white/5 backdrop-blur-xl rounded-3xl p-8 border border-white/10 shadow-2xl animate-in fade-in zoom-in-95 duration-500">
              <h2 className="text-2xl font-bold text-white mb-8 border-b border-white/10 pb-4 flex items-center gap-3">
                <span className="w-8 h-8 rounded-lg bg-emerald-500 flex items-center justify-center text-sm">03</span>
                Insights Output
              </h2>
              
              {error && (
                <div className="p-6 bg-red-500/10 border border-red-500/20 rounded-2xl text-red-400 font-medium flex items-center gap-4">
                  <span className="text-2xl">⚠️</span> {error}
                </div>
              )}
              
              <div className="space-y-10">
                {textAnswer && (
                  <div className="prose prose-invert max-w-none text-white/80 leading-relaxed bg-white/5 p-8 rounded-2xl border border-white/5">
                    <ReactMarkdown>{textAnswer}</ReactMarkdown>
                  </div>
                )}

                {chartData && (
                  <div className="bg-white/5 p-8 rounded-3xl border border-white/5 shadow-inner">
                    <h3 className="text-xs font-black text-indigo-400 mb-6 uppercase tracking-widest">Visual Analysis</h3>
                    <div className="h-[400px]">
                      <Bar data={chartData} options={{ 
                        responsive: true, 
                        maintainAspectRatio: false,
                        scales: {
                          y: { grid: { color: 'rgba(255,255,255,0.05)' }, ticks: { color: 'rgba(255,255,255,0.4)' } },
                          x: { grid: { display: false }, ticks: { color: 'rgba(255,255,255,0.4)' } }
                        },
                        plugins: { legend: { labels: { color: 'rgba(255,255,255,0.8)' } } }
                      }} />
                    </div>
                  </div>
                )}

                {tableData && (
                  <div>
                    <h3 className="text-xs font-black text-emerald-400 mb-4 uppercase tracking-widest">Structured Data</h3>
                    <Table data={tableData} />
                  </div>
                )}

                {imagePath && (
                  <div className="flex flex-col items-center">
                    <h3 className="text-xs font-black text-sky-400 mb-6 uppercase tracking-widest self-start">Single Visualization</h3>
                    <div className="rounded-2xl overflow-hidden border border-white/10 bg-black/40 p-4 shadow-2xl">
                      <img src={`${API_BASE_URL}${imagePath}`} alt="Intelligence Output" className="max-w-full h-auto" />
                    </div>
                  </div>
                )}

                {dashboardImages && (
                  <div>
                    <h3 className="text-xs font-black text-indigo-400 mb-6 uppercase tracking-widest">Executive Dashboard</h3>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
                      {dashboardImages.map((img, i) => (
                        <div 
                          key={i} 
                          className="relative group overflow-hidden rounded-2xl border border-white/10 bg-black/40 flex items-center justify-center aspect-video shadow-2xl cursor-pointer"
                          onClick={() => setSelectedImage(`${API_BASE_URL}${img}`)}
                        >
                          <img src={`${API_BASE_URL}${img}`} alt={`Chart ${i+1}`} className="w-full h-full object-contain p-4 group-hover:scale-105 transition-transform duration-500" />
                          <div className="absolute inset-0 bg-indigo-600/20 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center backdrop-blur-sm">
                            <span className="px-6 py-2 bg-white text-indigo-600 font-black rounded-full text-[10px] uppercase shadow-xl transform translate-y-4 group-hover:translate-y-0 transition-transform">Expand Chart</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </main>

      {/* Full-screen Modal for Images */}
      {selectedImage && (
        <div className="fixed inset-0 z-50 bg-gray-900/95 flex flex-col items-center justify-center p-12 backdrop-blur-2xl animate-in fade-in duration-300" onClick={() => setSelectedImage(null)}>
          <button className="absolute top-10 right-10 text-white text-6xl font-thin hover:text-indigo-400 hover:rotate-90 transition-all">&times;</button>
          <img src={selectedImage} alt="Expanded Preview" className="max-w-full max-h-full object-contain rounded-2xl shadow-[0_0_100px_rgba(79,70,229,0.2)] border border-white/20" />
        </div>
      )}
    </div>
  );
}

export default App;