import React, { useState } from 'react';
import { Menu, X } from 'lucide-react';
import { AxilLogo } from './AxilLogo';
import { LesilLogo } from './LesilLogo';
import { getPageHref } from '../utils/seo';

export type PageId = 'home' | 'studio' | 'docs' | 'toolkit' | 'whats-new';

interface NavbarProps {
  currentPage: PageId;
  onNavigate: (page: PageId) => void;
}

export function Navbar({ currentPage, onNavigate }: NavbarProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const navItems: { id: PageId; label: string }[] = [
    { id: 'home', label: 'Home' },
    { id: 'studio', label: 'Studio' },
    { id: 'docs', label: 'Docs' },
    { id: 'toolkit', label: 'Toolkit' },
    { id: 'whats-new', label: 'Changelog' }
  ];

  const handleLinkClick = (event: React.MouseEvent<HTMLAnchorElement>, page: PageId) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) {
      return;
    }
    event.preventDefault();
    onNavigate(page);
    setMobileMenuOpen(false);
  };

  return (
    <header className="sticky top-0 z-50 bg-[#edf1f7]/92 backdrop-blur-md border-b border-slate-300/40">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
        <a
          href={getPageHref('home')}
          onClick={(e) => handleLinkClick(e, 'home')}
          className="flex items-center gap-2 cursor-pointer text-left shrink-0 rounded-lg py-1"
          title="Axil & Lesil Home"
        >
          <div className="flex items-center -space-x-1">
            <AxilLogo className="w-6 h-6 object-contain" />
            <LesilLogo className="w-6 h-6 object-contain" />
          </div>
          <span className="font-bold text-base tracking-tight text-[#16202e] font-mono">Axil</span>
          <span className="text-slate-400 font-mono text-xs">+</span>
          <span className="font-bold text-base tracking-tight text-[#047857] font-mono">Lesil</span>
          <span className="text-[11px] font-mono text-[#52637a]">11.1.0</span>
        </a>

        <nav aria-label="Primary" className="hidden md:flex items-center gap-1.5 text-xs font-medium ml-auto">
          {navItems.map((item) => {
            const isCurrent = currentPage === item.id;
            return (
              <a
                key={item.id}
                href={getPageHref(item.id)}
                aria-current={isCurrent ? 'page' : undefined}
                onClick={(e) => handleLinkClick(e, item.id)}
                className={`neu-nav-link px-3.5 py-2 rounded-xl transition cursor-pointer ${
                  isCurrent
                    ? 'font-semibold'
                    : 'text-[#52637a] hover:text-[#16202e]'
                }`}
              >
                {item.label}
              </a>
            );
          })}

          <a
            href="https://github.com/irealashu/Axil"
            target="_blank"
            rel="noopener noreferrer"
            className="ml-2 px-3 py-2 rounded-xl text-xs font-medium text-[#52637a] hover:text-[#16202e] transition"
          >
            GitHub
          </a>
        </nav>

        <button
          type="button"
          onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
          className="md:hidden neu-btn p-2 rounded-xl cursor-pointer ml-auto"
          aria-label="Toggle navigation"
          aria-expanded={mobileMenuOpen}
        >
          {mobileMenuOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
        </button>
      </div>

      {mobileMenuOpen && (
        <nav aria-label="Mobile" className="md:hidden border-t border-slate-300/40 bg-[#edf1f7] px-4 py-3 space-y-1">
          {navItems.map((item) => {
            const isCurrent = currentPage === item.id;
            return (
              <a
                key={item.id}
                href={getPageHref(item.id)}
                aria-current={isCurrent ? 'page' : undefined}
                onClick={(e) => handleLinkClick(e, item.id)}
                className={`block w-full text-left px-3.5 py-2.5 rounded-xl text-sm transition cursor-pointer ${
                  isCurrent
                    ? 'neu-inset-sm text-[#0369a1] font-semibold'
                    : 'text-[#334155]'
                }`}
              >
                {item.label}
              </a>
            );
          })}
          <a
            href="https://github.com/irealashu/Axil"
            target="_blank"
            rel="noopener noreferrer"
            className="block px-3.5 py-2.5 rounded-xl text-sm text-[#52637a]"
          >
            GitHub
          </a>
        </nav>
      )}
    </header>
  );
}
