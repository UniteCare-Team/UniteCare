import React from 'react';
import { MobileButton } from '../components/MobileUI';
import { getLocale, Locale, setLocale, t } from '../localization/i18n';

export interface AuthEntryScreenProps {
  onSignIn: () => void;
  onRegister: () => void;
  onLocaleChange: (locale: Locale) => void;
}

export const AuthEntryScreen: React.FC<AuthEntryScreenProps> = ({
  onSignIn,
  onRegister,
  onLocaleChange,
}) => {
  const activeLocale = getLocale();

  const handleLocale = (loc: Locale) => {
    setLocale(loc);
    onLocaleChange(loc);
  };

  return (
    <div className="max-w-md mx-auto p-6 bg-white rounded-xl shadow-sm border border-gray-100 space-y-6">
      <div className="flex justify-end gap-2">
        {(['en', 'hi', 'bn'] as Locale[]).map((loc) => (
          <button
            key={loc}
            type="button"
            onClick={() => handleLocale(loc)}
            className={`px-2.5 py-1 text-xs rounded-md font-medium ${
              activeLocale === loc
                ? 'bg-blue-600 text-white'
                : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
          >
            {loc.toUpperCase()}
          </button>
        ))}
      </div>

      <div className="text-center space-y-2">
        <h1 className="text-2xl font-bold text-gray-900">{t('appTitle')}</h1>
        <p className="text-sm text-gray-600">{t('entrySubtitle')}</p>
      </div>

      <div className="space-y-3">
        <MobileButton onClick={onSignIn} variant="primary">
          {t('signInWithMobile')}
        </MobileButton>
        <MobileButton onClick={onRegister} variant="secondary">
          {t('createNewAccount')}
        </MobileButton>
      </div>

      <p className="text-xs text-center text-gray-500 bg-blue-50 border border-blue-100 rounded-lg p-3">
        {t('noEmailPasswordNote')}
      </p>
    </div>
  );
};
