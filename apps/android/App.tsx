import React from 'react';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { LocaleProvider } from './src/context/LocaleContext';
import { AuthProvider } from './src/context/AuthContext';
import { ReportsProvider } from './src/context/ReportsContext';
import { NavigationShell } from './src/navigation/NavigationShell';

export default function App() {
  return (
    <SafeAreaProvider>
      <StatusBar style="auto" />
      <LocaleProvider>
        <AuthProvider>
          <ReportsProvider>
            <NavigationShell />
          </ReportsProvider>
        </AuthProvider>
      </LocaleProvider>
    </SafeAreaProvider>
  );
}
