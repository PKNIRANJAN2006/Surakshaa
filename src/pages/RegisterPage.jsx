import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ShieldCheck, ArrowRight } from 'lucide-react';
import Navbar from '../components/navigation/Navbar.jsx';
import { useApp } from '../context/AppContext.jsx';

const INPUT_CLASS =
  'w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none';

// Mirrors the server's rules so people get quick feedback; the server enforces them for real.
function passwordProblem(password) {
  if (password.length < 8) return 'Password must be at least 8 characters long.';
  if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) {
    return 'Password must contain at least one letter and one number.';
  }
  return '';
}

export default function RegisterPage() {
  const navigate = useNavigate();
  const { registerWithBackend, loginDemo, isDemoMode } = useApp();

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (isDemoMode) {
      if (!name.trim() || !email.trim()) {
        setError('Please enter your name and email to start the demo.');
        return;
      }
      setError('');
      loginDemo({ name: name.trim(), email: email.trim() });
      navigate('/planner');
      return;
    }

    if (!name.trim() || !email.trim() || !phone.trim()) {
      setError('Please fill in your name, email and phone number.');
      return;
    }
    const problem = passwordProblem(password);
    if (problem) {
      setError(problem);
      return;
    }

    setError('');
    setIsSubmitting(true);
    try {
      await registerWithBackend({
        fullName: name.trim(),
        email: email.trim(),
        phone: phone.trim(),
        password,
      });
      navigate('/profile');
    } catch (err) {
      setError(err.message || 'Could not create your account. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar isLanding={true} />

      <main className="flex-1 flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 sm:p-8 shadow-sm space-y-6">
          <div className="space-y-2">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-900 text-emerald-400">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <h1 className="font-display text-2xl font-bold text-slate-900">
              {isDemoMode ? 'Start the Demo' : 'Create Your Account'}
            </h1>
            <p className="text-sm text-slate-600">
              {isDemoMode
                ? 'No backend is configured, so nothing is sent anywhere. Data stays in this browser.'
                : 'Set up your safety preferences and trusted contacts in seconds.'}
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <label htmlFor="reg-name" className="text-xs font-semibold text-slate-700">
                Full Name
              </label>
              <input
                id="reg-name"
                type="text"
                autoComplete="name"
                maxLength={100}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g., Shruti Deshmukh"
                className={INPUT_CLASS}
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="reg-email" className="text-xs font-semibold text-slate-700">
                Email Address
              </label>
              <input
                id="reg-email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className={INPUT_CLASS}
              />
            </div>

            {!isDemoMode ? (
              <>
                <div className="space-y-1.5">
                  <label htmlFor="reg-phone" className="text-xs font-semibold text-slate-700">
                    Phone Number
                  </label>
                  <input
                    id="reg-phone"
                    type="tel"
                    autoComplete="tel"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+91 98XXX XXXXX"
                    className={INPUT_CLASS}
                  />
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="reg-password" className="text-xs font-semibold text-slate-700">
                    Password
                  </label>
                  <input
                    id="reg-password"
                    type="password"
                    autoComplete="new-password"
                    maxLength={128}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="At least 8 characters, with a letter and a number"
                    className={INPUT_CLASS}
                  />
                </div>
              </>
            ) : null}

            {error ? (
              <p role="alert" className="text-xs font-medium text-red-600">
                {error}
              </p>
            ) : null}

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-700 transition-colors disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {isSubmitting ? 'Creating account...' : isDemoMode ? 'Start Demo' : 'Create Account'}
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          <div className="pt-4 border-t border-slate-100 text-center text-xs text-slate-600">
            Already have an account?{' '}
            <Link to="/login" className="font-semibold text-slate-900 hover:underline">
              Sign in
            </Link>
          </div>
        </div>
      </main>
    </div>
  );
}
