/**
 * Mobile Session Expired Screen
 */

import React from 'react';
import { t } from '../localization/i18n';
import { MobileButton } from '../components/MobileUI';

export interface SessionExpiredScreenProps {
  onReAuthenticate: () => void;
}

export function SessionExpiredScreen({ onReAuthenticate }: SessionExpiredScreenProps) {
  return (
    <div className="min-h-screen bg-[#0f172a] text-slate-100 flex flex-col justify-between p-6 max-w-md mx-auto">
      <div />

      <div className="text-center space-y-6 my-auto">
        <div className="w-16 h-16 rounded-2xl bg-amber-500/20 border border-amber-500/40 text-amber-400 flex items-center justify-center mx-auto text-2xl font-bold">
          !
        </div>

        <div className="space-y-2">
          <h1 className="text-2xl font-bold text-white tracking-tight">
            {t('sessionExpiredTitle')}
          </h1>
          <p className="text-xs text-slate-400 max-w-xs mx-auto leading-relaxed">
            {t('sessionExpiredSubtitle')}
          </p>
        </div>

        <div className="bg-slate-800/80 p-5 rounded-2xl border border-slate-700/60">
          <MobileButton
            label={t('reAuthenticateButton')}
            onPress={onReAuthenticate}
            variant="primary"
          />
        </div>
      </div>

      <div className="text-center text-[11px] text-slate-500 py-4">
        UniteCare WP5-D Secure Session Renewal
      </div>
    </div>
  );
}

