import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { KeyRound, Trash2 } from 'lucide-react';
import ConfirmationModal from '../common/ConfirmationModal.jsx';
import { useApp } from '../../context/AppContext.jsx';

const INPUT_CLASS =
  'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none';

function passwordProblem(password) {
  if (password.length < 8) return 'New password must be at least 8 characters long.';
  if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) {
    return 'New password must contain at least one letter and one number.';
  }
  return '';
}

export default function AccountSecurity() {
  const navigate = useNavigate();
  const { changeUserPassword, deleteUserAccount } = useApp();

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [pwError, setPwError] = useState('');
  const [pwBusy, setPwBusy] = useState(false);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletePassword, setDeletePassword] = useState('');
  const [deleteError, setDeleteError] = useState('');
  const [deleteBusy, setDeleteBusy] = useState(false);

  const handleChangePassword = async (e) => {
    e.preventDefault();
    if (!currentPassword || !newPassword) {
      setPwError('Please fill in all password fields.');
      return;
    }
    const problem = passwordProblem(newPassword);
    if (problem) {
      setPwError(problem);
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwError('The new passwords do not match.');
      return;
    }
    setPwError('');
    setPwBusy(true);
    try {
      await changeUserPassword(currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
    } catch (err) {
      setPwError(err.message || 'Could not change your password.');
    } finally {
      setPwBusy(false);
    }
  };

  const closeDelete = () => {
    setDeleteOpen(false);
    setDeletePassword('');
    setDeleteError('');
  };

  const handleDelete = async () => {
    if (!deletePassword) {
      setDeleteError('Enter your password to confirm.');
      return;
    }
    setDeleteError('');
    setDeleteBusy(true);
    try {
      await deleteUserAccount(deletePassword);
      navigate('/', { replace: true });
    } catch (err) {
      setDeleteError(err.message || 'Could not delete your account.');
      setDeleteBusy(false);
    }
  };

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6 space-y-5">
      <div className="flex items-center gap-2">
        <KeyRound className="h-4 w-4 text-slate-700" aria-hidden="true" />
        <h2 className="text-base font-bold text-slate-900">Account Security</h2>
      </div>

      <form onSubmit={handleChangePassword} className="space-y-3" noValidate>
        <div className="space-y-1">
          <label htmlFor="sec-current" className="text-xs font-semibold text-slate-700">
            Current Password
          </label>
          <input
            id="sec-current"
            type="password"
            autoComplete="current-password"
            maxLength={128}
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="sec-new" className="text-xs font-semibold text-slate-700">
            New Password
          </label>
          <input
            id="sec-new"
            type="password"
            autoComplete="new-password"
            maxLength={128}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="sec-confirm" className="text-xs font-semibold text-slate-700">
            Confirm New Password
          </label>
          <input
            id="sec-confirm"
            type="password"
            autoComplete="new-password"
            maxLength={128}
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            className={INPUT_CLASS}
          />
        </div>

        {pwError ? (
          <p role="alert" className="text-xs font-medium text-red-600">
            {pwError}
          </p>
        ) : null}

        <button
          type="submit"
          disabled={pwBusy}
          className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 transition-colors disabled:opacity-60 disabled:cursor-not-allowed"
        >
          {pwBusy ? 'Changing...' : 'Change Password'}
        </button>
        <p className="text-[11px] text-slate-500">
          Changing your password signs you out on all your other devices.
        </p>
      </form>

      <div className="pt-4 border-t border-slate-100 space-y-2">
        <h3 className="text-sm font-bold text-slate-900">Delete Account</h3>
        <p className="text-xs text-slate-600 leading-relaxed">
          Permanently removes your account, profile, trusted contacts and journey history. This
          cannot be undone.
        </p>
        <button
          type="button"
          onClick={() => setDeleteOpen(true)}
          className="inline-flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-xs font-semibold text-red-700 hover:bg-red-100 transition-colors"
        >
          <Trash2 className="h-3.5 w-3.5" />
          Delete My Account
        </button>
      </div>

      <ConfirmationModal
        isOpen={deleteOpen}
        onClose={deleteBusy ? () => {} : closeDelete}
        onConfirm={handleDelete}
        title="Delete your account?"
        description="All of your data will be permanently erased. Enter your password to confirm."
        confirmLabel={deleteBusy ? 'Deleting...' : 'Delete Permanently'}
        variant="danger"
      >
        <div className="space-y-1">
          <label htmlFor="sec-delete-pw" className="text-xs font-semibold text-slate-700">
            Password
          </label>
          <input
            id="sec-delete-pw"
            type="password"
            autoComplete="current-password"
            maxLength={128}
            value={deletePassword}
            onChange={(e) => setDeletePassword(e.target.value)}
            className={INPUT_CLASS}
          />
          {deleteError ? (
            <p role="alert" className="text-xs font-medium text-red-600">
              {deleteError}
            </p>
          ) : null}
        </div>
      </ConfirmationModal>
    </section>
  );
}
