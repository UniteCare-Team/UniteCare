import type { Metadata } from 'next';
import React from 'react';
import './globals.css';
import { AdminAuthProvider } from '@/lib/admin-auth-context';
import { LanguageProvider } from '../context/LanguageContext';
import { AdminHeader } from '../components/AdminHeader';

export const metadata: Metadata = {
  title: 'UniteCare — Platform Admin',
  description: 'Platform Administration, NGO Verification, and Organization Lifecycle Governance.',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="bg-slate-50 text-slate-900 font-sans antialiased">
        <LanguageProvider>
          <AdminAuthProvider>
            <AdminHeader />
            <main>{children}</main>
          </AdminAuthProvider>
        </LanguageProvider>
      </body>
    </html>
  );
}
