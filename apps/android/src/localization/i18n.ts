/**
 * Multilingual localization module for UniteCare Android Mobile App.
 * Supports English (en), Hindi (hi), and Bengali (bn).
 */

export type Locale = 'en' | 'hi' | 'bn';

export interface TranslationDictionary {
  // Entry & Category
  appName: string;
  appTitle: string;
  resendIn: string;
  sessionExpiredSubtitle: string;
  entrySubtitle: string;
  signInWithMobile: string;
  createNewAccount: string;
  noEmailPasswordNote: string;
  selectCategoryTitle: string;
  selectCategorySubtitle: string;
  categoryVolunteerTitle: string;
  categoryVolunteerDesc: string;
  categoryIndependentTitle: string;
  categoryIndependentDesc: string;
  continueButton: string;
  backButton: string;

  // Phone & OTP
  loginTitle: string;
  registerPhoneTitle: string;
  phoneLabel: string;
  countryCodeLabel: string;
  phonePlaceholder: string;
  requestOtpButton: string;
  otpSentMessage: string;
  verifyTitle: string;
  verifySubtitle: string;
  otpLabel: string;
  verifyButton: string;
  resendOtpButton: string;
  resendCountdown: string;
  changePhoneButton: string;
  attemptsRemaining: string;
  otpExpiredError: string;
  invalidPhoneError: string;
  networkError: string;

  // Government ID
  govIdTitle: string;
  govIdSubtitle: string;
  govIdTypeLabel: string;
  govIdMaskedAadhaar: string;
  govIdPanCard: string;
  govIdVoterId: string;
  govIdDrivingLicense: string;
  govIdPassport: string;
  govIdOther: string;
  govIdNumberLabel: string;
  govIdFrontLabel: string;
  govIdBackLabel: string;
  govIdPrivacyNotice: string;
  govIdUploadButton: string;
  govIdUploading: string;
  govIdUploadedStatus: string;

  // Registration Details
  detailsTitle: string;
  fullNameLabel: string;
  roleSelectLabel: string;
  roleSocialWorker: string;
  roleFieldReporter: string;
  inviteCodeLabel: string;
  inviteCodePlaceholder: string;
  ngoOrgIdLabel: string;
  skillsLabel: string;
  languagesLabel: string;
  availabilityLabel: string;
  experienceLabel: string;
  locationCityLabel: string;
  locationStateLabel: string;
  emergencyNameLabel: string;
  emergencyPhoneLabel: string;
  completeRegistrationButton: string;

  // Pending Approval & Dashboard
  pendingApprovalTitle: string;
  pendingApprovalMessage: string;
  memberCodeLabel: string;
  statusLabel: string;
  refreshStatusButton: string;
  dashboardTitle: string;
  logoutButton: string;
  submissionsTitle: string;
  newSubmissionButton: string;
  submissionTitleLabel: string;
  submissionDescLabel: string;
  submitReportButton: string;
  phoneChangeTitle: string;
  newPhoneLabel: string;
  updatePhoneButton: string;

  // Session Expired
  sessionExpiredTitle: string;
  sessionExpiredMessage: string;
  reAuthenticateButton: string;
}

