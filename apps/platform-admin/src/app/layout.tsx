import React from "react";
import "./globals.css";
import { LanguageProvider } from "../context/LanguageContext";
import { AdminHeader } from "../components/AdminHeader";

export const metadata = {
  title: "UniteCare — Platform Admin",
  description: "Platform Administration and NGO Verification Workspace",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        <LanguageProvider>
          <AdminHeader />
          <main>{children}</main>
        </LanguageProvider>
      </body>
    </html>
  );
}
