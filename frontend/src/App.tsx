import { useEffect } from 'react';
import { BrowserRouter, Link, Route, Routes, useLocation } from 'react-router';
import { Boundary, Loading, Problem } from '@/components/Feedback';
import Header from '@/components/Header';
import PropertyAgentChat from '@/components/PropertyAgentChat';
import { AppProvider, useApp } from '@/context/AppContext';
import { ChatProvider } from '@/context/ChatContext';
import HomePage from '@/pages/HomePage';
import PropertyPage from '@/pages/PropertyPage';
import VisitsPage from '@/pages/VisitsPage';

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Shell />
      </BrowserRouter>
    </AppProvider>
  );
}

function Shell() {
  const { health, unreachable, checkHealth, mode } = useApp();
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0); // new browsers return a promise, which an effect must not return
  }, [pathname]);

  return (
    <div className="flex min-h-screen flex-col">
      <Header />
      <main className="page flex-1 py-8">
        {health ? (
          // Each source of listings has its own conversation, so the mode is part of the identity
          <ChatProvider key={mode}>
            <Boundary key={pathname}>
              <Routes>
                <Route path="/" element={<HomePage />} />
                <Route path="/search" element={<HomePage />} />
                <Route path="/properties/:id" element={<PropertyPage />} />
                <Route path="/appointments" element={<VisitsPage />} />
                <Route path="*" element={<NoPage />} />
              </Routes>
            </Boundary>
            <PropertyAgentChat />
          </ChatProvider>
        ) : unreachable ? (
          <Problem code="network" onRetry={checkHealth} />
        ) : (
          <Loading />
        )}
      </main>
      <Footer />
    </div>
  );
}

function NoPage() {
  const { t } = useApp();
  return (
    <div className="py-16 text-center">
      <h1 className="mb-4 text-2xl font-bold">{t.common.noPage}</h1>
      <Link to="/" className="link">
        {t.common.backToSearch}
      </Link>
    </div>
  );
}

function Footer() {
  const { health, t } = useApp();
  return (
    <footer className="border-t border-secondary-200 bg-white">
      {/* The space below keeps the links out of the way of the chat button */}
      <div className="page flex flex-wrap items-center justify-between gap-x-6 gap-y-2 pb-24 pt-6 text-sm text-secondary-600">
        <p>
          © {new Date().getFullYear()} {t.title}
        </p>
        <nav className="flex gap-6">
          {health?.dashboard && (
            <a href="/dashboard" className="link">
              {t.footer.dashboard}
            </a>
          )}
          <a href="/api/docs" className="link">
            {t.footer.api}
          </a>
        </nav>
      </div>
    </footer>
  );
}
