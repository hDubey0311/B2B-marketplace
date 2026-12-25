import { Link } from 'react-router-dom';
import { Compass } from 'lucide-react';

export function NotFoundPage() {
  return (
    <div className="mx-auto max-w-lg px-6 py-24 text-center">
      <div className="editorial-card p-8 sm:p-10">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#F2EFE8] text-[#1F5C42]">
          <Compass className="h-6 w-6" />
        </div>
        <p className="text-xs font-semibold tracking-[0.14em] text-[#C45A2C] uppercase">404 Not Found</p>
        <h1 className="font-display mt-2 text-3xl font-semibold text-[#1B241E]">Off the menu</h1>
        <p className="mt-2 text-sm text-[#5A655D]">
          We could not find the page you requested. Head back to the wholesale catalog or homepage.
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <Link to="/" className="rounded-xl bg-[#1F5C42] px-5 py-2.5 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]">
            Back home
          </Link>
          <Link to="/marketplace" className="rounded-xl border border-[#E4DFD5] bg-white px-5 py-2.5 text-sm font-medium text-[#1B241E] hover:bg-[#F2EFE8]">
            Marketplace
          </Link>
        </div>
      </div>
    </div>
  );
}
