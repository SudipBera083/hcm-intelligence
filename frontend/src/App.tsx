import { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";
import { LoadingState } from "./components/LoadingState";
import { SidebarLayout } from "./components/SidebarLayout";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { ToastProvider } from "./context/ToastContext";
import { LandingPage } from "./pages/LandingPage";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";

const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage }))
);
const DemoCenterPage = lazy(() =>
  import("./pages/DemoCenterPage").then((m) => ({ default: m.DemoCenterPage }))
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
  import("./pages/ValidationPage").then((m) => ({ default: m.ValidationPage }))
);
const ReconciliationPage = lazy(() =>
  import("./pages/ReconciliationPage").then((m) => ({
    default: m.ReconciliationPage,
  }))
);
const AIInvestigationPage = lazy(() =>
  import("./pages/AIInvestigationPage").then((m) => ({
    default: m.AIInvestigationPage,
  }))
);
const MonitoringPage = lazy(() =>
  import("./pages/MonitoringPage").then((m) => ({ default: m.MonitoringPage }))
);
const ReportsPage = lazy(() =>
  import("./pages/ReportsPage").then((m) => ({ default: m.ReportsPage }))
);

function WorkspaceLoadingFallback() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500 dark:bg-slate-950"
    >
      Loading workspace...
    </div>
  );
}

function ProtectedLayout() {
  const { user, loading } = useAuth();

  if (loading) {
    return <WorkspaceLoadingFallback />;
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return (
    <SidebarLayout>
      <Suspense fallback={<LoadingState rows={6} />}>
        <Outlet />
      </Suspense>
    </SidebarLayout>
  );
}

function LoginRoute() {
  const { user, loading } = useAuth();

  if (loading) {
    return <WorkspaceLoadingFallback />;
  }

  if (user) {
    return <Navigate to="/dashboard" replace />;
  }

  return <LoginPage />;
}

function HomeRoute() {
  const { user, loading } = useAuth();

  if (loading) {
    return <WorkspaceLoadingFallback />;
  }

  if (user) {
    return <Navigate to="/dashboard" replace />;
  }

  return <LandingPage />;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<HomeRoute />} />
      <Route path="/overview" element={<LandingPage />} />
      <Route path="/login" element={<LoginRoute />} />
      <Route element={<ProtectedLayout />}>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/demo" element={<DemoCenterPage />} />
        <Route path="/data-sources" element={<DataSourcesPage />} />
        <Route path="/employees" element={<EmployeesPage />} />
        <Route path="/analytics" element={<ExecutiveAnalyticsPage />} />
        <Route path="/validation" element={<ValidationPage />} />
        <Route path="/reconciliation" element={<ReconciliationPage />} />
        <Route path="/investigations" element={<AIInvestigationPage />} />
        <Route path="/monitoring" element={<MonitoringPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </BrowserRouter>
  );
}
