import React from 'react';
import { PageId } from './Navbar';
import { getPageHref } from '../utils/seo';

interface FooterProps {
  onNavigate: (page: PageId) => void;
}

export function Footer({ onNavigate }: FooterProps) {
  const internalLinks: { id: PageId; label: string }[] = [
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
  };

  return (
    <footer className="border-t border-slate-300/40 mt-auto">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 flex flex-col md:flex-row items-center justify-between gap-4 text-xs font-mono text-[#52637a]">
        <div className="flex items-center gap-3">
          <a
            href={getPageHref('home')}
            onClick={(e) => handleLinkClick(e, 'home')}
            className="font-bold text-[#16202e] hover:text-[#0369a1] transition cursor-pointer"
          >
            Axil &amp; Lesil
          </a>
          <span aria-hidden="true">·</span>
          <span>v10.4.0</span>
          <span aria-hidden="true">·</span>
          <span>
            &copy; 2026{' '}
            <a
              href="https://github.com/irealashu"
              target="_blank"
              rel="noopener noreferrer"
              className="hover:text-[#0369a1] underline-offset-2 hover:underline"
            >
              Ashutosh Singh
            </a>
            {' '}(Apache 2.0)
          </span>
        </div>

        <nav aria-label="Footer" className="flex flex-wrap items-center justify-center gap-x-5 gap-y-2">
          {internalLinks.map((item) => (
            <a
              key={item.id}
              href={getPageHref(item.id)}
              onClick={(e) => handleLinkClick(e, item.id)}
              className="hover:text-[#16202e] transition"
            >
              {item.label}
            </a>
          ))}
          <span aria-hidden="true" className="hidden sm:inline text-slate-400">·</span>
          <a
            href="https://github.com/irealashu/Axil"
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-[#16202e] transition"
          >
            GitHub
          </a>
          <a
            href="https://github.com/irealashu/Axil/blob/main/CONTRIBUTING.md"
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-[#16202e] transition"
          >
            Contributing
          </a>
          <a
            href="https://github.com/irealashu/Axil/issues"
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-[#16202e] transition"
          >
            Issues
          </a>
          <a
            href="https://github.com/irealashu/Axil/blob/main/TRADEMARK.md"
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-[#16202e] transition"
          >
            Trademark
          </a>
          <a
            href="https://github.com/irealashu/Axil/blob/main/LICENSE.md"
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-[#16202e] transition"
          >
            License
          </a>
        </nav>
      </div>
    </footer>
  );
}
