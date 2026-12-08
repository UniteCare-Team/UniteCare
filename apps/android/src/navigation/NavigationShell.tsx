/**
 * UniteCare Mobile Native Navigation Shell
 *
 * Uses @react-navigation/native and @react-navigation/bottom-tabs to route strictly
 * based on backend-resolved session & capability state:
 * - Unauthenticated: OTP Login -> OTP Verify (login or independent registration)
 * - Session Expired: SessionExpiredScreen (preserving local offline drafts)
 * - Pending Approval / No Mobile Capability: PendingApprovalGateScreen
 * - Active Volunteer / NGO Field Worker: Home | Assignments | Reports | Activity | Profile
 * - Active Independent Social Worker / Field Reporter: Home | Report a Need | My Reports | Opportunities | Profile
 */

import React, { useState } from 'react';
import { NavigationContainer } from '@react-navigation/native';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import { BrandedStartupSkeleton } from '../components/BrandedStartupSkeleton';
import { OtpLoginScreen, type OtpFlowMode } from '../screens/OtpLoginScreen';
import { OtpVerifyScreen } from '../screens/OtpVerifyScreen';
import { SessionExpiredScreen } from '../screens/SessionExpiredScreen';
import { PendingApprovalGateScreen } from '../screens/PendingApprovalGateScreen';
import { VolunteerHomeScreen } from '../screens/volunteer/VolunteerHomeScreen';
import { VolunteerAssignmentsScreen } from '../screens/volunteer/VolunteerAssignmentsScreen';
import { VolunteerReportsScreen } from '../screens/volunteer/VolunteerReportsScreen';
import { VolunteerActivityScreen } from '../screens/volunteer/VolunteerActivityScreen';
import { IndependentHomeScreen } from '../screens/independent/IndependentHomeScreen';
import { ReportNeedScreen } from '../screens/independent/ReportNeedScreen';
import { IndependentMyReportsScreen } from '../screens/independent/IndependentMyReportsScreen';
import { IndependentOpportunitiesScreen } from '../screens/independent/IndependentOpportunitiesScreen';
import { DonorHomeScreen } from '../screens/donor/DonorHomeScreen';
import { ProfileScreen } from '../screens/ProfileScreen';
import type { IndependentRegistrationRole } from '../services/auth';
import type { LocalFieldReportRecord } from '../services/offlineReports';
import { colors, spacing, typography } from '../theme/tokens';

type VolunteerTabParamList = {
  VolunteerHome: undefined;
  VolunteerAssignments: undefined;
  VolunteerReports: undefined;
  VolunteerActivity: undefined;
  VolunteerProfile: undefined;
};

type IndependentTabParamList = {
  IndependentHome: undefined;
  ReportNeed: undefined;
  MyReports: undefined;
  Opportunities: undefined;
  IndependentProfile: undefined;
};

type DonorTabParamList = {
  DonorHome: undefined;
  DonorProfile: undefined;
};

const VolunteerTabs = createBottomTabNavigator<VolunteerTabParamList>();
const IndependentTabs = createBottomTabNavigator<IndependentTabParamList>();
const DonorTabs = createBottomTabNavigator<DonorTabParamList>();

type AuthStep =
  | { name: 'login' }
  | {
      name: 'verify';
      challengeId: string;
      phone: string;
      mode: OtpFlowMode;
      registrationRole?: IndependentRegistrationRole;
      resendCooldownSeconds: number;
    };

