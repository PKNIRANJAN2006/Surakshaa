import React, { useState } from 'react';
import { Phone, Mail, Trash2, UserCheck, BadgeCheck, MessageSquareWarning } from 'lucide-react';
import { IS_DEMO_MODE, sendContactCode, confirmContactCode } from '../../services/api.js';

/** Lets the owner prove the contact's number is real: we text them a code, the owner types it in. */
function VerifyPanel({ contact, onVerified }) {
  const [step, setStep] = useState('idle'); // idle | sent
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  const send = async () => {
    setBusy(true);
    setMessage('');
    try {
      await sendContactCode(contact.id);
      setStep('sent');
      setMessage(`A 6-digit code was texted to ${contact.name}. Ask them for it and enter it here.`);
    } catch (error) {
      setMessage(error.message || 'Could not send the code.');
    } finally {
      setBusy(false);
    }
  };

  const confirm = async () => {
    setBusy(true);
    setMessage('');
    try {
      await confirmContactCode(contact.id, code.trim());
      setStep('idle');
      setCode('');
      onVerified?.(contact.id);
    } catch (error) {
      setMessage(error.message || 'That code did not work.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 space-y-2">
      <p className="flex items-center gap-1.5 font-semibold">
        <MessageSquareWarning className="h-3.5 w-3.5" aria-hidden="true" />
        Not verified: this contact will NOT receive any alerts yet.
      </p>
      {step === 'sent' ? (
        <div className="flex flex-wrap items-center gap-2">
          <input
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
            aria-label={`Verification code from ${contact.name}`}
            placeholder="6-digit code"
            className="w-32 rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 font-mono-tabular text-sm text-slate-900"
          />
          <button
            type="button"
            onClick={confirm}
            disabled={busy || code.length !== 6}
            className="rounded-lg bg-slate-900 px-3 py-1.5 font-semibold text-white disabled:opacity-50"
          >
            Confirm
          </button>
          <button type="button" onClick={send} disabled={busy} className="font-semibold underline disabled:opacity-50">
            Resend
          </button>
        </div>
      ) : (
        <button
          type="button"
          onClick={send}
          disabled={busy}
          className="rounded-lg bg-slate-900 px-3 py-1.5 font-semibold text-white disabled:opacity-50"
        >
          {busy ? 'Sending…' : 'Send verification code'}
        </button>
      )}
      {message ? <p role="status">{message}</p> : null}
    </div>
  );
}

export default function TrustedContactCard({
  contact,
  onRemove,
  onToggleRule,
  onVerified,
  compact = false,
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 flex flex-col justify-between gap-3">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3 min-w-0">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-100 text-slate-800 font-bold text-sm shrink-0">
            {contact.name
              .split(' ')
              .map((n) => n[0])
              .slice(0, 2)
              .join('')}
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h4 className="text-sm font-bold text-slate-900 truncate">{contact.name}</h4>
              {!IS_DEMO_MODE && contact.verified ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                  <BadgeCheck className="h-3 w-3" aria-hidden="true" />
                  Verified
                </span>
              ) : null}
            </div>
            <p className="text-xs text-slate-500">
              {contact.relationship} · {contact.emergencyPriority || 'Primary'} Contact
            </p>
            <div className="mt-2 space-y-1 text-xs text-slate-600">
              <div className="flex items-center gap-1.5 font-mono-tabular">
                <Phone className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                <span>{contact.phone}</span>
              </div>
              {contact.email ? (
                <div className="flex items-center gap-1.5 truncate">
                  <Mail className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                  <span className="truncate">{contact.email}</span>
                </div>
              ) : null}
            </div>
          </div>
        </div>

        {onRemove ? (
          <button
            type="button"
            onClick={() => onRemove(contact.id)}
            aria-label={`Remove ${contact.name}`}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600 transition-colors shrink-0"
          >
            <Trash2 className="h-4 w-4" />
          </button>
        ) : null}
      </div>

      {!IS_DEMO_MODE && !contact.verified && !compact ? (
        <VerifyPanel contact={contact} onVerified={onVerified} />
      ) : null}

      {!IS_DEMO_MODE && !contact.verified && compact ? (
        <p className="text-[11px] font-medium text-amber-700">Not verified: no alerts will be sent.</p>
      ) : null}

      {!compact && onToggleRule ? (
        <div className="pt-3 border-t border-slate-100 flex flex-wrap gap-3 text-xs">
          <label className="inline-flex items-center gap-2 cursor-pointer text-slate-700">
            <input
              type="checkbox"
              checked={Boolean(contact.notifyOnStart)}
              onChange={() => onToggleRule(contact.id, 'notifyOnStart')}
              className="h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-900"
            />
            <span>Notify on journey start</span>
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer text-slate-700">
            <input
              type="checkbox"
              checked={Boolean(contact.notifyOnDeviation)}
              onChange={() => onToggleRule(contact.id, 'notifyOnDeviation')}
              className="h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-900"
            />
            <span>Notify on deviation / SOS</span>
          </label>
        </div>
      ) : (
        <div className="pt-2 border-t border-slate-100 flex items-center gap-1.5 text-xs text-emerald-700 font-medium">
          <UserCheck className="h-3.5 w-3.5" />
          <span>
            {IS_DEMO_MODE
              ? 'Demo contact: no real messages are sent'
              : contact.verified
                ? 'Receives start, deviation, arrival and SOS texts'
                : 'Verify to receive alerts'}
          </span>
        </div>
      )}
    </div>
  );
}
