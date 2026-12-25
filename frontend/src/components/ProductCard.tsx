import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BadgeCheck, Leaf, MapPin, Plus, ShoppingBasket } from 'lucide-react';
import type { Product } from '../types/api';
import { formatMoney, getCategoryIllustration } from '../lib/format';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { useToast } from '../context/ToastContext';
import { errorMessage } from '../lib/api';

export function ProductCard({ product }: { product: Product }) {
  const { user } = useAuth();
  const { addItem } = useCart();
  const toast = useToast();
  const navigate = useNavigate();
  const [adding, setAdding] = useState(false);

  const imgSrc = getCategoryIllustration(product.category_slug || product.category_name);
  const tiers = [...(product.price_tiers || [])].sort((a, b) => a.unit_price_cents - b.unit_price_cents);
  const bestTier = tiers.length > 0 ? tiers[0] : null;
  const inStock = product.stock_qty >= product.moq;
  const isOrganic = Boolean(product.is_organic);
  const isLocal = Boolean(product.is_local);

  const handleQuickAdd = async () => {
    if (!user) {
      navigate(`/login?next=${encodeURIComponent(`/products/${product.id}`)}`);
      return;
    }
    if (user.role !== 'restaurant') {
      navigate(`/products/${product.id}`);
      return;
    }
    setAdding(true);
    try {
      await addItem(product.id, product.moq);
      toast.success('Added to cart', `${product.moq} × ${product.name}`);
    } catch (err) {
      toast.error('Could not add item', errorMessage(err));
    } finally {
      setAdding(false);
    }
  };

  return (
    <article className="editorial-card editorial-card-hover flex h-full flex-col overflow-hidden">
      <Link to={`/products/${product.id}`} className="group relative block overflow-hidden bg-[#F2EFE8]">
        <img
          src={imgSrc}
          alt={product.name}
          loading="lazy"
          className="h-40 w-full object-cover transition duration-300 group-hover:scale-[1.03]"
        />
        <div className="absolute top-2.5 left-2.5 flex flex-wrap gap-1.5">
          {isOrganic && (
            <span className="inline-flex items-center gap-1 rounded-full bg-[#1F5C42]/92 px-2 py-0.5 text-[11px] font-medium text-[#FAF8F4]">
              <Leaf className="h-3 w-3" /> Organic
            </span>
          )}
          {isLocal && (
            <span className="inline-flex items-center gap-1 rounded-full bg-[#FAF8F4]/95 px-2 py-0.5 text-[11px] font-medium text-[#1B241E]">
              <MapPin className="h-3 w-3 text-[#C45A2C]" /> Local
            </span>
          )}
        </div>
        {bestTier && bestTier.unit_price_cents < product.base_price_cents && (
          <span className="tabular-nums absolute right-2.5 bottom-2.5 rounded-full bg-[#C45A2C] px-2.5 py-0.5 text-[11px] font-semibold text-[#FAF8F4] shadow-sm">
            From {formatMoney(bestTier.unit_price_cents)}
          </span>
        )}
      </Link>

      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-center justify-between gap-2 text-[11px] font-medium text-[#5A655D]">
          <Link
            to={`/suppliers/${product.supplier_id}`}
            className="inline-flex min-w-0 items-center gap-1 truncate hover:text-[#1F5C42]"
          >
            <span className="truncate">{product.supplier_name || 'Verified Supplier'}</span>
            {product.supplier_verification_status === 'verified' && (
              <BadgeCheck className="h-3.5 w-3.5 shrink-0 text-[#1F5C42]" />
            )}
          </Link>
          <span className="tabular-nums shrink-0 uppercase">{product.sku}</span>
        </div>

        <Link to={`/products/${product.id}`} className="mt-1.5 line-clamp-2 text-[15px] font-semibold leading-snug text-[#1B241E] hover:text-[#1F5C42]">
          {product.name}
        </Link>

        <p className="mt-1 text-xs text-[#5A655D]">
          {product.pack_size ? `${product.pack_size} · ` : ''}
          {product.unit} · MOQ <span className="tabular-nums font-medium text-[#1B241E]">{product.moq}</span>
        </p>

        <div className="mt-auto flex items-end justify-between gap-3 pt-4">
          <div>
            <p className="tabular-nums font-display text-lg font-semibold leading-none text-[#1B241E]">
              {formatMoney(product.base_price_cents)}
            </p>
            <p className="mt-1 text-[11px] text-[#5A655D]">
              per {product.unit}
              {!inStock && <span className="ml-1.5 font-medium text-[#B33A2B]">• Low/Out</span>}
            </p>
          </div>

          {user?.role === 'restaurant' ? (
            <button
              type="button"
              disabled={!inStock || adding}
              onClick={handleQuickAdd}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-[#1F5C42] px-3 py-2 text-xs font-semibold text-[#FAF8F4] transition hover:bg-[#174732] disabled:cursor-not-allowed disabled:opacity-45"
              aria-label={`Add ${product.moq} ${product.name} to cart`}
            >
              {adding ? (
                <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-[#FAF8F4]/40 border-t-[#FAF8F4]" />
              ) : (
                <Plus className="h-3.5 w-3.5" />
              )}
              Add
            </button>
          ) : (
            <Link
              to={`/products/${product.id}`}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] px-3 py-2 text-xs font-semibold text-[#1B241E] transition hover:border-[#1F5C42] hover:text-[#1F5C42]"
            >
              <ShoppingBasket className="h-3.5 w-3.5" /> View
            </Link>
          )}
        </div>
      </div>
    </article>
  );
}
