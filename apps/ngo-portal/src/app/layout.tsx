import type { Metadata } from 'next';
import './globals.css';
import { AuthProvider } from '@/lib/auth-context';
import { LanguageProvider } from '@/context/LanguageContext';

export const metadata: Metadata = {
  title: 'UniteCare NGO Portal — Humanitarian Coordination & Governance',
  description:
    'Authoritative disaster response coordination, non-profit statutory verification, and NGO resource management platform.',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900 font-sans antialiased">
        <LanguageProvider>
          <AuthProvider>{children}</AuthProvider>
        </LanguageProvider>
      </body>
    </html>
  );
}
