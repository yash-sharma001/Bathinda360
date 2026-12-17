import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { PublicShell, StaffShell } from "@/components/shells";
import { homeFor, STAFF_ROLES, useAuth } from "@/lib/auth";
import Landing from "@/pages/public/Landing";
import Login from "@/pages/public/Login";
import PortalLogin from "@/pages/public/PortalLogin";
import Register from "@/pages/public/Register";
import NotFound from "@/pages/public/NotFound";
import { isNative, serverOrigin } from "@/lib/native";

const Transparency = lazy(() => import("@/pages/public/Transparency"));
const Services = lazy(() => import("@/pages/public/Services"));
const Privacy = lazy(() => import("@/pages/public/Privacy"));
const CitizenHome = lazy(() => import("@/pages/citizen/CitizenHome"));
const ReportIssue = lazy(() => import("@/pages/citizen/ReportIssue"));
const CitizenComplaint = lazy(() => import("@/pages/citizen/CitizenComplaint"));
const CommandCentre = lazy(() => import("@/pages/staff/CommandCentre"));
const ComplaintsQueue = lazy(() => import("@/pages/staff/ComplaintsQueue"));
const ComplaintWorkspace = lazy(() => import("@/pages/staff/ComplaintWorkspace"));
const CityMap = lazy(() => import("@/pages/staff/CityMap"));
const Assistant = lazy(() => import("@/pages/staff/Assistant"));
const Sanitation = lazy(() => import("@/pages/staff/Sanitation"));
const Infrastructure = lazy(() => import("@/pages/staff/Infrastructure"));
const Projects = lazy(() => import("@/pages/staff/Projects"));
const ProjectDetail = lazy(() => import("@/pages/staff/ProjectDetail"));
const Integrations = lazy(() => import("@/pages/staff/Integrations"));
const Admin = lazy(() => import("@/pages/staff/Admin"));
const Audit = lazy(() => import("@/pages/staff/Audit"));
const WardMatrix = lazy(() => import("@/pages/staff/WardMatrix"));
const ServerSettings = lazy(() => import("@/pages/public/ServerSettings"));
const GetApp = lazy(() => import("@/pages/public/GetApp"));
const InfoCenter = lazy(() => import("@/pages/public/InfoCenter"));
const UpdateDetail = lazy(() => import("@/pages/public/UpdateDetail"));
const NotificationCenter = lazy(() => import("@/pages/shared/NotificationCenter"));
const Announcements = lazy(() => import("@/pages/staff/Announcements"));
const WhatsAppSimulator = lazy(() => import("@/pages/staff/WhatsAppSimulator"));
const Knowledge = lazy(() => import("@/pages/staff/Knowledge"));
const Report = lazy(() => import("@/pages/staff/Report"));
const WardDashboard = lazy(() => import("@/pages/staff/WardDashboard"));
const MayorHome = lazy(() => import("@/pages/staff/home/MayorHome"));
const DepartmentHome = lazy(() => import("@/pages/staff/home/DepartmentHome"));
const FieldHome = lazy(() => import("@/pages/staff/home/FieldHome"));
const AuditorHome = lazy(() => import("@/pages/staff/home/OversightHome").then((m) => ({ default: m.AuditorHome })));
const AdminHome = lazy(() => import("@/pages/staff/home/OversightHome").then((m) => ({ default: m.AdminHome })));

function Spinner() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center text-slate-400">
      <Loader2 className="size-6 animate-spin" aria-label="Loading" />
    </div>
  );
}

function RequireAuth({ children, staff, citizen, perm }: { children: ReactNode; staff?: boolean; citizen?: boolean; perm?: string | string[] }) {
  const { user, loading, can } = useAuth();
  const loc = useLocation();
  if (loading) return <Spinner />;
  if (!user) return <Navigate to={citizen ? "/login/citizen" : "/login"} state={{ from: loc.pathname }} replace />;
  if (staff && !STAFF_ROLES.includes(user.role.code)) return <Navigate to={homeFor(user)} replace />;
  if (citizen && user.role.code !== "CITIZEN") return <Navigate to={homeFor(user)} replace />;
  if (perm && !(Array.isArray(perm) ? perm.some(can) : can(perm))) return <Navigate to={homeFor(user)} replace />;
  return <>{children}</>;
}

