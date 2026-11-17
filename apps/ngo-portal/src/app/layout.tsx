import type { Metadata } from 'next';
import './globals.css';
import { AuthProvider } from '@/lib/auth-context';
import { LanguageProvider } from '@/context/LanguageContext';
import { Sidebar } from '@/components/Sidebar';
import { Header } from '@/components/Header';

export const metadata: Metadata = {
  title: 'UniteCare NGO Portal — Organization Core & Governance',
  description: 'Enterprise humanitarian coordination, organization core management, and governance platform.',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900 flex font-sans antialiased">
        <LanguageProvider>
          <AuthProvider>
            <Sidebar />
            <div className="flex-1 flex flex-col min-w-0">
              <Header />
              <main className="flex-1 p-8 overflow-y-auto">{children}</main>
            </div>
          </AuthProvider>
        </LanguageProvider>
      </body>
    </html>
  );
}
