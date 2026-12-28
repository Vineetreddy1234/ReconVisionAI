import { BrowserRouter, Navigate, Route, Routes } from "react-router";

import { ProtectedRoute, PublicOnlyRoute } from "./components/RouteGuards";
import AuthProvider from "./context/AuthProvider";
import AppLayout from "./layouts/AppLayout";
import DashboardPage from "./pages/DashboardPage";
import ForgotPasswordPage from "./pages/ForgotPasswordPage";
import InvestigationDetailPage from "./pages/InvestigationDetailPage";
import InvestigationsPage from "./pages/InvestigationsPage";
import LoginPage from "./pages/LoginPage";
import PlatformsPage from "./pages/PlatformsPage";
import ProfilePage from "./pages/ProfilePage";
import RegisterPage from "./pages/RegisterPage";
import ReportsCenterPage from "./pages/ReportsCenterPage";
import UniversalSearchPage from "./pages/UniversalSearchPage";
import VisualLabPage from "./pages/VisualLabPage";

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter basename={import.meta.env.BASE_URL}>
        <Routes>
          <Route element={<PublicOnlyRoute />}>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          </Route>
          <Route element={<ProtectedRoute />}>
            <Route element={<AppLayout />}>
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/search" element={<UniversalSearchPage />} />
              <Route path="/investigations" element={<InvestigationsPage />} />
              <Route path="/investigations/:id" element={<InvestigationDetailPage />} />
              <Route path="/platforms" element={<PlatformsPage />} />
              <Route path="/visual-lab" element={<VisualLabPage />} />
              <Route path="/reports" element={<ReportsCenterPage />} />
              <Route path="/profile" element={<ProfilePage />} />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
