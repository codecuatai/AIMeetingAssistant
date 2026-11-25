/** Trang /voices: Thu âm giọng mẫu và quản lý danh bạ giọng nói nhân viên. */

import { AppShell } from "../../components/layout/app-shell";
import { VoicesPageClient } from "../../components/voices/VoicesPageClient";

export default function VoicesPage() {
  return (
    <AppShell>
      <VoicesPageClient />
    </AppShell>
  );
}
