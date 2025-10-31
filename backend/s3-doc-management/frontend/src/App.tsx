import { BrowserRouter, Routes, Route, Link, Navigate } from 'react-router-dom';
import { Upload, FolderOpen } from 'lucide-react';
import { UploadPage } from './pages/UploadPage';
import { BrowsePage } from './pages/BrowsePage';

function App() {
  return (
    <BrowserRouter>
      <div className="min-h-screen bg-gray-50">
        <nav className="bg-white shadow-sm border-b border-gray-200">
          <div className="max-w-7xl mx-auto px-4">
            <div className="flex items-center justify-between h-16">
              <div className="flex items-center gap-8">
                <h1 className="text-xl font-bold text-gray-900">S3 Document Manager</h1>

                <div className="flex gap-4">
                  <Link
                    to="/upload"
                    className="flex items-center gap-2 px-4 py-2 rounded-lg hover:bg-gray-100 transition-colors"
                  >
                    <Upload className="h-4 w-4" />
                    Upload
                  </Link>
                  <Link
                    to="/browse"
                    className="flex items-center gap-2 px-4 py-2 rounded-lg hover:bg-gray-100 transition-colors"
                  >
                    <FolderOpen className="h-4 w-4" />
                    Browse
                  </Link>
                </div>
              </div>
            </div>
          </div>
        </nav>

        <Routes>
          <Route path="/" element={<Navigate to="/upload" replace />} />
          <Route path="/upload" element={<UploadPage />} />
          <Route path="/browse" element={<BrowsePage />} />
        </Routes>
      </div>
    </BrowserRouter>
  );
}

export default App;