const translations: Record<Locale, TranslationDictionary> = {
  en: {
    appName: 'UniteCare Field Mobile',
    appTitle: 'UniteCare Field',
    resendIn: 'Resend code in {seconds}s',
    sessionExpiredSubtitle: 'Your session has expired. Please sign in again.',
    entrySubtitle: 'Sign in or register using your mobile number and SMS OTP.',
    signInWithMobile: 'Sign In with Mobile OTP',
    createNewAccount: 'Create New Account',
    noEmailPasswordNote: 'No email address or password required for Volunteers and Field Workers.',
    selectCategoryTitle: 'Select Account Category',
    selectCategorySubtitle: 'Choose how you participate on UniteCare.',
    categoryVolunteerTitle: 'NGO Volunteer',
    categoryVolunteerDesc: 'Join an NGO via invitation code or membership request. Requires Government ID and NGO approval.',
    categoryIndependentTitle: 'Independent Field Worker / Reporter',
    categoryIndependentDesc: 'Register independently as a Social Worker or Field Reporter without permanent NGO membership.',
    continueButton: 'Continue',
    backButton: 'Back',

    loginTitle: 'Sign In with Mobile',
    registerPhoneTitle: 'Verify Your Mobile Number',
    phoneLabel: 'Mobile Number',
    countryCodeLabel: 'Country',
    phonePlaceholder: '98765 43210',
    requestOtpButton: 'Send OTP',
    otpSentMessage: 'If your phone number is eligible, a 6-digit OTP has been sent via SMS.',
    verifyTitle: 'Verify OTP',
    verifySubtitle: 'Enter the 6-digit verification code sent to {phone}',
    otpLabel: 'Verification Code',
    verifyButton: 'Verify & Continue',
    resendOtpButton: 'Resend OTP',
    resendCountdown: 'Resend OTP in {seconds}s',
    changePhoneButton: 'Change phone number',
    attemptsRemaining: 'Remaining attempts: {count}',
    otpExpiredError: 'This OTP has expired. Please request a new code.',
    invalidPhoneError: 'Please enter a valid mobile number.',
    networkError: 'Network error. Please check your connection and try again.',

    govIdTitle: 'Government ID Verification',
    govIdSubtitle: 'Upload a valid government-issued ID. Documents are encrypted and strictly access-controlled.',
    govIdTypeLabel: 'Document Type',
    govIdMaskedAadhaar: 'Masked Aadhaar',
    govIdPanCard: 'PAN Card',
    govIdVoterId: 'Voter ID (EPIC)',
    govIdDrivingLicense: 'Driving License',
    govIdPassport: 'Passport',
    govIdOther: 'Other Government ID',
    govIdNumberLabel: 'Document Reference / Last 4 Digits (Optional)',
    govIdFrontLabel: 'Front Side Image / PDF (Required)',
    govIdBackLabel: 'Back Side Image / PDF (Optional)',
    govIdPrivacyNotice: 'Your ID is encrypted with AES-256-GCM and is never publicly visible.',
    govIdUploadButton: 'Upload & Continue',
    govIdUploading: 'Encrypting and uploading...',
    govIdUploadedStatus: 'Document uploaded — verification pending',

    detailsTitle: 'Registration Details',
    fullNameLabel: 'Full Name',
    roleSelectLabel: 'Independent Worker Role',
    roleSocialWorker: 'Independent Social Worker',
    roleFieldReporter: 'Independent Field Reporter',
    inviteCodeLabel: 'NGO Invitation Code (Optional)',
    inviteCodePlaceholder: 'UC-INV-XXXXXXXX',
    ngoOrgIdLabel: 'Or Request to Join NGO (Organization ID)',
    skillsLabel: 'Skills (comma separated)',
    languagesLabel: 'Languages (comma separated)',
    availabilityLabel: 'Availability',
    experienceLabel: 'Experience Summary',
    locationCityLabel: 'City / District',
    locationStateLabel: 'State',
    emergencyNameLabel: 'Emergency Contact Name',
    emergencyPhoneLabel: 'Emergency Contact Phone',
    completeRegistrationButton: 'Complete Registration',

    pendingApprovalTitle: 'NGO Approval Pending',
    pendingApprovalMessage: 'Your volunteer profile and documents have been submitted. An NGO administrator must approve your membership before active volunteer operations are enabled.',
    memberCodeLabel: 'Member ID',
    statusLabel: 'Status',
    refreshStatusButton: 'Refresh Status',
    dashboardTitle: 'Field Workspace',
    logoutButton: 'Sign Out',
    submissionsTitle: 'My Field Submissions',
    newSubmissionButton: 'New Field Report',
    submissionTitleLabel: 'Report Title',
    submissionDescLabel: 'Details & Community Need',
    submitReportButton: 'Submit for Review',
    phoneChangeTitle: 'Update Mobile Number',
    newPhoneLabel: 'New Mobile Number',
    updatePhoneButton: 'Verify New Number',

    sessionExpiredTitle: 'Session Expired',
    sessionExpiredMessage: 'Your mobile session has expired for security reasons. Please sign in again.',
    reAuthenticateButton: 'Sign In Again',
  },
  hi: {
    appName: 'यूनाइटकेयर फील्ड मोबाइल',
    appTitle: 'UniteCare फ़ील्ड',
    resendIn: '{seconds}s में पुनः भेजें',
    sessionExpiredSubtitle: 'आपका सत्र समाप्त हो गया है। कृपया पुनः साइन इन करें।',
    entrySubtitle: 'अपने मोबाइल नंबर और SMS OTP से साइन इन या पंजीकरण करें।',
    signInWithMobile: 'मोबाइल OTP से साइन इन करें',
    createNewAccount: 'नया खाता बनाएं',
    noEmailPasswordNote: 'स्वयंसेवकों और फ़ील्ड वर्करों के लिए ईमेल या पासवर्ड की आवश्यकता नहीं है।',
    selectCategoryTitle: 'खाता श्रेणी चुनें',
    selectCategorySubtitle: 'चुनें कि आप UniteCare पर कैसे जुड़ना चाहते हैं।',
    categoryVolunteerTitle: 'NGO स्वयंसेवक (Volunteer)',
    categoryVolunteerDesc: 'आमंत्रण कोड या सदस्यता अनुरोध के माध्यम से NGO से जुड़ें। सरकारी ID और NGO स्वीकृति आवश्यक है।',
    categoryIndependentTitle: 'स्वतंत्र फ़ील्ड वर्कर / रिपोर्टर',
    categoryIndependentDesc: 'स्थायी NGO सदस्यता के बिना स्वतंत्र सामाजिक कार्यकर्ता या फ़ील्ड रिपोर्टर के रूप में पंजीकरण करें।',
    continueButton: 'जारी रखें',
    backButton: 'वापस',

    loginTitle: 'मोबाइल से साइन इन करें',
    registerPhoneTitle: 'अपना मोबाइल नंबर सत्यापित करें',
    phoneLabel: 'मोबाइल नंबर',
    countryCodeLabel: 'देश',
    phonePlaceholder: '98765 43210',
    requestOtpButton: 'OTP भेजें',
    otpSentMessage: 'यदि आपका फ़ोन नंबर पात्र है, तो SMS द्वारा 6-अंकीय OTP भेजा गया है।',
    verifyTitle: 'OTP सत्यापित करें',
    verifySubtitle: '{phone} पर भेजा गया 6-अंकीय सत्यापन कोड दर्ज करें',
    otpLabel: 'सत्यापन कोड',
    verifyButton: 'सत्यापित करें और आगे बढ़ें',
    resendOtpButton: 'OTP पुनः भेजें',
    resendCountdown: '{seconds} सेकंड में OTP पुनः भेजें',
    changePhoneButton: 'फ़ोन नंबर बदलें',
    attemptsRemaining: 'शेष प्रयास: {count}',
    otpExpiredError: 'यह OTP समाप्त हो गया है। कृपया नया कोड मांगें।',
    invalidPhoneError: 'कृपया एक मान्य मोबाइल नंबर दर्ज करें।',
    networkError: 'नेटवर्क त्रुटि। कृपया अपना कनेक्शन जांचें और पुनः प्रयास करें।',

    govIdTitle: 'सरकारी पहचान पत्र सत्यापन',
    govIdSubtitle: 'एक मान्य सरकारी पहचान पत्र अपलोड करें। दस्तावेज़ एन्क्रिप्टेड और सुरक्षित हैं।',
    govIdTypeLabel: 'दस्तावेज़ का प्रकार',
    govIdMaskedAadhaar: 'मास्क्ड आधार',
    govIdPanCard: 'पैन कार्ड (PAN)',
    govIdVoterId: 'मतदाता पहचान पत्र (Voter ID)',
    govIdDrivingLicense: 'ड्राइविंग लाइसेंस',
    govIdPassport: 'पासपोर्ट',
    govIdOther: 'अन्य सरकारी पहचान पत्र',
    govIdNumberLabel: 'दस्तावेज़ संदर्भ / अंतिम 4 अंक (वैकल्पिक)',
    govIdFrontLabel: 'आगे की छवि / PDF (आवश्यक)',
    govIdBackLabel: 'पीछे की छवि / PDF (वैकल्पिक)',
    govIdPrivacyNotice: 'आपका पहचान पत्र AES-256-GCM से एन्क्रिप्टेड है और सार्वजनिक रूप से कभी नहीं दिखता।',
    govIdUploadButton: 'अपलोड करें और आगे बढ़ें',
    govIdUploading: 'एन्क्रिप्ट और अपलोड हो रहा है...',
    govIdUploadedStatus: 'दस्तावेज़ अपलोड हुआ — सत्यापन लंबित',

    detailsTitle: 'पंजीकरण विवरण',
    fullNameLabel: 'पूरा नाम',
    roleSelectLabel: 'स्वतंत्र कार्यकर्ता भूमिका',
    roleSocialWorker: 'स्वतंत्र सामाजिक कार्यकर्ता',
    roleFieldReporter: 'स्वतंत्र फ़ील्ड रिपोर्टर',
    inviteCodeLabel: 'NGO आमंत्रण कोड (वैकल्पिक)',
    inviteCodePlaceholder: 'UC-INV-XXXXXXXX',
    ngoOrgIdLabel: 'या NGO से जुड़ने का अनुरोध करें (संगठन ID)',
    skillsLabel: 'कौशल (अल्पविराम से अलग)',
    languagesLabel: 'भाषाएँ (अल्पविराम से अलग)',
    availabilityLabel: 'उपलब्धता',
    experienceLabel: 'अनुभव सारांश',
    locationCityLabel: 'शहर / जिला',
    locationStateLabel: 'राज्य',
    emergencyNameLabel: 'आपातकालीन संपर्क नाम',
    emergencyPhoneLabel: 'आपातकालीन संपर्क फ़ोन',
    completeRegistrationButton: 'पंजीकरण पूरा करें',

    pendingApprovalTitle: 'NGO स्वीकृति लंबित है',
    pendingApprovalMessage: 'आपका स्वयंसेवक प्रोफ़ाइल और दस्तावेज़ जमा कर दिए गए हैं। सक्रिय संचालन से पहले NGO व्यवस्थापक की स्वीकृति आवश्यक है।',
    memberCodeLabel: 'सदस्य ID',
    statusLabel: 'स्थिति',
    refreshStatusButton: 'स्थिति रीफ़्रेश करें',
    dashboardTitle: 'फ़ील्ड कार्यक्षेत्र',
    logoutButton: 'साइन आउट',
    submissionsTitle: 'मेरी फ़ील्ड रिपोर्ट',
    newSubmissionButton: 'नई फ़ील्ड रिपोर्ट',
    submissionTitleLabel: 'रिपोर्ट शीर्षक',
    submissionDescLabel: 'विवरण और सामुदायिक आवश्यकता',
    submitReportButton: 'समीक्षा के लिए जमा करें',
    phoneChangeTitle: 'मोबाइल नंबर अपडेट करें',
    newPhoneLabel: 'नया मोबाइल नंबर',
    updatePhoneButton: 'नया नंबर सत्यापित करें',

    sessionExpiredTitle: 'सत्र समाप्त हो गया',
    sessionExpiredMessage: 'सुरक्षा कारणों से आपका मोबाइल सत्र समाप्त हो गया है। कृपया पुनः साइन इन करें।',
    reAuthenticateButton: 'पुनः साइन इन करें',
  },
  bn: {
    appName: 'ইউনাইটকেয়ার ফিল্ড মোবাইল',
    appTitle: 'UniteCare ফিল্ড',
    resendIn: '{seconds} সেকেন্ডে পুনরায় পাঠান',
    sessionExpiredSubtitle: 'আপনার সেশন শেষ হয়ে গেছে। অনুগ্রহ করে আবার সাইন ইন করুন।',
    entrySubtitle: 'আপনার মোবাইল নম্বর এবং SMS OTP দিয়ে সাইন ইন বা নিবন্ধন করুন।',
    signInWithMobile: 'মোবাইল OTP দিয়ে সাইন ইন করুন',
    createNewAccount: 'নতুন অ্যাকাউন্ট তৈরি করুন',
    noEmailPasswordNote: 'স্বেচ্ছাসেবক এবং ফিল্ড কর্মীদের জন্য কোনো ইমেল বা পাসওয়ার্ডের প্রয়োজন নেই।',
    selectCategoryTitle: 'অ্যাকাউন্টের ধরন নির্বাচন করুন',
    selectCategorySubtitle: 'আপনি UniteCare-এ কীভাবে যুক্ত হতে চান তা বেছে নিন।',
    categoryVolunteerTitle: 'NGO স্বেচ্ছাসেবক (Volunteer)',
    categoryVolunteerDesc: 'আমন্ত্রণ কোড বা সদস্যপদ অনুরোধের মাধ্যমে NGO-তে যোগ দিন। সরকারি পরিচয়পত্র এবং NGO অনুমোদন প্রয়োজন।',
    categoryIndependentTitle: 'স্বাধীন ফিল্ড কর্মী / রিপোর্টার',
    categoryIndependentDesc: 'স্থায়ী NGO সদস্যপদ ছাড়াই স্বাধীন সমাজকর্মী বা ফিল্ড রিপোর্টার হিসাবে নিবন্ধন করুন।',
    continueButton: 'চালিয়ে যান',
    backButton: 'ফিরে যান',

    loginTitle: 'মোবাইল দিয়ে সাইন ইন করুন',
    registerPhoneTitle: 'আপনার মোবাইল নম্বর যাচাই করুন',
    phoneLabel: 'মোবাইল নম্বর',
    countryCodeLabel: 'দেশ',
    phonePlaceholder: '98765 43210',
    requestOtpButton: 'OTP পাঠান',
    otpSentMessage: 'আপনার ফোন নম্বর যোগ্য হলে SMS-এর মাধ্যমে ৬-সংখ্যার OTP পাঠানো হয়েছে।',
    verifyTitle: 'OTP যাচাই করুন',
    verifySubtitle: '{phone} নম্বরে পাঠানো ৬-সংখ্যার যাচাইকরণ কোডটি লিখুন',
    otpLabel: 'যাচাইকরণ কোড',
    verifyButton: 'যাচাই করুন এবং এগিয়ে যান',
    resendOtpButton: 'পুনরায় OTP পাঠান',
    resendCountdown: '{seconds} সেকেন্ড পর পুনরায় OTP পাঠান',
    changePhoneButton: 'ফোন নম্বর পরিবর্তন করুন',
    attemptsRemaining: 'অবশিষ্ট প্রচেষ্টা: {count}',
    otpExpiredError: 'এই OTP-র মেয়াদ শেষ হয়েছে। অনুগ্রহ করে নতুন কোড অনুরোধ করুন।',
    invalidPhoneError: 'অনুগ্রহ করে একটি বৈধ মোবাইল নম্বর লিখুন।',
    networkError: 'নেটওয়ার্ক ত্রুটি। অনুগ্রহ করে সংযোগ পরীক্ষা করে আবার চেষ্টা করুন।',

    govIdTitle: 'সরকারি পরিচয়পত্র যাচাইকরণ',
    govIdSubtitle: 'একটি বৈধ সরকারি পরিচয়পত্র আপলোড করুন। নথিগুলি এনক্রিপ্ট করা এবং সুরক্ষিত।',
    govIdTypeLabel: 'নথির ধরন',
    govIdMaskedAadhaar: 'মাস্কড আধার',
    govIdPanCard: 'প্যান কার্ড (PAN)',
    govIdVoterId: 'ভোটার আইডি (Voter ID)',
    govIdDrivingLicense: 'ড্রাইভিং লাইসেন্স',
    govIdPassport: 'পাসপোর্ট',
    govIdOther: 'অন্যান্য সরকারি পরিচয়পত্র',
    govIdNumberLabel: 'নথি নম্বর / শেষ ৪ সংখ্যা (ঐচ্ছিক)',
    govIdFrontLabel: 'সামনের দিকের ছবি / PDF (আবশ্যক)',
    govIdBackLabel: 'পিছনের দিকের ছবি / PDF (ঐচ্ছিক)',
    govIdPrivacyNotice: 'আপনার পরিচয়পত্র AES-256-GCM দিয়ে এনক্রিপ্ট করা এবং কখনোই সর্বজনীনভাবে দৃশ্যমান নয়।',
    govIdUploadButton: 'আপলোড করুন এবং এগিয়ে যান',
    govIdUploading: 'এনক্রিপ্ট এবং আপলোড হচ্ছে...',
    govIdUploadedStatus: 'নথি আপলোড হয়েছে — যাচাইকরণ অপেক্ষমাণ',

    detailsTitle: 'নিবন্ধনের বিবরণ',
    fullNameLabel: 'পূর্ণ নাম',
    roleSelectLabel: 'স্বাধীন কর্মীর ভূমিকা',
    roleSocialWorker: 'স্বাধীন সমাজকর্মী',
    roleFieldReporter: 'স্বাধীন ফিল্ড রিপোর্টার',
    inviteCodeLabel: 'NGO আমন্ত্রণ কোড (ঐচ্ছিক)',
    inviteCodePlaceholder: 'UC-INV-XXXXXXXX',
    ngoOrgIdLabel: 'অথবা NGO-তে যোগদানের অনুরোধ করুন (সংস্থা ID)',
    skillsLabel: 'দক্ষতা (কমা দিয়ে আলাদা)',
    languagesLabel: 'ভাষা (কমা দিয়ে আলাদা)',
    availabilityLabel: 'প্রাপ্যতা',
    experienceLabel: 'অভিজ্ঞতার সারাংশ',
    locationCityLabel: 'শহর / জেলা',
    locationStateLabel: 'রাজ্য',
    emergencyNameLabel: 'জরুরি যোগাযোগের নাম',
    emergencyPhoneLabel: 'জরুরি যোগাযোগের ফোন',
    completeRegistrationButton: 'নিবন্ধন সম্পূর্ণ করুন',

    pendingApprovalTitle: 'NGO অনুমোদন অপেক্ষমাণ',
    pendingApprovalMessage: 'আপনার স্বেচ্ছাসেবক প্রোফাইল এবং নথি জমা দেওয়া হয়েছে। সক্রিয় কার্যক্রমের আগে NGO প্রশাসকের অনুমোদন প্রয়োজন।',
    memberCodeLabel: 'সদস্য ID',
    statusLabel: 'অবস্থা',
    refreshStatusButton: 'অবস্থা রিফ্রেশ করুন',
    dashboardTitle: 'ফিল্ড ওয়ার্কস্পেস',
    logoutButton: 'সাইন আউট',
    submissionsTitle: 'আমার ফিল্ড রিপোর্ট',
    newSubmissionButton: 'নতুন ফিল্ড রিপোর্ট',
    submissionTitleLabel: 'রিপোর্টের শিরোনাম',
    submissionDescLabel: 'বিবরণ এবং প্রয়োজনীয়তা',
    submitReportButton: 'পর্যালোচনার জন্য জমা দিন',
    phoneChangeTitle: 'মোবাইল নম্বর আপডেট করুন',
    newPhoneLabel: 'নতুন মোবাইল নম্বর',
    updatePhoneButton: 'নতুন নম্বর যাচাই করুন',

    sessionExpiredTitle: 'সেশন শেষ হয়ে গেছে',
    sessionExpiredMessage: 'নিরাপত্তার কারণে আপনার মোবাইল সেশন শেষ হয়ে গেছে। অনুগ্রহ করে আবার সাইন ইন করুন।',
    reAuthenticateButton: 'আবার সাইন ইন করুন',
  },
};

let currentLocale: Locale = 'en';

export function setLocale(locale: Locale): void {
  currentLocale = locale;
}

export function getLocale(): Locale {
  return currentLocale;
}

export function t(
  key: keyof TranslationDictionary,
  params?: Record<string, string | number>
): string {
  const dict = translations[currentLocale] || translations.en;
  let text = dict[key] || translations.en[key] || key;

  if (params) {
    for (const [paramKey, paramValue] of Object.entries(params)) {
      text = text.replace(`{${paramKey}}`, String(paramValue));
    }
  }
  return text;
}
