/** Khai báo khung HTML và metadata gốc của ứng dụng Next.js. */
import type { Metadata } from "next";
import { AuthProvider } from "../features/auth/auth-context";
import "../styles/tokens.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Meeting Assistant",
  description: "Workspace họp kỹ thuật dựa trên bằng chứng cho các team phần mềm.",
};

/** Đặt phần tử HTML gốc và các provider dùng chung cho mọi trang. */
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi">
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