function VolunteerNavigator() {
  const { t } = useLocale();
  const insets = useSafeAreaInsets();
  const [newReportTrigger, setNewReportTrigger] = useState(0);

  return (
    <VolunteerTabs.Navigator
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.textMuted,
        tabBarStyle: {
          backgroundColor: colors.surface,
          borderTopColor: colors.border,
          minHeight: 60 + insets.bottom,
          paddingBottom: Math.max(8, insets.bottom),
          paddingTop: 6,
        },
        tabBarItemStyle: {
          minWidth: 0,
        },
        tabBarLabelStyle: {
          fontSize: 11,
          lineHeight: 14,
          fontWeight: '600',
        },
      }}
    >
      <VolunteerTabs.Screen
        name="VolunteerHome"
        options={{
          title: t('tabHome'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="home-outline" size={size} color={color} />
          ),
        }}
      >
        {({ navigation }) => (
          <VolunteerHomeScreen
            onOpenNewReport={() => {
              setNewReportTrigger((n) => n + 1);
              navigation.navigate('VolunteerReports');
            }}
            onOpenReports={() => navigation.navigate('VolunteerReports')}
            onOpenActivity={() => navigation.navigate('VolunteerActivity')}
            onOpenAssignments={() => navigation.navigate('VolunteerAssignments')}
          />
        )}
      </VolunteerTabs.Screen>

      <VolunteerTabs.Screen
        name="VolunteerAssignments"
        component={VolunteerAssignmentsScreen}
        options={{
          title: t('tabAssignments'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="clipboard-outline" size={size} color={color} />
          ),
        }}
      />

      <VolunteerTabs.Screen
        name="VolunteerReports"
        options={{
          title: t('tabReports'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="document-text-outline" size={size} color={color} />
          ),
        }}
      >
        {() => <VolunteerReportsScreen openNewTrigger={newReportTrigger} />}
      </VolunteerTabs.Screen>

      <VolunteerTabs.Screen
        name="VolunteerActivity"
        component={VolunteerActivityScreen}
        options={{
          title: t('tabActivity'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="pulse-outline" size={size} color={color} />
          ),
        }}
      />

      <VolunteerTabs.Screen
        name="VolunteerProfile"
        component={ProfileScreen}
        options={{
          title: t('tabProfile'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="person-outline" size={size} color={color} />
          ),
        }}
      />
    </VolunteerTabs.Navigator>
  );
}

function IndependentNavigator() {
  const { t } = useLocale();
  const insets = useSafeAreaInsets();
  const [editingDraft, setEditingDraft] = useState<LocalFieldReportRecord | null>(null);

  return (
    <IndependentTabs.Navigator
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.textMuted,
        tabBarStyle: {
          backgroundColor: colors.surface,
          borderTopColor: colors.border,
          minHeight: 60 + insets.bottom,
          paddingBottom: Math.max(8, insets.bottom),
          paddingTop: 6,
        },
        tabBarItemStyle: {
          minWidth: 0,
        },
        tabBarLabelStyle: {
          fontSize: 11,
          lineHeight: 14,
          fontWeight: '600',
        },
      }}
    >
      <IndependentTabs.Screen
        name="IndependentHome"
        options={{
          title: t('tabHome'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="home-outline" size={size} color={color} />
          ),
        }}
      >
        {({ navigation }) => (
          <IndependentHomeScreen
            onOpenReportNeed={() => {
              setEditingDraft(null);
              navigation.navigate('ReportNeed');
            }}
            onOpenMyReports={() => navigation.navigate('MyReports')}
            onOpenOpportunities={() => navigation.navigate('Opportunities')}
          />
        )}
      </IndependentTabs.Screen>

      <IndependentTabs.Screen
        name="ReportNeed"
        options={{
          title: t('tabReportNeed'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="add-circle-outline" size={size} color={color} />
          ),
        }}
      >
        {({ navigation }) => (
          <ReportNeedScreen
            editingDraft={editingDraft}
            onClearEditingDraft={() => setEditingDraft(null)}
            onSubmitted={() => navigation.navigate('MyReports')}
          />
        )}
      </IndependentTabs.Screen>

      <IndependentTabs.Screen
        name="MyReports"
        options={{
          title: t('tabMyReports'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="folder-open-outline" size={size} color={color} />
          ),
        }}
      >
        {({ navigation }) => (
          <IndependentMyReportsScreen
            onEditDraft={(draft) => {
              setEditingDraft(draft);
              navigation.navigate('ReportNeed');
            }}
            onCreateNew={() => {
              setEditingDraft(null);
              navigation.navigate('ReportNeed');
            }}
          />
        )}
      </IndependentTabs.Screen>

      <IndependentTabs.Screen
        name="Opportunities"
        component={IndependentOpportunitiesScreen}
        options={{
          title: t('tabOpportunities'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="compass-outline" size={size} color={color} />
          ),
        }}
      />

      <IndependentTabs.Screen
        name="IndependentProfile"
        component={ProfileScreen}
        options={{
          title: t('tabProfile'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="person-outline" size={size} color={color} />
          ),
        }}
      />
    </IndependentTabs.Navigator>
  );
}

