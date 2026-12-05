import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { AnonymousOnly, RequireAuth, RequireProfile } from "@/auth/guards";
import { AppLayout } from "@/components/AppLayout";
import { Splash } from "@/components/Splash";

const Login = lazy(() => import("@/pages/Login"));
const Register = lazy(() => import("@/pages/Register"));
const ForgotPassword = lazy(() => import("@/pages/ForgotPassword"));
const ResetPassword = lazy(() => import("@/pages/ResetPassword"));
const VerifyEmail = lazy(() => import("@/pages/VerifyEmail"));
const GoogleCallback = lazy(() => import("@/pages/GoogleCallback"));
const Landing = lazy(() => import("@/pages/Landing"));
const Welcome = lazy(() => import("@/pages/Welcome"));
const Diary = lazy(() => import("@/pages/Diary"));
const Foods = lazy(() => import("@/pages/Foods"));
const Movement = lazy(() => import("@/pages/Movement"));
const Weight = lazy(() => import("@/pages/Weight"));
const Today = lazy(() => import("@/pages/Today"));
const You = lazy(() => import("@/pages/You"));
const NotFound = lazy(() => import("@/pages/NotFound"));

export default function App() {
  return (
    <Suspense fallback={<Splash />}>
      <Routes>
        <Route path="/" element={<Landing />} />

        <Route element={<AnonymousOnly />}>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
        </Route>

        {/* Reachable signed in or out: they are reached from emails and from Google. */}
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/auth/google/callback" element={<GoogleCallback />} />

        <Route element={<RequireAuth />}>
          <Route path="/welcome" element={<Welcome />} />
          <Route element={<RequireProfile />}>
            <Route element={<AppLayout />}>
              <Route path="/today" element={<Today />} />
              <Route path="/diary" element={<Diary />} />
              <Route path="/foods" element={<Foods />} />
              <Route path="/movement" element={<Movement />} />
              <Route path="/weight" element={<Weight />} />
              <Route path="/you" element={<You />} />
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  );
}
