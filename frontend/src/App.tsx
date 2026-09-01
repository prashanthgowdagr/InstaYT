import { Route, Routes } from "react-router-dom";
import { Layout } from "@/components/Layout";
import { HistoryPage } from "@/pages/HistoryPage";
import { IngestPage } from "@/pages/IngestPage";
import { MetadataPage } from "@/pages/MetadataPage";
import { ProcessingPage } from "@/pages/ProcessingPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { UploadPage } from "@/pages/UploadPage";

/**
 * Application root — React Router configuration.
 *
 * All 6 named routes are registered as required by the feature spec:
 *   /           → IngestPage   (Step 1)
 *   /processing → ProcessingPage (Step 2)
 *   /metadata   → MetadataPage  (Step 3)
 *   /upload     → UploadPage    (Step 4)
 *   /history    → HistoryPage   (accessible via TopNav)
 *   /settings   → SettingsPage  (accessible via TopNav)
 *
 * The persistent Layout (TopNav [F] + Stepper [E]) wraps every route.
 */
export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<IngestPage />} />
        <Route path="/processing" element={<ProcessingPage />} />
        <Route path="/metadata" element={<MetadataPage />} />
        <Route path="/upload" element={<UploadPage />} />
        <Route path="/auth/callback" element={<UploadPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  );
}
