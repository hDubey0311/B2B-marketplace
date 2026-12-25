import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ExternalLink, Save } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import { centsToDollarsInput, dollarsInputToCents } from '../../lib/format';
import { PageHeader, StatusBadge } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';

export function SupplierStorefrontPage() {
  const { user, refreshUser } = useAuth();
  const toast = useToast();
  const sup = user?.supplier;

  const [tagline, setTagline] = useState('');
  const [description, setDescription] = useState('');
  const [specialty, setSpecialty] = useState('');
  const [phone, setPhone] = useState('');
  const [deliveryFee, setDeliveryFee] = useState('0.00');
  const [freeThreshold, setFreeThreshold] = useState('');
  const [minOrder, setMinOrder] = useState('0.00');
  const [radius, setRadius] = useState('75');
  const [leadDays, setLeadDays] = useState('1');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!sup?.id) return;
    api
      .get<{ supplier?: typeof sup } & Partial<typeof sup>>(`/suppliers/${sup.id}`)
      .then((res) => {
        const s = res.supplier ?? res;
        setTagline(s.tagline || '');
        setDescription(s.description || '');
        setSpecialty(s.specialty || '');
        setPhone(s.phone || '');
        setDeliveryFee(centsToDollarsInput(s.delivery_fee_cents ?? 0) || '0.00');
        setFreeThreshold(
          s.free_delivery_threshold_cents !== null && s.free_delivery_threshold_cents !== undefined
            ? centsToDollarsInput(s.free_delivery_threshold_cents)
            : '',
        );
        setMinOrder(centsToDollarsInput(s.min_order_cents ?? 0) || '0.00');
        setRadius(String(s.service_radius_miles ?? 75));
        setLeadDays(String(s.base_lead_days ?? 1));
      })
      .catch(() => {});
  }, [sup?.id]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.patch('/suppliers/me/profile', {
        tagline: tagline.trim(),
        description: description.trim(),
        specialty: specialty.trim(),
        phone: phone.trim(),
        delivery_fee_cents: dollarsInputToCents(deliveryFee),
        free_delivery_threshold_cents: freeThreshold.trim() ? dollarsInputToCents(freeThreshold) : null,
        min_order_cents: dollarsInputToCents(minOrder),
        service_radius_miles: Math.max(0, Number.parseFloat(radius) || 0),
        base_lead_days: Math.max(0, Number.parseInt(leadDays, 10) || 1),
      });
      await refreshUser();
      toast.success('Storefront updated', 'Your delivery terms and profile are now live.');
    } catch (err) {
      toast.error('Could not save profile', errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Public Storefront"
        title={sup?.business_name || 'Supplier Profile'}
        description="Configure your public story, delivery fees, free-shipping threshold, minimum order, and service radius."
        actions={
          sup && (
            <div className="flex items-center gap-2.5">
              <StatusBadge status={sup.verification_status} />
              <Link
                to={`/suppliers/${sup.id}`}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#CFC7B8] bg-white px-3.5 py-2 text-xs font-semibold text-[#1B241E] hover:border-[#1F5C42]"
              >
                Preview Storefront <ExternalLink className="h-3.5 w-3.5" />
              </Link>
            </div>
          )
        }
      />

      <form onSubmit={handleSave} className="editorial-card max-w-3xl space-y-5 p-6 sm:p-8">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#1B241E]">Specialty</label>
            <input value={specialty} onChange={(e) => setSpecialty(e.target.value)} className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#1B241E]">Phone</label>
            <input value={phone} onChange={(e) => setPhone(e.target.value)} className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm" />
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-semibold text-[#1B241E]">Editorial Tagline</label>
          <input value={tagline} onChange={(e) => setTagline(e.target.value)} placeholder="Harvested before dawn, delivered before prep." className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm" />
        </div>

        <div>
          <label className="mb-1 block text-xs font-semibold text-[#1B241E]">About Your Operation</label>
          <textarea rows={4} value={description} onChange={(e) => setDescription(e.target.value)} className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm" />
        </div>

        <div className="grid grid-cols-2 gap-4 border-t border-[#ECE7DC] pt-5 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-semibold">Minimum Order ($)</label>
            <input type="number" step="0.01" min="0" value={minOrder} onChange={(e) => setMinOrder(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold">Delivery Fee ($)</label>
            <input type="number" step="0.01" min="0" value={deliveryFee} onChange={(e) => setDeliveryFee(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold">Free Delivery At ($)</label>
            <input type="number" step="0.01" min="0" value={freeThreshold} onChange={(e) => setFreeThreshold(e.target.value)} placeholder="Optional" className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold">Service Radius (mi)</label>
            <input type="number" step="1" min="0" value={radius} onChange={(e) => setRadius(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold">Base Lead Time (days)</label>
            <input type="number" min="0" max="30" value={leadDays} onChange={(e) => setLeadDays(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
          </div>
        </div>

        <div className="flex justify-end pt-2">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-xl bg-[#1F5C42] px-5 py-2.5 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732] disabled:opacity-50"
          >
            <Save className="h-4 w-4" />
            {saving ? 'Saving…' : 'Save Storefront'}
          </button>
        </div>
      </form>
    </div>
  );
}
