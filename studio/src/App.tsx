import React, { useState, useEffect } from 'react';
import { Navbar, PageId } from './components/Navbar';
import { Footer } from './components/Footer';
import { HomePage } from './pages/HomePage';
import { DeveloperStudioPage } from './pages/DeveloperStudioPage';
import { DocsPage } from './pages/DocsPage';
import { ToolkitPage } from './pages/ToolkitPage';
import { WhatsNewPage } from './pages/WhatsNewPage';
import { FULL_SCRIPT_TEXT } from './scriptText';
import { decodeShareableCode, usePageSeo } from './utils/seo';

interface ParsedRoute {
  page: PageId;
  sharedCode?: string;
}

function resolveSegmentToPage(segment: string): PageId {
  const clean = segment.replace(/^\/+|\/+$/g, '').toLowerCase();
  if (clean === 'studio' || clean === 'playground') return 'studio';
  if (clean === 'docs' || clean === 'documentation' || clean === 'spec' || clean === 'specification') return 'docs';
  if (clean === 'toolkit' || clean === 'download' || clean === 'install' || clean === 'toolchain' || clean === 'tests') {
    return 'toolkit';
  }
  if (clean === 'whats-new' || clean === 'new' || clean === 'changelog') return 'whats-new';
  return 'home';
}

function parseLocationRoute(): ParsedRoute {
  const rawHash = window.location.hash.replace(/^#\/?/, '').trim();
  const [hashPathPart, hashQueryPart] = rawHash.split('?');

  const params = new URLSearchParams(hashQueryPart || window.location.search.replace(/^\?/, ''));
  const encodedCode = params.get('code');
  const decodedCode = encodedCode ? decodeShareableCode(encodedCode) : null;

  if (hashPathPart) {
    return {
      page: resolveSegmentToPage(hashPathPart.split('/')[0]),
      sharedCode: decodedCode ?? undefined
    };
  }

  const pathSegment = window.location.pathname.replace(/^\/+|\/+$/g, '').split('/').pop() || '';
  const pathPage = resolveSegmentToPage(pathSegment);

  if (decodedCode) {
    return { page: 'studio', sharedCode: decodedCode };
  }

  return { page: pathPage };
}

export default function App() {
  const initialRoute = parseLocationRoute();
  const [currentPage, setCurrentPage] = useState<PageId>(initialRoute.page);
  const [activeStudioCode, setActiveStudioCode] = useState<string | undefined>(initialRoute.sharedCode);
  const [activeStudioTitle, setActiveStudioTitle] = useState<string | undefined>(
    initialRoute.sharedCode ? 'Shared Snippet' : undefined
  );

  usePageSeo(currentPage);

  useEffect(() => {
    const handleHashChange = () => {
      const next = parseLocationRoute();
      setCurrentPage(next.page);
      if (next.sharedCode) {
        setActiveStudioCode(next.sharedCode);
        setActiveStudioTitle('Shared Snippet');
      }
    };
    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, []);

  const handleNavigate = (page: PageId) => {
    setCurrentPage(page);
    window.location.hash = page === 'home' ? '/' : `/${page}`;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleLoadExampleToStudio = (code: string, title?: string) => {
    setActiveStudioCode(code);
    setActiveStudioTitle(title);
    handleNavigate('studio');
  };

  const handleDownloadScript = () => {
    const blob = new Blob([FULL_SCRIPT_TEXT], { type: 'application/x-sh' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'setup_axil.sh';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="min-h-screen bg-[#edf1f7] text-[#16202e] flex flex-col font-sans selection:bg-sky-200 selection:text-sky-950">
      <Navbar
        currentPage={currentPage}
        onNavigate={handleNavigate}
      />

      <main className="flex-1 flex flex-col">
        {currentPage === 'home' && (
          <HomePage onNavigate={handleNavigate} />
        )}
        {currentPage === 'studio' && (
          <DeveloperStudioPage
            initialStudioCode={activeStudioCode}
            initialStudioTitle={activeStudioTitle}
          />
        )}
        {currentPage === 'docs' && (
          <DocsPage onLoadExampleToPlayground={handleLoadExampleToStudio} />
        )}
        {currentPage === 'toolkit' && (
          <ToolkitPage onDownloadScript={handleDownloadScript} />
        )}
        {currentPage === 'whats-new' && (
          <WhatsNewPage />
        )}
      </main>

      <Footer onNavigate={handleNavigate} />
    </div>
  );
}