/** Each role lands on its own workspace; the layouts differ by what that role does, not just by filters. */
function StaffHome() {
  const { user } = useAuth();
  switch (user?.role.code) {
    case "MAYOR": return <MayorHome />;
    case "DEPARTMENT_HEAD": return <DepartmentHome />;
    case "FIELD_OFFICER": return <FieldHome />;
    case "AUDITOR": return <AuditorHome />;
    case "SUPER_ADMIN": return <AdminHome />;
    case "COUNCILLOR": return user ? <Navigate to={homeFor(user)} replace /> : null;
    default: return <CommandCentre />;
  }
}

export default function App() {
  // Android app on first launch: ask which server to use before anything calls the API.
  if (isNative() && !serverOrigin()) return <Suspense fallback={<Spinner />}><ServerSettings firstRun /></Suspense>;
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route element={<PublicShell />}>
          <Route index element={<Landing />} />
          <Route path="login" element={<Login />} />
          <Route path="login/:portal" element={<PortalLogin />} />
          <Route path="register" element={<Register />} />
          <Route path="transparency" element={<Transparency />} />
          <Route path="services" element={<Services />} />
          <Route path="info" element={<InfoCenter />} />
          <Route path="get-app" element={<GetApp />} />
          <Route path="server-settings" element={<ServerSettings />} />
          <Route path="info/updates/:id" element={<UpdateDetail />} />
          <Route path="privacy" element={<Privacy />} />
          <Route path="citizen" element={<RequireAuth citizen><CitizenHome /></RequireAuth>} />
          <Route path="citizen/notifications" element={<RequireAuth citizen><NotificationCenter /></RequireAuth>} />
          <Route path="citizen/report" element={<RequireAuth citizen><ReportIssue /></RequireAuth>} />
          <Route path="citizen/complaints/:id" element={<RequireAuth citizen><CitizenComplaint /></RequireAuth>} />
        </Route>
        <Route path="app" element={<RequireAuth staff><StaffShell /></RequireAuth>}>
          <Route index element={<StaffHome />} />
          <Route path="complaints" element={<ComplaintsQueue />} />
          <Route path="complaints/:id" element={<ComplaintWorkspace />} />
          <Route path="wards" element={<RequireAuth perm="complaint:read_all"><WardMatrix /></RequireAuth>} />
          <Route path="wards/:id" element={<RequireAuth perm="analytics:read"><WardDashboard /></RequireAuth>} />
          <Route path="map" element={<RequireAuth perm="gis:read"><CityMap /></RequireAuth>} />
          <Route path="assistant" element={<RequireAuth perm="ai:assistant"><Assistant /></RequireAuth>} />
          <Route path="sanitation" element={<RequireAuth perm="sanitation:read"><Sanitation /></RequireAuth>} />
          <Route path="infrastructure" element={<RequireAuth perm="infrastructure:read"><Infrastructure /></RequireAuth>} />
          <Route path="projects" element={<RequireAuth perm="projects:read"><Projects /></RequireAuth>} />
          <Route path="projects/:id" element={<RequireAuth perm="projects:read"><ProjectDetail /></RequireAuth>} />
          <Route path="integrations" element={<RequireAuth perm="integrations:read"><Integrations /></RequireAuth>} />
          <Route path="admin" element={<RequireAuth perm={["users:manage", "departments:manage", "sla:manage", "settings:manage"]}><Admin /></RequireAuth>} />
          <Route path="notifications" element={<NotificationCenter />} />
          <Route path="announcements" element={<RequireAuth perm="announcements:publish"><Announcements /></RequireAuth>} />
          <Route path="whatsapp" element={<RequireAuth perm="whatsapp:manage"><WhatsAppSimulator /></RequireAuth>} />
          <Route path="knowledge" element={<RequireAuth perm="knowledge:manage"><Knowledge /></RequireAuth>} />
          <Route path="reports" element={<RequireAuth perm="analytics:read"><Report /></RequireAuth>} />
          <Route path="audit" element={<RequireAuth perm="audit:read"><Audit /></RequireAuth>} />
        </Route>
        <Route path="*" element={<PublicShell><NotFound /></PublicShell>} />
      </Routes>
    </Suspense>
  );
}
