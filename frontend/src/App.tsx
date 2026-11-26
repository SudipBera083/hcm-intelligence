import { useState } from "react";
import { SidebarLayout, type NavSection } from "./components/SidebarLayout";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { ToastProvider } from "./context/ToastContext";
import { DashboardPage } from "./pages/DashboardPage";
import { DataSourcesPage } from "./pages/DataSourcesPage";
import { EmployeesPage } from "./pages/EmployeesPage";
import { ExecutiveAnalyticsPage } from "./pages/ExecutiveAnalyticsPage";
import { LoginPage } from "./pages/LoginPage";
import {
  AIInvestigationPage,
  MonitoringPage,
  ReconciliationPage,
  ReportsPage,
  ValidationPage,
} from "./pages/ModulePages";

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
      {renderSection()}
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