function DonorNavigator() {
  const { t } = useLocale();
  const insets = useSafeAreaInsets();

  return (
    <DonorTabs.Navigator
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.textMuted,
        tabBarStyle: {
          backgroundColor: colors.surface,
          borderTopColor: colors.border,
          minHeight: 60 + insets.bottom,
          paddingBottom: Math.max(8, insets.bottom),
          paddingTop: 6,
        },
        tabBarItemStyle: {
          minWidth: 0,
        },
        tabBarLabelStyle: {
          fontSize: 11,
          lineHeight: 14,
          fontWeight: '600',
        },
      }}
    >
      <DonorTabs.Screen
        name="DonorHome"
        options={{
          title: t('tabHome'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="heart-outline" size={size} color={color} />
          ),
        }}
      >
        {({ navigation }) => (
          <DonorHomeScreen
            onOpenProfile={() => navigation.navigate('DonorProfile')}
          />
        )}
      </DonorTabs.Screen>

      <DonorTabs.Screen
        name="DonorProfile"
        component={ProfileScreen}
        options={{
          title: t('tabProfile'),
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="person-outline" size={size} color={color} />
          ),
        }}
      />
    </DonorTabs.Navigator>
  );
}

export function NavigationShell() {
  const {
    phase,
    authService,
    user,
    activeCapability,
    lastError,
    completeAuthentication,
  } = useAuth();
  const { t } = useLocale();

  const [authStep, setAuthStep] = useState<AuthStep>({ name: 'login' });

  if (phase === 'bootstrapping') {
    return <BrandedStartupSkeleton loadingLabel={t('loading')} />;
  }

  if (phase === 'session_expired') {
    return (
      <SessionExpiredScreen
        onReAuthenticate={() => {
          setAuthStep({ name: 'login' });
          void completeAuthentication();
        }}
      />
    );
  }

  if (phase === 'unauthenticated' || !user) {
    if (authStep.name === 'verify') {
      return (
        <OtpVerifyScreen
          challengeId={authStep.challengeId}
          phone={authStep.phone}
          mode={authStep.mode}
          registrationRole={authStep.registrationRole}
          resendCooldownSeconds={authStep.resendCooldownSeconds}
          authService={authService}
          onBack={() => setAuthStep({ name: 'login' })}
          onAuthenticated={(hints) => {
            setAuthStep({ name: 'login' });
            void completeAuthentication(hints);
          }}
        />
      );
    }

    return (
      <OtpLoginScreen
        authService={authService}
        initialError={lastError}
        onOtpSent={(params) => {
          setAuthStep({
            name: 'verify',
            challengeId: params.challengeId,
            phone: params.phone,
            mode: params.mode,
            registrationRole: params.registrationRole,
            resendCooldownSeconds: params.resendCooldownSeconds,
          });
        }}
      />
    );
  }

  if (!activeCapability) {
    return <PendingApprovalGateScreen />;
  }

  return (
    <NavigationContainer>
      {activeCapability === 'volunteer' ? (
        <VolunteerNavigator />
      ) : activeCapability === 'donor' ? (
        <DonorNavigator />
      ) : (
        <IndependentNavigator />
      )}
    </NavigationContainer>
  );
}
