import React, { useState, useEffect } from 'react';
import { Save, UserPlus, Shield, Bell, Lock, Users } from 'lucide-react';
import MainLayout from '../layouts/MainLayout.jsx';
import TransportSelector from '../components/journey/TransportSelector.jsx';
import TrustedContactCard from '../components/profile/TrustedContactCard.jsx';
import SafetyDisclaimer from '../components/common/SafetyDisclaimer.jsx';
import AccountSecurity from '../components/profile/AccountSecurity.jsx';
import { useApp } from '../context/AppContext.jsx';

export default function ProfilePage() {
  const {
    profile,
    contacts,
    saveProfile,
    addContact,
    removeContact,
    toggleContactRule,
    markContactVerified,
    showToast,
    isDemoMode,
  } = useApp();

  const [formState, setFormState] = useState(profile);
  const [newContact, setNewContact] = useState({
    name: '',
    relationship: 'Friend',
    phone: '',
    email: '',
    emergencyPriority: 'Secondary',
  });
  const [contactError, setContactError] = useState('');

  useEffect(() => {
    setFormState(profile);
  }, [profile]);

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    if (!formState.fullName.trim() || !formState.email.trim()) {
      showToast({
        title: 'Missing required fields',
        message: 'Name and email are required to save profile settings.',
        variant: 'error',
      });
      return;
    }
    await saveProfile(formState);
  };

  const toggleNestedPref = (group, key) => {
    const updated = {
      ...formState,
      [group]: {
        ...formState[group],
        [key]: !formState[group][key],
      },
    };
    setFormState(updated);
  };

  const handleAddContact = async (e) => {
    e.preventDefault();
    if (!newContact.name.trim() || !newContact.phone.trim()) {
      setContactError('Please enter both a contact name and phone number.');
      return;
    }
    setContactError('');
    await addContact({
      name: newContact.name.trim(),
      relationship: newContact.relationship.trim() || 'Trusted Contact',
      phone: newContact.phone.trim(),
      email: newContact.email.trim(),
      emergencyPriority: newContact.emergencyPriority,
    });
    setNewContact({
      name: '',
      relationship: 'Friend',
      phone: '',
      email: '',
      emergencyPriority: 'Secondary',
    });
  };

  const initials = (formState.fullName || 'SR')
    .split(' ')
    .map((p) => p[0])
    .slice(0, 2)
    .join('');

  return (
    <MainLayout>
      <div className="space-y-6">
        <div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
            Profile, Safety & Trusted Contacts
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            {isDemoMode
              ? 'Demo mode: preferences and trusted contacts are stored only in this browser.'
              : 'Your preferences and trusted contacts are saved to your account.'}
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column: Profile & Preferences Form */}
          <form onSubmit={handleSaveProfile} className="lg:col-span-7 space-y-6">
            {/* Profile Summary + Edit Fields */}
            <section className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6 space-y-5">
              <div className="flex items-center gap-4 pb-4 border-b border-slate-100">
                <div className="flex h-14 w-14 items-center justify-center rounded-xl bg-slate-900 text-white font-display font-bold text-lg shrink-0">
                  {initials}
                </div>
                <div className="min-w-0">
                  <h2 className="text-lg font-bold text-slate-900 truncate">
                    {formState.fullName}
                  </h2>
                  <p className="text-xs text-slate-500">
                    {[formState.city, isDemoMode ? 'Demo profile stored locally' : null]
                      .filter(Boolean)
                      .join(' · ')}
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="space-y-1.5">
                  <label htmlFor="prof-name" className="text-xs font-semibold text-slate-700">
                    Full Name
                  </label>
                  <input
                    id="prof-name"
                    type="text"
                    value={formState.fullName}
                    onChange={(e) => setFormState({ ...formState, fullName: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
                  />
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="prof-email" className="text-xs font-semibold text-slate-700">
                    Email Address
                  </label>
                  <input
                    id="prof-email"
                    type="email"
                    value={formState.email}
                    onChange={(e) => setFormState({ ...formState, email: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
                  />
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="prof-phone" className="text-xs font-semibold text-slate-700">
                    Phone Number
                  </label>
                  <input
                    id="prof-phone"
                    type="tel"
                    value={formState.phone}
                    onChange={(e) => setFormState({ ...formState, phone: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-mono-tabular text-slate-900 focus:border-slate-900 focus:outline-none"
                  />
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="prof-city" className="text-xs font-semibold text-slate-700">
                    Primary City
                  </label>
                  <input
                    id="prof-city"
                    type="text"
                    value={formState.city}
                    onChange={(e) => setFormState({ ...formState, city: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
                  />
                </div>
                <div className="sm:col-span-2 space-y-1.5">
                  <label htmlFor="prof-note" className="text-xs font-semibold text-slate-700">
                    Personal Commute Note
                  </label>
                  <textarea
                    id="prof-note"
                    rows={2}
                    value={formState.emergencyNote}
                    onChange={(e) =>
                      setFormState({ ...formState, emergencyNote: e.target.value })
                    }
                    className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
                  />
                </div>
              </div>
            </section>

            {/* Transport & Safety Preferences */}
            <section className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6 space-y-5">
              <div className="flex items-center gap-2">
                <Shield className="h-4 w-4 text-emerald-700" aria-hidden="true" />
                <h2 className="text-base font-bold text-slate-900">
                  Routing & Safety Preferences
                </h2>
              </div>

              <div className="space-y-2">
                <span className="block text-xs font-semibold text-slate-700">
                  Preferred Transport Mode
                </span>
                <TransportSelector
                  compact
                  value={formState.preferredMode}
                  onChange={(mode) => setFormState({ ...formState, preferredMode: mode })}
                />
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <label htmlFor="prof-max-extra" className="font-semibold text-slate-700">
                    Maximum Additional Travel Time for Safer Routes
                  </label>
                  <span className="font-mono-tabular font-bold text-emerald-700">
                    +{formState.maxAdditionalMinutes} min
                  </span>
                </div>
                <input
                  id="prof-max-extra"
                  type="range"
                  min={5}
                  max={30}
                  step={5}
                  value={formState.maxAdditionalMinutes}
                  onChange={(e) =>
                    setFormState({
                      ...formState,
                      maxAdditionalMinutes: Number(e.target.value),
                    })
                  }
                  className="w-full accent-slate-900"
                />
                <div className="flex justify-between text-[11px] font-mono-tabular text-slate-500">
                  <span>+5 min</span>
                  <span>+15 min</span>
                  <span>+30 min</span>
                </div>
              </div>

              <div className="space-y-2.5 pt-2 border-t border-slate-100 text-sm">
                {[
                  ['prioritizeWellLitRoads', 'Prioritize brightly lit main arterial roads'],
                  ['preferTransitCorridors', 'Prefer corridors passing Namma Metro & bus hubs'],
                  ['avoidIsolatedShortcuts', 'Avoid narrow residential cut-throughs after dusk'],
                  ['prioritizeCctvJunctions', 'Weight commercial & CCTV-monitored junctions higher'],
                ].map(([key, label]) => (
                  <label key={key} className="flex items-center gap-3 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={Boolean(formState.safetyPreferences?.[key])}
                      onChange={() => toggleNestedPref('safetyPreferences', key)}
                      className="h-4 w-4 rounded border-slate-300 text-slate-900"
                    />
                    <span className="text-slate-700 text-xs sm:text-sm">{label}</span>
                  </label>
                ))}
              </div>
            </section>

            {/* Notification & Privacy Preferences */}
            <section className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6 space-y-5">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <Bell className="h-4 w-4 text-slate-700" aria-hidden="true" />
                    <h2 className="text-sm font-bold text-slate-900">Notifications</h2>
                  </div>
                  {[
                    ['autoNotifyStart', 'Prompt to notify contacts at trip start'],
                    ['routeDeviationAlerts', 'Show route deviation warning alerts'],
                    ['arrivalConfirmationPrompt', 'Prompt for arrival confirmation'],
                    ['delayCheckInReminder', 'Remind me when journey runs late'],
                  ].map(([key, label]) => (
                    <label key={key} className="flex items-start gap-2.5 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={Boolean(formState.notificationPreferences?.[key])}
                        onChange={() => toggleNestedPref('notificationPreferences', key)}
                        className="mt-0.5 h-4 w-4 rounded border-slate-300 text-slate-900"
                      />
                      <span className="text-xs text-slate-700 leading-relaxed">{label}</span>
                    </label>
                  ))}
                </div>

                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <Lock className="h-4 w-4 text-slate-700" aria-hidden="true" />
                    <h2 className="text-sm font-bold text-slate-900">Privacy Controls</h2>
                  </div>
                  {[
                    ['maskHomeAddressInLinks', 'Mask exact home pin in shared links'],
                    ['anonymizeSavedHistory', 'Keep saved journey notes local only'],
                    ['autoExpireDemoShareLinks', 'Auto-expire demo share links after arrival'],
                  ].map(([key, label]) => (
                    <label key={key} className="flex items-start gap-2.5 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={Boolean(formState.privacyPreferences?.[key])}
                        onChange={() => toggleNestedPref('privacyPreferences', key)}
                        className="mt-0.5 h-4 w-4 rounded border-slate-300 text-slate-900"
                      />
                      <span className="text-xs text-slate-700 leading-relaxed">{label}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="pt-2 flex justify-end">
                <button
                  type="submit"
                  className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 transition-colors whitespace-nowrap"
                >
                  <Save className="h-4 w-4" />
                  Save Preferences
                </button>
              </div>
            </section>
          </form>

          {/* Right Column: Trusted Contacts Management */}
          <div className="lg:col-span-5 space-y-5">
            <section className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6 space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Users className="h-4 w-4 text-slate-700" aria-hidden="true" />
                  <h2 className="text-base font-bold text-slate-900">
                    Trusted Contacts ({contacts.length})
                  </h2>
                </div>
              </div>

              <div className="space-y-3">
                {contacts.map((contact) => (
                  <TrustedContactCard
                    key={contact.id}
                    contact={contact}
                    onRemove={removeContact}
                    onToggleRule={toggleContactRule}
                    onVerified={markContactVerified}
                  />
                ))}
              </div>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6 space-y-4">
              <div className="flex items-center gap-2">
                <UserPlus className="h-4 w-4 text-emerald-700" aria-hidden="true" />
                <h2 className="text-base font-bold text-slate-900">Add Trusted Contact</h2>
              </div>

              <form onSubmit={handleAddContact} className="space-y-3">
                <div className="space-y-1">
                  <label htmlFor="tc-name" className="text-xs font-semibold text-slate-700">
                    Contact Name
                  </label>
                  <input
                    id="tc-name"
                    type="text"
                    value={newContact.name}
                    onChange={(e) => setNewContact({ ...newContact, name: e.target.value })}
                    placeholder="e.g., Neha Kulkarni"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label htmlFor="tc-rel" className="text-xs font-semibold text-slate-700">
                      Relationship
                    </label>
                    <input
                      id="tc-rel"
                      type="text"
                      value={newContact.relationship}
                      onChange={(e) =>
                        setNewContact({ ...newContact, relationship: e.target.value })
                      }
                      placeholder="Sister / Friend"
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="tc-prio" className="text-xs font-semibold text-slate-700">
                      Priority
                    </label>
                    <select
                      id="tc-prio"
                      value={newContact.emergencyPriority}
                      onChange={(e) =>
                        setNewContact({ ...newContact, emergencyPriority: e.target.value })
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                    >
                      <option value="Primary">Primary</option>
                      <option value="Secondary">Secondary</option>
                    </select>
                  </div>
                </div>

                <div className="space-y-1">
                  <label htmlFor="tc-phone" className="text-xs font-semibold text-slate-700">
                    Phone Number
                  </label>
                  <input
                    id="tc-phone"
                    type="tel"
                    value={newContact.phone}
                    onChange={(e) => setNewContact({ ...newContact, phone: e.target.value })}
                    placeholder="+91 98XXX XXXXX"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-mono-tabular text-slate-900"
                  />
                </div>

                <div className="space-y-1">
                  <label htmlFor="tc-email" className="text-xs font-semibold text-slate-700">
                    Email (Optional)
                  </label>
                  <input
                    id="tc-email"
                    type="email"
                    value={newContact.email}
                    onChange={(e) => setNewContact({ ...newContact, email: e.target.value })}
                    placeholder="contact@example.com"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                  />
                </div>

                {contactError ? (
                  <p role="alert" className="text-xs font-medium text-red-600">
                    {contactError}
                  </p>
                ) : null}

                <button
                  type="submit"
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700 transition-colors"
                >
                  <UserPlus className="h-4 w-4" />
                  Add Trusted Contact
                </button>
              </form>
            </section>

            {!isDemoMode ? <AccountSecurity /> : null}

            <SafetyDisclaimer compact />
          </div>
        </div>
      </div>
    </MainLayout>
  );
}
