import React from 'react';
import { PageId } from './Navbar';

interface FooterProps {
  onNavigate: (page: PageId) => void;
}

export function Footer({ onNavigate }: FooterProps) {
  return (
    <footer className="border-t border-slate-300/40 mt-auto">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs font-mono text-[#52637a]">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => onNavigate('home')}
            className="font-bold text-[#16202e] hover:text-[#0369a1] transition cursor-pointer"
          >
            Axil
          </button>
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

        <div className="flex items-center gap-5">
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
            href="https://github.com/irealashu/Axil/blob/main/LICENSE.md"
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-[#16202e] transition"
          >
            License
          </a>
        </div>
      </div>
    </footer>
  );
}
