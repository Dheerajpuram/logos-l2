import os

app_path = "../frontend/src/App.js"

with open(app_path, "r") as f:
    content = f.read()

# Add state variables
content = content.replace(
    "const [partialPlotData, setPartialPlotData] = useState(null);",
    "const [partialPlotData, setPartialPlotData] = useState(null);\n  const [dashboardImages, setDashboardImages] = useState(null);\n  const [selectedImage, setSelectedImage] = useState(null);"
)

# Reset state
content = content.replace(
    "setPartialPlotData(null);",
    "setPartialPlotData(null);\n    setDashboardImages(null);\n    setSelectedImage(null);"
)

# Handle response
handle_response = """
      // Handle successful responses
      else {
        if (responseData.dashboard_images) {
          setDashboardImages(responseData.dashboard_images);
          if (responseData.answer && typeof responseData.answer === 'string') {
            setTextAnswer(responseData.answer);
          }
        } else if (responseData.plotting_warning) {"""

content = content.replace(
    """      // Handle successful responses
      else {
        if (responseData.plotting_warning) {""",
    handle_response
)

# Add JSX for dashboard
dashboard_jsx = """
          {dashboardImages && !loading && (
            <div className="mt-6 grid grid-cols-2 gap-4 h-[600px]">
              {dashboardImages.map((img, i) => (
                <div key={i} className="relative group overflow-hidden rounded-xl border border-white/20 bg-white/5 flex items-center justify-center h-full">
                  <img src={img} alt={`Dashboard Chart ${i+1}`} className="max-w-full max-h-full object-contain" />
                  <div className="absolute inset-0 bg-black/50 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center">
                    <button onClick={() => setSelectedImage(img)} className="text-white text-3xl font-bold bg-white/20 rounded-full w-12 h-12 flex items-center justify-center hover:bg-white/40 shadow-lg cursor-pointer">+</button>
                  </div>
                </div>
              ))}
            </div>
          )}
"""

content = content.replace(
    "{!loading && imagePath && (",
    dashboard_jsx + "\n          {!loading && imagePath && ("
)

# Add JSX for full screen image modal
modal_jsx = """
      {selectedImage && (
        <div className="fixed inset-0 z-50 bg-gray-900/95 flex flex-col items-center justify-center p-8 backdrop-blur-sm">
          <button onClick={() => setSelectedImage(null)} className="absolute top-6 right-6 text-white text-5xl font-light hover:text-red-400 transition-colors cursor-pointer">&times;</button>
          <img src={selectedImage} alt="Expanded Chart" className="max-w-full max-h-full object-contain rounded-xl shadow-2xl border border-white/20 bg-white/10" />
        </div>
      )}
"""

content = content.replace(
    "</main>",
    "</main>\n" + modal_jsx
)

with open(app_path, "w") as f:
    f.write(content)

print("Successfully patched App.js")
