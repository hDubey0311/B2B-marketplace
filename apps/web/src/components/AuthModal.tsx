import { useState } from 'react';
import { Phone, ShieldCheck, X } from 'lucide-react';
import { api, setToken } from '../api';

interface DemoAccount {
  id: number;
  full_name: string;
  role: string;
  phone?: string;
  buyer_name?: string;
  gst_registered?: number;
  supplier_name?: string;
  is_first_party?: number;
}

export function AuthModal({
  demoAccounts,
  onSuccess,
  onClose,
}: {
  demoAccounts: DemoAccount[];
  onSuccess: () => Promise<void>;
  onClose: () => void;
}) {
  const [phone, setPhone] = useState('+919820000001');
  const [otp, setOtp] = useState('');
  const [otpSent, setOtpSent] = useState(false);
  const [sandboxHint, setSandboxHint] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const handleRequestOtp = async () => {
    setBusy(true);
    setErr('');
    try {
      const res = await api('/auth/otp/request', { method: 'POST', body: JSON.stringify({ phone }) });
      setOtpSent(true);
      if (res.sandbox_otp) setSandboxHint(res.sandbox_otp);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async () => {
    setBusy(true);
    setErr('');
    try {
      const res = await api('/auth/otp/verify', { method: 'POST', body: JSON.stringify({ phone, otp }) });
      setToken(res.token);
      await onSuccess();
      onClose();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleGoogleSandbox = async () => {
    setBusy(true);
    setErr('');
    try {
      const res = await api('/auth/google', {
        method: 'POST',
        body: JSON.stringify({ email: 'rohit@spicecourtmumbai.in', full_name: 'Rohit Sharma', role: 'buyer' }),
      });
      setToken(res.token);
      await onSuccess();
      onClose();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDemo = async (id: number) => {
    setBusy(true);
    setErr('');
    try {
      const res = await api('/auth/demo-login', { method: 'POST', body: JSON.stringify({ user_id: id }) });
      setToken(res.token);
      await onSuccess();
      onClose();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()} style={{ maxWidth: 640 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 20 }}>Sign in to PantryBridge India</h2>
            <p style={{ margin: '4px 0 0', fontSize: 13, color: 'var(--muted)' }}>
              Phone OTP (WhatsApp/SMS), Google Sign-In, or instant role preview
            </p>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>

        {err && <div className="badge badge-danger" style={{ padding: '8px 12px', marginBottom: 12, width: '100%' }}>{err}</div>}

        <div className="row-form" style={{ marginBottom: 16 }}>
          <div className="card" style={{ padding: 14 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: 13, marginBottom: 8 }}>
              <Phone size={15} color="var(--brand)" /> Phone Number + OTP
            </div>
            <div className="field">
              <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+91 98200 00001" />
            </div>
            {!otpSent ? (
              <button className="btn btn-primary btn-full btn-sm" disabled={busy} onClick={handleRequestOtp}>
                Send WhatsApp / SMS OTP
              </button>
            ) : (
              <>
                <div className="field">
                  <input value={otp} onChange={(e) => setOtp(e.target.value)} placeholder="6-digit OTP" />
                </div>
                {sandboxHint && <div style={{ fontSize: 11.5, color: 'var(--brand)', marginBottom: 8 }}>Sandbox OTP: <strong>{sandboxHint}</strong></div>}
                <button className="btn btn-primary btn-full btn-sm" disabled={busy} onClick={handleVerifyOtp}>
                  Verify & Sign In
                </button>
              </>
            )}
          </div>

          <div className="card" style={{ padding: 14, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: 13, marginBottom: 8 }}>
                <ShieldCheck size={15} color="var(--brand)" /> One-Tap Google Sign-In
              </div>
              <p style={{ margin: '0 0 12px', fontSize: 12.5, color: 'var(--muted)' }}>
                Sign in securely with your Google workspace account for instant catalog browsing and procurement.
              </p>
            </div>
            <button className="btn btn-outline btn-full btn-sm" disabled={busy} onClick={handleGoogleSandbox}>
              Continue with Google
            </button>
          </div>
        </div>

        <div style={{ borderTop: '1px solid var(--line)', paddingTop: 14 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: 10 }}>
            Switch Demo Persona (Explore All Roles)
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 8 }}>
            {demoAccounts.slice(0, 7).map((a) => (
              <button
                key={a.id}
                className="btn btn-outline"
                disabled={busy}
                onClick={() => handleDemo(a.id)}
                style={{ justifyContent: 'flex-start', textAlign: 'left', padding: '10px 12px', flexDirection: 'column', alignItems: 'flex-start', gap: 2 }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, width: '100%', justifyContent: 'space-between', flexWrap: 'wrap' }}>
                  <span style={{ fontWeight: 700, fontSize: 13, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{a.full_name}</span>
                  <span className={`badge ${a.role === 'admin' ? 'badge-accent' : a.role === 'driver' ? 'badge-info' : 'badge-soft'}`} style={{ flexShrink: 0 }}>
                    {a.role.replace('_', ' ')}
                  </span>
                </div>
                <span style={{ fontSize: 11.5, color: 'var(--muted)', fontWeight: 500 }}>
                  {a.buyer_name ? `${a.buyer_name} · ${a.gst_registered ? 'GSTIN' : 'Non-GSTIN Small Café'}` : a.supplier_name || 'Platform Governance'}
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
