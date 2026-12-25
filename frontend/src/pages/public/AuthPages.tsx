import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowRight, ChefHat, Eye, EyeOff, Lock, Mail, Sparkles, Store } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { DemoAccount, UserRole } from '../../types/api';
import { safeInternalPath } from '../../lib/format';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';

function defaultHomeForRole(role: UserRole): string {
  if (role === 'supplier') return '/supplier/dashboard';
  if (role === 'admin') return '/admin/analytics';
  return '/orders';
}

export function LoginPage() {
  const { login, user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const nextPath = searchParams.get('next');

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [demoAccounts, setDemoAccounts] = useState<DemoAccount[]>([]);

  useEffect(() => {
    if (user) {
      navigate(nextPath ? safeInternalPath(nextPath) : defaultHomeForRole(user.role), { replace: true });
    }
  }, [user, navigate, nextPath]);

  useEffect(() => {
    api
      .get<DemoAccount[] | { accounts?: DemoAccount[]; items?: DemoAccount[] }>('/auth/demo-accounts', {
        suppressUnauthorizedEvent: true,
      })
      .then((res) => {
        if (Array.isArray(res)) setDemoAccounts(res);
        else if (Array.isArray(res?.accounts)) setDemoAccounts(res.accounts);
        else if (Array.isArray(res?.items)) setDemoAccounts(res.items);
      })
      .catch(() => {
        // Sandbox demo accounts disabled or unavailable
      });
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const signedIn = await login(email.trim(), password);
      toast.success('Welcome back', `Signed in as ${signedIn.full_name}`);
      navigate(nextPath ? safeInternalPath(nextPath) : defaultHomeForRole(signedIn.role), { replace: true });
    } catch (err) {
      setError(errorMessage(err, 'Invalid email or password.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto grid max-w-5xl grid-cols-1 gap-8 px-4 py-12 sm:px-6 lg:grid-cols-12 lg:py-16">
      <div className="flex flex-col justify-center lg:col-span-5">
        <p className="text-xs font-semibold tracking-[0.14em] text-[#C45A2C] uppercase">Member Sign In</p>
        <h1 className="font-display mt-2 text-3xl font-semibold text-[#1B241E] sm:text-4xl">
          Back to the pass, without missing an order.
        </h1>
        <p className="mt-3 text-sm leading-relaxed text-[#5A655D]">
          Sign in with your restaurant buyer, wholesale supplier, or platform admin credentials to manage purchase
          orders, quotes, and invoices.
        </p>

        {demoAccounts.length > 0 && (
          <div className="mt-7 rounded-2xl border border-[#E4DFD5] bg-[#FFFFFF] p-4">
            <p className="flex items-center gap-1.5 text-xs font-semibold tracking-[0.06em] text-[#1F5C42] uppercase">
              <Sparkles className="h-3.5 w-3.5 text-[#C45A2C]" /> Sandbox Accounts (fill email)
            </p>
            <p className="mt-1 text-[11px] text-[#5A655D]">
              Click any account below to populate its email, then enter the sandbox password provided by your admin.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              {demoAccounts.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => {
                    setEmail(acc.email);
                    setError('');
                  }}
                  className="inline-flex flex-col items-start rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] px-3 py-1.5 text-left transition hover:border-[#1F5C42] hover:bg-[#E8F1EC]"
                >
                  <span className="text-xs font-semibold text-[#1B241E]">{acc.business_name || acc.label || acc.email}</span>
                  <span className="text-[11px] capitalize text-[#5A655D]">
                    {acc.role} · {acc.email}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="lg:col-span-7">
        <div className="editorial-card p-6 sm:p-8">
          <h2 className="font-display text-2xl font-semibold text-[#1B241E]">Sign in to PantryBridge</h2>
          <p className="mt-1 text-sm text-[#5A655D]">
            New to PantryBridge?{' '}
            <Link to="/register" className="font-semibold text-[#1F5C42] hover:underline">
              Create a free account
            </Link>
          </p>

          {error && (
            <div
              role="alert"
              className="mt-5 rounded-xl border border-[#E6C0BA] bg-[#FDF6F5] px-4 py-3 text-sm text-[#8F2D22]"
            >
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label htmlFor="login-email" className="mb-1.5 block text-xs font-semibold text-[#1B241E]">
                Work Email
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#5A655D]" />
                <input
                  id="login-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="chef@yourkitchen.com"
                  className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] py-2.5 pr-4 pl-10 text-sm text-[#1B241E] focus:border-[#1F5C42] focus:bg-white focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label htmlFor="login-password" className="mb-1.5 block text-xs font-semibold text-[#1B241E]">
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#5A655D]" />
                <input
                  id="login-password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] py-2.5 pr-11 pl-10 text-sm text-[#1B241E] focus:border-[#1F5C42] focus:bg-white focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute top-1/2 right-2.5 -translate-y-1/2 rounded-lg p-1.5 text-[#5A655D] hover:text-[#1B241E]"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="mt-2 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#1F5C42] px-5 py-3 text-sm font-semibold text-[#FAF8F4] shadow-sm transition hover:bg-[#174732] disabled:cursor-not-allowed disabled:opacity-55"
            >
              {submitting ? 'Signing in…' : 'Sign in'}
              {!submitting && <ArrowRight className="h-4 w-4" />}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}

export function RegisterPage() {
  const { register, user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const initialRole = searchParams.get('role') === 'supplier' ? 'supplier' : 'restaurant';
  const [role, setRole] = useState<'restaurant' | 'supplier'>(initialRole);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [businessName, setBusinessName] = useState('');
  const [cuisineOrSpecialty, setCuisineOrSpecialty] = useState('');
  const [phone, setPhone] = useState('');
  const [addressLine, setAddressLine] = useState('');
  const [city, setCity] = useState('San Francisco');
  const [stateCode, setStateCode] = useState('CA');
  const [postalCode, setPostalCode] = useState('94107');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (user) {
      navigate(defaultHomeForRole(user.role), { replace: true });
    }
  }, [user, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }
    setSubmitting(true);
    try {
      const created = await register({
        role,
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        business_name: businessName.trim(),
        cuisine_type: role === 'restaurant' ? cuisineOrSpecialty.trim() || 'Contemporary' : undefined,
        specialty: role === 'supplier' ? cuisineOrSpecialty.trim() || 'Specialty Wholesale' : undefined,
        phone: phone.trim(),
        address_line: addressLine.trim(),
        city: city.trim(),
        state: stateCode.trim().toUpperCase(),
        postal_code: postalCode.trim(),
      });
      toast.success('Account created', `Welcome to PantryBridge, ${created.full_name}`);
      navigate(defaultHomeForRole(created.role), { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6 sm:py-14">
      <div className="text-center">
        <p className="text-xs font-semibold tracking-[0.14em] text-[#C45A2C] uppercase">Join PantryBridge</p>
        <h1 className="font-display mt-2 text-3xl font-semibold text-[#1B241E] sm:text-4xl">
          Create your wholesale account
        </h1>
        <p className="mt-2 text-sm text-[#5A655D]">
          Already registered?{' '}
          <Link to="/login" className="font-semibold text-[#1F5C42] hover:underline">
            Sign in
          </Link>
        </p>
      </div>

      <div className="editorial-card mt-8 p-6 sm:p-8">
        {/* Visual Role Picker */}
        <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <button
            type="button"
            onClick={() => setRole('restaurant')}
            className={`flex items-start gap-3 rounded-2xl border p-4 text-left transition ${
              role === 'restaurant'
                ? 'border-[#1F5C42] bg-[#E8F1EC] ring-1 ring-[#1F5C42]'
                : 'border-[#E4DFD5] bg-[#FAF8F4] hover:border-[#CFC7B8]'
            }`}
          >
            <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${role === 'restaurant' ? 'bg-[#1F5C42] text-white' : 'bg-white text-[#1F5C42]'}`}>
              <ChefHat className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-[#1B241E]">Restaurant Buyer</p>
              <p className="mt-0.5 text-xs text-[#5A655D]">Order wholesale, run par lists &amp; request quotes.</p>
            </div>
          </button>

          <button
            type="button"
            onClick={() => setRole('supplier')}
            className={`flex items-start gap-3 rounded-2xl border p-4 text-left transition ${
              role === 'supplier'
                ? 'border-[#C45A2C] bg-[#F9EDE6] ring-1 ring-[#C45A2C]'
                : 'border-[#E4DFD5] bg-[#FAF8F4] hover:border-[#CFC7B8]'
            }`}
          >
            <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${role === 'supplier' ? 'bg-[#C45A2C] text-white' : 'bg-white text-[#C45A2C]'}`}>
              <Store className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-[#1B241E]">Wholesale Supplier</p>
              <p className="mt-0.5 text-xs text-[#5A655D]">List catalog tiers, quote RFQs &amp; fulfill POs.</p>
            </div>
          </button>
        </div>

        {error && (
          <div role="alert" className="mb-5 rounded-xl border border-[#E6C0BA] bg-[#FDF6F5] px-4 py-3 text-sm text-[#8F2D22]">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="reg-name" className="mb-1 block text-xs font-semibold text-[#1B241E]">Full Name *</label>
              <input
                id="reg-name"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Marco Bellini"
                className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2.5 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="reg-email" className="mb-1 block text-xs font-semibold text-[#1B241E]">Work Email *</label>
              <input
                id="reg-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="buyer@restaurant.com"
                className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2.5 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="reg-business" className="mb-1 block text-xs font-semibold text-[#1B241E]">
                {role === 'restaurant' ? 'Restaurant Name *' : 'Supplier Business Name *'}
              </label>
              <input
                id="reg-business"
                required
                value={businessName}
                onChange={(e) => setBusinessName(e.target.value)}
                placeholder={role === 'restaurant' ? 'Osteria Verde' : 'Sonoma Valley Organics'}
                className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2.5 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="reg-specialty" className="mb-1 block text-xs font-semibold text-[#1B241E]">
                {role === 'restaurant' ? 'Cuisine Type' : 'Wholesale Specialty'}
              </label>
              <input
                id="reg-specialty"
                value={cuisineOrSpecialty}
                onChange={(e) => setCuisineOrSpecialty(e.target.value)}
                placeholder={role === 'restaurant' ? 'Farm-to-Table Italian' : 'Organic Produce'}
                className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2.5 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="reg-password" className="mb-1 block text-xs font-semibold text-[#1B241E]">
                Password * (8+ chars)
              </label>
              <input
                id="reg-password"
                type="password"
                minLength={8}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Choose a strong password"
                className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2.5 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="reg-phone" className="mb-1 block text-xs font-semibold text-[#1B241E]">Phone</label>
              <input
                id="reg-phone"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="(415) 555-0142"
                className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2.5 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="reg-address" className="mb-1 block text-xs font-semibold text-[#1B241E]">Street Address</label>
            <input
              id="reg-address"
              value={addressLine}
              onChange={(e) => setAddressLine(e.target.value)}
              placeholder="480 Valencia St"
              className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2.5 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            <div className="col-span-2 sm:col-span-1">
              <label htmlFor="reg-city" className="mb-1 block text-xs font-semibold text-[#1B241E]">City</label>
              <input
                id="reg-city"
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2.5 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="reg-state" className="mb-1 block text-xs font-semibold text-[#1B241E]">State</label>
              <input
                id="reg-state"
                maxLength={2}
                value={stateCode}
                onChange={(e) => setStateCode(e.target.value)}
                className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2.5 text-sm uppercase focus:border-[#1F5C42] focus:bg-white focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="reg-zip" className="mb-1 block text-xs font-semibold text-[#1B241E]">Postal Code</label>
              <input
                id="reg-zip"
                value={postalCode}
                onChange={(e) => setPostalCode(e.target.value)}
                className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2.5 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="mt-2 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#1F5C42] px-5 py-3 text-sm font-semibold text-[#FAF8F4] transition hover:bg-[#174732] disabled:opacity-55"
          >
            {submitting ? 'Creating account…' : `Create ${role === 'restaurant' ? 'Restaurant' : 'Supplier'} Account`}
            {!submitting && <ArrowRight className="h-4 w-4" />}
          </button>
        </form>
      </div>
    </div>
  );
}
