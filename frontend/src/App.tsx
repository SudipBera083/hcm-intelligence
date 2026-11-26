import { Suspense, lazy, useState } from "react";
import { LoadingState } from "./components/LoadingState";
import { SidebarLayout, type NavSection } from "./components/SidebarLayout";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { ToastProvider } from "./context/ToastContext";
import { LoginPage } from "./pages/LoginPage";

const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage }))
);
const ExecutiveAnalyticsPage = lazy(() =>
  import("./pages/ExecutiveAnalyticsPage").then((m) => ({
    default: m.ExecutiveAnalyticsPage,
  }))
);
const DataSourcesPage = lazy(() =>
  import("./pages/DataSourcesPage").then((m) => ({ default: m.DataSourcesPage }))
);
const EmployeesPage = lazy(() =>
  import("./pages/EmployeesPage").then((m) => ({ default: m.EmployeesPage }))
);
const ValidationPage = lazy(() =>
  import("./pages/ModulePages").then((m) => ({ default: m.ValidationPage }))
);
const ReconciliationPage = lazy(() =>
  import("./pages/ModulePages").then((m) => ({ default: m.ReconciliationPage }))
);
const AIInvestigationPage = lazy(() =>
  import("./pages/ModulePages").then((m) => ({ default: m.AIInvestigationPage }))
);
const MonitoringPage = lazy(() =>
  import("./pages/ModulePages").then((m) => ({ default: m.MonitoringPage }))
);
const ReportsPage = lazy(() =>
  import("./pages/ModulePages").then((m) => ({ default: m.ReportsPage }))
);

function AppShell() {
  const { user, loading } = useAuth();
  const [activeSection, setActiveSection] = useState<NavSection>("dashboard");

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500 dark:bg-slate-950">
        Loading workspace...
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  const renderSection = () => {
    switch (activeSection) {
      case "dashboard":
        return <DashboardPage />;
      case "executive-analytics":
        return <ExecutiveAnalyticsPage />;
      case "data-sources":
        return <DataSourcesPage />;
      case "employees":
        return <EmployeesPage />;
      case "validation":
        return <ValidationPage />;
      case "reconciliation":
        return <ReconciliationPage />;
      case "ai-investigation":
        return <AIInvestigationPage />;
      case "monitoring":
        return <MonitoringPage />;
      case "reports":
        return <ReportsPage />;
    }
  };

  return (
    <SidebarLayout
      activeSection={activeSection}
      onSelectSection={setActiveSection}
    >
      <Suspense fallback={<LoadingState rows={6} />}>{renderSection()}</Suspense>
    </SidebarLayout>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <AppShell />
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}
