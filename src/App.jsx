import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AppProvider } from './context/AppContext.jsx';
import ToastNotification from './components/common/ToastNotification.jsx';
import LandingPage from './pages/LandingPage.jsx';
import JourneyPlanner from './pages/JourneyPlanner.jsx';
import RouteComparison from './pages/RouteComparison.jsx';
import LiveJourney from './pages/LiveJourney.jsx';
import ProfilePage from './pages/ProfilePage.jsx';
import JourneyHistory from './pages/JourneyHistory.jsx';
import LoginPage from './pages/LoginPage.jsx';
import RegisterPage from './pages/RegisterPage.jsx';
import TrackPage from './pages/TrackPage.jsx';
import ProtectedRoute from './components/auth/ProtectedRoute.jsx';

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route
            path="/planner"
            element={
              <ProtectedRoute>
                <JourneyPlanner />
              </ProtectedRoute>
            }
          />
          <Route
            path="/routes"
            element={
              <ProtectedRoute>
                <RouteComparison />
              </ProtectedRoute>
            }
          />
          <Route
            path="/live"
            element={
              <ProtectedRoute>
                <LiveJourney />
              </ProtectedRoute>
            }
          />
          <Route
            path="/profile"
            element={
              <ProtectedRoute>
                <ProfilePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/history"
            element={
              <ProtectedRoute>
                <JourneyHistory />
              </ProtectedRoute>
            }
          />
          <Route path="/track/:token" element={<TrackPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <ToastNotification />
      </BrowserRouter>
    </AppProvider>
  );
}
