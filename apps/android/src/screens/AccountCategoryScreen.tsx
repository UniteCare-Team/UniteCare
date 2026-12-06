import React from 'react';
import { MobileButton } from '../components/MobileUI';
import { t } from '../localization/i18n';

export type MobileAccountCategory = 'volunteer' | 'independent_worker';

export interface AccountCategoryScreenProps {
  selected: MobileAccountCategory;
  onSelect: (category: MobileAccountCategory) => void;
  onContinue: () => void;
  onBack: () => void;
}

export const AccountCategoryScreen: React.FC<AccountCategoryScreenProps> = ({
  selected,
  onSelect,
  onContinue,
  onBack,
}) => {
  return (
    <div className="max-w-md mx-auto p-6 bg-white rounded-xl shadow-sm border border-gray-100 space-y-5">
      <div>
        <button
          type="button"
          onClick={onBack}
          className="text-sm text-gray-500 hover:text-gray-800 mb-3"
        >
          ← {t('backButton')}
        </button>
        <h1 className="text-xl font-bold text-gray-900">{t('selectCategoryTitle')}</h1>
        <p className="text-sm text-gray-600 mt-1">{t('selectCategorySubtitle')}</p>
      </div>

      <div className="space-y-3" role="radiogroup" aria-label={t('selectCategoryTitle')}>
        <button
          type="button"
          role="radio"
          aria-checked={selected === 'volunteer'}
          onClick={() => onSelect('volunteer')}
          className={`w-full text-left p-4 rounded-xl border-2 transition ${
            selected === 'volunteer'
              ? 'border-blue-600 bg-blue-50/50'
              : 'border-gray-200 hover:border-gray-300'
          }`}
        >
          <div className="font-semibold text-gray-900">{t('categoryVolunteerTitle')}</div>
          <p className="text-xs text-gray-600 mt-1">{t('categoryVolunteerDesc')}</p>
        </button>

        <button
          type="button"
          role="radio"
          aria-checked={selected === 'independent_worker'}
          onClick={() => onSelect('independent_worker')}
          className={`w-full text-left p-4 rounded-xl border-2 transition ${
            selected === 'independent_worker'
              ? 'border-blue-600 bg-blue-50/50'
              : 'border-gray-200 hover:border-gray-300'
          }`}
        >
          <div className="font-semibold text-gray-900">{t('categoryIndependentTitle')}</div>
          <p className="text-xs text-gray-600 mt-1">{t('categoryIndependentDesc')}</p>
        </button>
      </div>

      <MobileButton onClick={onContinue} variant="primary">
        {t('continueButton')}
      </MobileButton>
    </div>
  );
};
