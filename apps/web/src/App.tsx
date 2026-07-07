import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { CalendarPage } from "./routes/CalendarPage";
import { ControlCenterPage } from "./routes/ControlCenterPage";
import { InboxPage } from "./routes/InboxPage";
import { PreferenceChatPage } from "./routes/PreferenceChatPage";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<AppShell />}>
        <Route index element={<Navigate to="/calendar" replace />} />
        <Route path="/calendar" element={<CalendarPage />} />
        <Route path="/inbox" element={<InboxPage />} />
        <Route path="/preference-chat" element={<PreferenceChatPage />} />
        <Route path="/control-center" element={<ControlCenterPage />} />
      </Route>
    </Routes>
  );
}
