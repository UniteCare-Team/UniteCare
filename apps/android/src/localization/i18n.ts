/**
 * UniteCare Mobile Localization Foundation
 * Multilingual support: English (en), Hindi (hi), Bengali (bn).
 */

export type SupportedLocale = 'en' | 'hi' | 'bn';

export interface Translations {
  appName: string;
  loginTitle: string;
  loginSubtitle: string;
  phoneLabel: string;
  phonePlaceholder: string;
  requestOtpButton: string;
  otpVerifyTitle: string;
  otpVerifySubtitle: string;
  otpPlaceholder: string;
  verifyButton: string;
  resendIn: string;
  resendNow: string;
  invalidPhoneError: string;
  invalidOtpError: string;
  sessionExpiredTitle: string;
  sessionExpiredSubtitle: string;
  reAuthenticateButton: string;
}

export const translations: Record<SupportedLocale, Translations> = {
  en: {
    appName: 'UniteCare Field Mobile',
    loginTitle: 'Welcome, Volunteer',
    loginSubtitle: 'Sign in with your registered mobile phone number to coordinate field operations.',
    phoneLabel: 'Mobile Phone Number',
    phonePlaceholder: '+91 98765 43210',
    requestOtpButton: 'Send Verification Code',
    otpVerifyTitle: 'Enter Verification Code',
    otpVerifySubtitle: 'We transmitted a 6-digit verification code via SMS to your phone.',
    otpPlaceholder: '6-digit code',
    verifyButton: 'Verify & Sign In',
    resendIn: 'Resend code in {seconds}s',
    resendNow: 'Resend Code',
    invalidPhoneError: 'Please enter a valid E.164 phone number with country code (e.g. +91...).',
    invalidOtpError: 'Verification code must be 6 digits.',
    sessionExpiredTitle: 'Session Expired',
    sessionExpiredSubtitle: 'Your secure session has timed out. Please sign in again to continue.',
    reAuthenticateButton: 'Sign In Again',
  },
  hi: {
    appName: 'यूनाइटकेयर फील्ड मोबाइल',
    loginTitle: 'स्वागत है, स्वयंसेवक',
    loginSubtitle: 'फील्ड संचालन के लिए अपने पंजीकृत मोबाइल नंबर से साइन इन करें।',
    phoneLabel: 'मोबाइल फ़ोन नंबर',
    phonePlaceholder: '+91 98765 43210',
    requestOtpButton: 'सत्यापन कोड भेजें',
    otpVerifyTitle: 'सत्यापन कोड दर्ज करें',
    otpVerifySubtitle: 'हमने आपके फ़ोन पर SMS द्वारा 6-अंकीय कोड भेजा है।',
    otpPlaceholder: '6-अंकीय कोड',
    verifyButton: 'सत्यापित करें और साइन इन करें',
    resendIn: '{seconds}s में पुनः भेजें',
    resendNow: 'कोड पुनः भेजें',
    invalidPhoneError: 'कृपया देश कोड के साथ एक मान्य फ़ोन नंबर दर्ज करें (+91...)।',
    invalidOtpError: 'सत्यापन कोड 6 अंकों का होना चाहिए।',
    sessionExpiredTitle: 'सत्र समाप्त हो गया',
    sessionExpiredSubtitle: 'आपका सुरक्षित सत्र समाप्त हो गया है। कृपया पुनः साइन इन करें।',
    reAuthenticateButton: 'पुनः साइन इन करें',
  },
  bn: {
    appName: 'ইউনাইটকেয়ার ফিল্ড মোবাইল',
    loginTitle: 'স্বাগতম, স্বেচ্ছাসেবক',
    loginSubtitle: 'কাজের সমন্বয় করতে আপনার নিবন্ধিত ফোন নম্বর দিয়ে লগইন করুন।',
    phoneLabel: 'মোবাইল ফোন নম্বর',
    phonePlaceholder: '+91 98765 43210',
    requestOtpButton: 'যাচাইকরণ কোড পাঠান',
    otpVerifyTitle: 'যাচাইকরণ কোড লিখুন',
    otpVerifySubtitle: 'আমরা আপনার ফোনে SMS এর মাধ্যমে ৬-সংখ্যার কোড পাঠিয়েছি।',
    otpPlaceholder: '৬-সংখ্যার কোড',
    verifyButton: 'যাচাই করুন ও প্রবেশ করুন',
    resendIn: '{seconds} সেকেন্ডে পুনরায় পাঠান',
    resendNow: 'কোড পুনরায় পাঠান',
    invalidPhoneError: 'দয়া করে সঠিক কান্ট্রি কোড সহ ফোন নম্বর দিন (+91...)।',
    invalidOtpError: 'যাচাইকরণ কোড অবশ্যই ৬ সংখ্যার হতে হবে।',
    sessionExpiredTitle: 'সেশন মেয়াদোত্তীর্ণ',
    sessionExpiredSubtitle: 'আপনার নিরাপদ সেশনের সময় শেষ হয়েছে। চালিয়ে যেতে আবার সাইন ইন করুন।',
    reAuthenticateButton: 'আবার সাইন ইন করুন',
  },
};

let currentLocale: SupportedLocale = 'en';

export function setLocale(locale: SupportedLocale): void {
  currentLocale = locale;
}

export function getLocale(): SupportedLocale {
  return currentLocale;
}

export function t(key: keyof Translations, params?: Record<string, string | number>): string {
  let text = translations[currentLocale][key] || translations.en[key] || String(key);
  if (params) {
    Object.entries(params).forEach(([k, v]) => {
      text = text.replace(`{${k}}`, String(v));
    });
  }
  return text;
}

