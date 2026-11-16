import type { Metadata } from 'next';
import './globals.css';
import { AdminAuthProvider } from '@/lib/admin-auth-context';

export const metadata: Metadata = {
  title: 'UniteCare Platform Admin — Lifecycle Governance',
  description: 'Platform administrator workspace for organization and branch lifecycle governance.',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="bg-slate-50 text-slate-900 font-sans antialiased">
        <AdminAuthProvider>{children}</AdminAuthProvider>
      </body>
    </html>
  );
}
