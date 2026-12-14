import { Navigate, Route, Routes } from 'react-router-dom';

import { ErrorBoundary } from './components/ErrorBoundary';
import { TopBar } from './components/TopBar';
import HotspotsPage from './pages/HotspotsPage';
import PublishPage from './pages/PublishPage';
import ScriptsPage from './pages/ScriptsPage';
import TopicsPage from './pages/TopicsPage';
import VideosPage from './pages/VideosPage';
import { StyleProvider } from './state/StyleContext';

export default function App() {
  return (
    <StyleProvider>
      <div className="min-h-screen bg-ink-950">
        <ErrorBoundary>
          <TopBar />
        </ErrorBoundary>
        <main className="mx-auto w-full max-w-[1680px] px-3 py-4 sm:px-5 sm:py-6">
          <ErrorBoundary>
            <Routes>
              <Route path="/" element={<Navigate to="/hotspots" replace />} />
              <Route path="/hotspots" element={<HotspotsPage />} />
              <Route path="/topics" element={<TopicsPage />} />
              <Route path="/scripts" element={<ScriptsPage />} />
              <Route path="/videos" element={<VideosPage />} />
              <Route path="/publish" element={<PublishPage />} />
              <Route path="*" element={<Navigate to="/hotspots" replace />} />
            </Routes>
          </ErrorBoundary>
        </main>
      </div>
    </StyleProvider>
  );
}
